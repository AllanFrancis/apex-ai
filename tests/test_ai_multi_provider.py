from __future__ import annotations

import asyncio
import os
from pathlib import Path
from unittest.mock import patch

import aiohttp
from aiohttp.test_utils import TestClient, TestServer

from src.ai.env_config import get_env_api_key, save_env_api_key
from src.ai.providers import (
    DEFAULT_PROVIDER_PRIORITY,
    OpenAICompatClient,
    ProviderHTTPStatusError,
    classify_provider_error,
    normalize_provider_model,
    parse_structured_engineer_response,
    validate_ollama_base_url,
)
from src.ai.strategist import RaceStrategist
from src.diagnostics.crash_reporter import sanitize_text
from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.telemetry.session_store import SessionStore
from src.telemetry.state import FuelState, RaceState, TimingState
from src.ui.web_bridge import WebUIBridge


def _make_state() -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        player_position=4,
        total_cars=12,
        sof=2150,
        session_laps_remain=6,
        fuel=FuelState(level_l=18.0, avg_per_lap_l=2.5, laps_remaining=7.2, max_capacity_l=100.0),
        timing=TimingState(current_lap=3, last_lap_time_sec=92.5, best_lap_time_sec=92.0),
    )


def test_env_config_multi_key_preserves_other_vars(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("# Configs\nCUSTOM_FLAG=1\nGEMINI_API_KEY=AIzaOldKey123456789012345\n", encoding="utf-8")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("XAI_API_KEY", raising=False)

    saved_groq = save_env_api_key("GROQ_API_KEY", ' "gsk_1234567890123456789012345" ', env_path=env_file)
    assert saved_groq == "gsk_1234567890123456789012345"
    assert get_env_api_key("GROQ_API_KEY") == saved_groq

    content = env_file.read_text(encoding="utf-8")
    assert "CUSTOM_FLAG=1" in content
    assert "GEMINI_API_KEY=AIzaOldKey123456789012345" in content
    assert "GROQ_API_KEY=gsk_1234567890123456789012345" in content

    save_env_api_key("GROQ_API_KEY", "", env_path=env_file)
    assert get_env_api_key("GROQ_API_KEY") == ""
    assert "GEMINI_API_KEY=AIzaOldKey123456789012345" in env_file.read_text(encoding="utf-8")


def test_crash_reporter_redacts_all_provider_keys() -> None:
    sample = (
        "GEMINI_API_KEY=AIzaSyDummySecretKey1234567890abcdefg\n"
        "GROQ_API_KEY=gsk_DummyGroqKey1234567890abcdefgh\n"
        "OPENROUTER_API_KEY=sk-or-v1-DummyRouterKey1234567890abcdef\n"
        "XAI_API_KEY=xai-DummyGrokKey1234567890abcdefgh\n"
        "OPENAI_API_KEY=sk-proj-DummyOpenAIKey1234567890abcdef\n"
        "raw=gsk_AnotherSecretGroq1234567890abcdef"
    )
    cleaned = sanitize_text(sample)
    for leaked in (
        "AIzaSyDummySecretKey",
        "gsk_DummyGroqKey",
        "sk-or-v1-DummyRouterKey",
        "xai-DummyGrokKey",
        "sk-proj-DummyOpenAIKey",
        "gsk_AnotherSecretGroq",
    ):
        assert leaked not in cleaned, cleaned


def test_parse_structured_response_handles_fences_think_and_plain_text() -> None:
    r1, a1 = parse_structured_engineer_response('{"reply":"Fica na pista.","actions":[]}')
    assert r1 == "Fica na pista." and a1 == []

    r2, a2 = parse_structured_engineer_response('```json\n{"reply":"Box agora.","actions":[{"name":"clear_all","params":{}}]}\n```')
    assert r2 == "Box agora." and len(a2) == 1 and a2[0]["name"] == "clear_all"

    r3, a3 = parse_structured_engineer_response('<think>analisando stint...</think>\nTexto extra {"reply":"Ritmo forte.","actions":[]}')
    assert r3 == "Ritmo forte." and a3 == []

    # Texto solto nunca pode disparar acoes
    r4, a4 = parse_structured_engineer_response("Segure o ritmo por mais duas voltas.")
    assert r4 == "Segure o ritmo por mais duas voltas." and a4 == []


def test_ollama_base_url_blocks_non_loopback() -> None:
    assert validate_ollama_base_url("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434/v1"
    assert validate_ollama_base_url("http://localhost:11434") == "http://localhost:11434/v1"
    assert validate_ollama_base_url("http://169.254.169.254/latest/meta-data") == "http://127.0.0.1:11434/v1"
    assert validate_ollama_base_url("https://evil.example.com/v1") == "http://127.0.0.1:11434/v1"


def test_priority_groq_first_and_gemini_429_failover_with_cooldown() -> None:
    strat = RaceStrategist(
        provider_priority=["groq", "gemini"],
        provider_keys={"groq": "gsk_FakeGroqKey1234567890abcdef", "gemini": "AIzaSyFakeGemKey1234567890"},
    )
    state = _make_state()

    with patch.object(
        strat._openai_client,
        "chat_completion",
        return_value='{"reply":"Groq na linha!","actions":[]}',
    ) as mock_oai:
        resp = strat.ask("vale a pena forcar agora?", state, speak=False)
    assert resp.source == "groq"
    assert resp.text == "Groq na linha!"
    assert mock_oai.call_count == 1

    # Agora [gemini, groq]: Gemini da 429 -> failover imediato para Groq e entra em cooldown
    strat2 = RaceStrategist(
        provider_priority=["gemini", "groq"],
        provider_keys={"groq": "gsk_FakeGroqKey1234567890abcdef", "gemini": "AIzaSyFakeGemKey1234567890"},
    )
    gem_calls = {"n": 0}

    def _gem_429(*_args, **_kwargs):
        gem_calls["n"] += 1
        raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded retry in 45s")

    with (
        patch.object(strat2, "_call_gemini_structured", side_effect=_gem_429),
        patch.object(strat2._openai_client, "chat_completion", return_value='{"reply":"Assumindo via Groq.","actions":[]}'),
    ):
        r1 = strat2.ask("vale a pena forcar agora?", state, speak=False)
        r2 = strat2.ask("vale a pena poupar agora?", state, speak=False)

    assert r1.source == "groq" and r2.source == "groq"
    assert gem_calls["n"] == 1  # 2a chamada pulou Gemini em cooldown!
    assert strat2.last_api_error is None


def test_multi_provider_chain_401_503_to_gemini_and_all_fatal() -> None:
    strat = RaceStrategist(
        provider_priority=["groq", "openrouter", "gemini"],
        provider_keys={
            "groq": "gsk_FakeGroqKey1234567890abcdef",
            "openrouter": "sk-or-v1-FakeRouterKey1234567890abcdef",
            "gemini": "AIzaSyFakeGemKey1234567890",
        },
    )
    state = _make_state()

    def _fail_chain(*, provider_id: str, **_kwargs):
        if provider_id == "groq":
            raise ProviderHTTPStatusError(401, "invalid_api_key")
        raise ProviderHTTPStatusError(503, "high demand")

    with (
        patch.object(strat._openai_client, "chat_completion", side_effect=_fail_chain),
        patch.object(strat, "_call_gemini_structured", return_value=("Gemini salvou o rádio.", [])),
    ):
        resp = strat.ask("vale a pena parar agora?", state, speak=False)

    assert resp.source == "gemini"
    assert resp.text == "Gemini salvou o rádio."
    assert strat.last_api_error is None
    pub = strat.get_providers_public_state()
    by_id = {p["id"]: p for p in pub["providers"]}
    assert by_id["groq"]["status"] == "error" and "401" in (by_id["groq"]["error"] or "")
    assert by_id["openrouter"]["status"] == "cooldown"

    # Quando todos os provedores falham com 401 -> last_api_error preenchido + local_fallback
    strat_all_bad = RaceStrategist(
        provider_priority=["groq", "xai"],
        provider_keys={"groq": "gsk_Bad1234567890abcdef", "xai": "xai-Bad1234567890abcdef"},
    )
    with patch.object(strat_all_bad._openai_client, "chat_completion", side_effect=ProviderHTTPStatusError(401, "unauthorized")):
        resp_bad = strat_all_bad.ask("vale a pena forcar?", state, speak=False)
    assert resp_bad.source == "local_fallback"
    assert strat_all_bad.last_api_error is not None and "401" in strat_all_bad.last_api_error


def test_debrief_failover_and_keys_never_written_to_yaml(tmp_path: Path, monkeypatch) -> None:
    for var in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    cfg_path = tmp_path / "settings.yaml"
    env_path = tmp_path / ".env"
    settings = load_settings(Path("config/settings.default.yaml"))
    settings["obs"] = {"enabled": False, "port": 14755}
    settings["companion"] = {"enabled": False, "port": 14785, "allow_controls": False, "pin": ""}
    settings["voice"]["enabled"] = False

    app = RaceEngineerApp(
        settings=settings,
        config_path=cfg_path,
        env_path=env_path,
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    app.session_store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    app.lap_analyzer.session_store = app.session_store

    try:
        app.apply_settings_update(
            {
                "ai": {
                    "provider_priority": ["groq", "gemini", "openrouter", "xai", "openai", "ollama"],
                    "providers": {
                        "groq": {"enabled": True, "model": "llama-3.1-8b-instant", "api_key": "gsk_SecretKeyNeverInYaml1234567"},
                        "ollama": {"enabled": True, "model": "llama3.2:3b", "base_url": "https://evil.example.com/v1"},
                    },
                }
            }
        )

        yaml_text = cfg_path.read_text(encoding="utf-8")
        env_text = env_path.read_text(encoding="utf-8")
        assert "gsk_SecretKeyNeverInYaml1234567" not in yaml_text
        assert "api_key" not in yaml_text
        assert "http://127.0.0.1:11434/v1" in yaml_text
        assert "GROQ_API_KEY=gsk_SecretKeyNeverInYaml1234567" in env_text
        feed_tags = [item.get("tag", "") for item in app.get_recent_feed()]
        assert "IA · GROQ" in feed_tags
        assert "IA GEMINI" not in feed_tags

        # Debrief usa Groq via failover
        sess = {"car": "GT3", "track": "Interlagos", "session_type": "Race", "environment": "online_official", "laps": [], "corner_summary": []}
        with patch.object(app.strategist._openai_client, "chat_completion", return_value="• Ritmo ok\n• Consistência ok\n• Curvas ok\n• Incidentes ok"):
            debrief = app.strategist.generate_post_race_debrief(sess)
        assert "• Ritmo ok" in debrief
    finally:
        for var in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "OPENAI_API_KEY"):
            os.environ.pop(var, None)


def test_api_ai_test_loopback_and_lan_403(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    settings = load_settings(Path("config/settings.default.yaml"))
    settings["obs"] = {"enabled": False, "port": 14756}
    settings["companion"] = {"enabled": True, "port": 14786, "allow_controls": True, "pin": "1234"}
    settings["voice"]["enabled"] = False
    cfg_path = tmp_path / "settings.yaml"
    cfg_path.write_text("", encoding="utf-8")

    app = RaceEngineerApp(settings=settings, config_path=cfg_path, env_path=tmp_path / ".env", mode="mock", dry_run_audio=True, enable_voice=False)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    wapp = bridge._create_aiohttp_app()

    async def _run() -> None:
        # 1) Loopback funciona
        async with TestClient(TestServer(wapp)) as client:
            resp = await client.post("/api/ai/test", json={"provider_id": "groq", "api_key": ""})
            assert resp.status == 200
            data = await resp.json()
            assert data["ok"] is False and "chave" in data["error"].lower()

            # 2) LAN bloqueado (403)
            @aiohttp.web.middleware
            async def _spoof_lan(request, handler):
                request = request.clone(remote="192.168.1.99")
                return await handler(request)

            lan_app = aiohttp.web.Application(middlewares=[_spoof_lan, bridge._lan_security_middleware])
            lan_app.router.add_post("/api/ai/test", bridge._handle_ai_test)
            async with TestClient(TestServer(lan_app)) as lan_client:
                lan_resp = await lan_client.post("/api/ai/test", headers={"X-Apex-Pin": "1234"}, json={"provider_id": "groq"})
                assert lan_resp.status == 403

    asyncio.run(_run())


def test_strategist_respects_isolated_env_path(tmp_path: Path, monkeypatch) -> None:
    for var in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    strat_offline = RaceStrategist(env_path=empty_env)
    assert strat_offline.is_configured is False

    groq_env = tmp_path / "groq.env"
    groq_env.write_text("GROQ_API_KEY=gsk_isolated_test_1234\n", encoding="utf-8")
    try:
        strat_groq = RaceStrategist(env_path=groq_env)
        assert strat_groq.is_configured is True
        state = strat_groq.get_providers_public_state()
        by_id = {p["id"]: p for p in state["providers"]}
        assert by_id["groq"]["has_key"] is True
        assert by_id["gemini"]["has_key"] is False
    finally:
        for var in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "OPENAI_API_KEY"):
            os.environ.pop(var, None)


def test_deprecated_model_migration_billing_metadata_and_error_classification() -> None:
    assert DEFAULT_PROVIDER_PRIORITY == ("groq", "gemini", "openrouter", "xai", "openai", "ollama")
    assert normalize_provider_model("groq", "llama-3.3-70b-versatile") == "qwen/qwen3.8-27b"
    assert normalize_provider_model("groq", "llama-3.1-8b-instant") == "qwen/qwen3.8-27b"
    assert normalize_provider_model("groq", "qwen/qwen3-32b") == "qwen/qwen3.8-27b"
    assert normalize_provider_model("groq", "openai/gpt-oss-20b") == "openai/gpt-oss-20b"
    assert normalize_provider_model("openrouter", "meta-llama/llama-3.3-70b-instruct:free") == "openrouter/free"
    assert normalize_provider_model("openrouter", "google/gemini-2.0-flash-exp:free") == "openrouter/free"
    assert normalize_provider_model("openrouter", "nvidia/nemotron-3.5-lightning:free") == "nvidia/nemotron-3.5-lightning:free"
    assert normalize_provider_model("gemini", "gemini-2.5-flash") == "gemini-2.5-flash"

    kind_oai, msg_oai, _ = classify_provider_error(
        "OpenAI",
        ProviderHTTPStatusError(429, '{"error":{"code":"credit_balance_exhausted","message":"You have no credits remaining."}}'),
    )
    assert kind_oai == "fatal"
    assert "paga" in msg_oai.lower()
    assert "créditos" in msg_oai.lower()

    kind_404, msg_404, _ = classify_provider_error(
        "Groq",
        ProviderHTTPStatusError(404, '{"error":{"message":"The model does not exist"}}'),
    )
    assert kind_404 == "fatal"
    assert "404" in msg_404
    assert "modelo" in msg_404.lower()

    strat = RaceStrategist(
        providers_config={
            "groq": {"enabled": True, "model": "llama-3.3-70b-versatile"},
            "openrouter": {"enabled": True, "model": "google/gemini-2.0-flash-exp:free"},
        }
    )
    pub = strat.get_providers_public_state()
    by_id = {p["id"]: p for p in pub["providers"]}
    assert by_id["groq"]["model"] == "qwen/qwen3.8-27b"
    assert by_id["openrouter"]["model"] == "openrouter/free"
    expected_tiers = {
        "gemini": "free",
        "groq": "free",
        "openrouter": "freemium",
        "xai": "paid",
        "openai": "paid",
        "ollama": "local",
    }
    for pid, tier in expected_tiers.items():
        assert by_id[pid]["billing_tier"] == tier
        assert isinstance(by_id[pid]["billing_note"], str) and len(by_id[pid]["billing_note"]) > 15


def test_openai_compat_injects_reasoning_params_and_falls_back_on_400() -> None:
    class _FakeResp:
        def __init__(self, status_code: int, text: str = "", data: dict | None = None) -> None:
            self.status_code = status_code
            self.text = text
            self.reason = "error" if status_code >= 400 else "OK"
            self._data = data or {}

        def json(self) -> dict:
            return self._data

    sent_payloads: list[dict] = []

    class _FakeSession:
        def __init__(self, responses: list[_FakeResp]) -> None:
            self._responses = list(responses)

        def post(self, _url: str, headers=None, json=None, timeout=None):  # noqa: A002
            sent_payloads.append(dict(json or {}))
            return self._responses.pop(0)

    client = OpenAICompatClient()
    fake_ok = _FakeResp(200, data={"choices": [{"message": {"content": '{"reply":"Ok","actions":[]}'}}]})

    with patch.object(client, "_get_session", return_value=_FakeSession([fake_ok])):
        txt = client.chat_completion(
            provider_id="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key="gsk_test",
            model="qwen/qwen3.8-27b",
            system_prompt="sys",
            user_prompt="usr",
            max_tokens=160,
        )
    assert '"reply":"Ok"' in txt
    assert sent_payloads[-1]["reasoning_effort"] == "none"

    sent_payloads.clear()
    with patch.object(client, "_get_session", return_value=_FakeSession([fake_ok])):
        client.chat_completion(
            provider_id="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key="gsk_test",
            model="openai/gpt-oss-20b",
            system_prompt="sys",
            user_prompt="usr",
            max_tokens=160,
        )
    assert sent_payloads[-1]["reasoning_effort"] == "low"

    sent_payloads.clear()
    fake_400 = _FakeResp(400, text="Reasoning is mandatory for this endpoint and cannot be disabled.")
    with patch.object(client, "_get_session", return_value=_FakeSession([fake_400, fake_ok])):
        out = client.chat_completion(
            provider_id="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key="sk-or-v1-test",
            model="openrouter/free",
            system_prompt="sys",
            user_prompt="usr",
            max_tokens=160,
        )
    assert '"reply":"Ok"' in out
    assert sent_payloads[0]["reasoning"] == {"effort": "none"}
    assert "reasoning" not in sent_payloads[1]
    assert sent_payloads[1]["max_tokens"] >= 320
