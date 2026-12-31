"""Servidor da interface sem bloqueio: operacao lenta fora do _settings_lock, aplicacoes em fila e disco fora do laco."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
import json
from pathlib import Path
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from src import main as main_mod
from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.telemetry.session_store import SessionStore
from src.telemetry.state import RaceState
from src.ui import web_bridge
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
OTHER_WHEEL = next(m for m in web_bridge.WHEEL_SPECS_BY_ID if m != web_bridge.DEFAULT_WHEEL_MODEL_ID)
WHEEL = {"model_id": "generic_gt", "label": "Teste", "device_name": "Volante de teste", "detected": True}


class _Gate:
    """Operacao lenta simulada: avisa que entrou e fica parada ate o teste soltar (ou 5 s, para nao travar a suite)."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.release.set()
        self.calls = 0

    def hold(self) -> None:
        self.release.clear()

    def __call__(self, *_a: Any, **_k: Any) -> None:
        self.calls += 1
        self.entered.set()
        assert self.release.wait(5.0), "o teste nao soltou a operacao lenta"


class _FakeVoice:
    """Escuta de voz de mentira: `stop` e `unload_local_models` passam pela operacao lenta simulada."""

    def __init__(self, gate: _Gate) -> None:
        self.gate = gate
        self.slow = "stop"
        self.is_running = True
        self.mode = "wake"
        self.stt_provider = "whisper"
        self.groq_whisper_auto = True
        self.whisper_model = "small"
        self.wake_words = ["engenheiro"]
        self.mic_device = None
        self.energy_threshold = 0.01
        self.silence_timeout_sec = 1.2
        self.active_stt_engine = "whisper_local"
        self.last_heard = ""
        self.last_rms = 0.0
        self.status = "idle"

    def update_config(self, **kw: Any) -> None:
        if kw.get("stt_provider"):
            self.stt_provider = str(kw["stt_provider"])

    def start(self) -> None:
        self.is_running = True

    def stop(self) -> None:
        if self.slow == "stop":
            self.gate()
        self.is_running = False

    def unload_local_models(self) -> bool:
        if self.slow == "unload":
            self.gate()
        return True


@pytest.fixture
def gate() -> Iterator[_Gate]:
    g = _Gate()
    yield g
    g.release.set()


@pytest.fixture
def app(tmp_path: Path, gate: _Gate, monkeypatch) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14894}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    app.voice = _FakeVoice(gate)
    monkeypatch.setattr(web_bridge, "detect_connected_wheel", lambda *a, **k: dict(WHEEL))
    yield app
    gate.release.set()
    app.voice = None
    app.stop()


def _saved(app: RaceEngineerApp) -> dict:
    return yaml.safe_load(app.config_path.read_text(encoding="utf-8"))


def _in_thread(fn: Callable[[], Any]) -> tuple[threading.Thread, dict[str, Any]]:
    out: dict[str, Any] = {}

    def _run() -> None:
        try:
            out["value"] = fn()
        except Exception as exc:  # o teste confere depois
            out["error"] = exc

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    return th, out


def _answers(fn: Callable[[], Any], timeout: float = 1.5) -> bool:
    """A chamada termina sem esperar a operacao lenta em curso?"""
    th, out = _in_thread(fn)
    th.join(timeout)
    assert "error" not in out, out.get("error")
    return not th.is_alive()


# --- as quatro operacoes lentas, cada uma com o pedido que a dispara -----------------------------


def _slow_voice_stop(app: RaceEngineerApp, gate: _Gate, monkeypatch) -> dict[str, Any]:
    return {"voice": {"enabled": False}}


def _slow_obs_stop(app: RaceEngineerApp, gate: _Gate, monkeypatch) -> dict[str, Any]:
    running = {"on": True}
    monkeypatch.setattr(type(app.obs_server), "is_running", property(lambda _s: running["on"]))

    def _stop(*_a: Any, **_k: Any) -> None:
        gate()
        running["on"] = False

    monkeypatch.setattr(app.obs_server, "stop", _stop)
    app._obs_enabled = True
    return {"obs": {"enabled": False}}


def _slow_tts_create(app: RaceEngineerApp, gate: _Gate, monkeypatch) -> dict[str, Any]:
    def _create(*_a: Any, **_k: Any) -> Any:
        gate()
        return app.tts

    monkeypatch.setattr(main_mod, "create_tts_client", _create)
    return {"audio": {"tts_provider": "edge"}}


def _slow_economy_unload(app: RaceEngineerApp, gate: _Gate, monkeypatch) -> dict[str, Any]:
    app.voice.slow = "unload"
    monkeypatch.setattr(main_mod, "_is_edge_runtime_available", lambda: False)
    monkeypatch.setattr(main_mod, "_trim_process_working_set", lambda: None)
    return {"performance": {"economy_mode": True}}


SLOW_OPS = [_slow_voice_stop, _slow_obs_stop, _slow_tts_create, _slow_economy_unload]


@pytest.mark.parametrize("arrange", SLOW_OPS, ids=lambda f: f.__name__)
def test_leitores_respondem_enquanto_a_operacao_lenta_roda(app, gate, monkeypatch, arrange) -> None:
    """interface/aplicacao-lenta-fora-do-lock: voz, OBS, TTS e modelos rodam sem o _settings_lock."""
    wanted = arrange(app, gate, monkeypatch)
    patch = {**wanted, "_silent": True}
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    gate.hold()
    th, out = _in_thread(lambda: app.apply_settings_update(patch))
    assert gate.entered.wait(3.0), "a operacao lenta nao chegou a rodar"

    assert _answers(app.get_public_settings)
    assert _answers(bridge.build_state_payload)
    assert _answers(app.get_companion_settings)
    assert th.is_alive(), "a aplicacao devia continuar parada na operacao lenta"
    assert not app.config_path.exists(), "o YAML so e gravado depois de aplicar tudo"

    gate.release.set()
    th.join(3.0)
    assert not th.is_alive() and "error" not in out
    assert gate.calls == 1
    section, values = next(iter(wanted.items()))
    key, want = next(iter(values.items()))
    assert _saved(app)[section][key] == want
    assert isinstance(out["value"], dict) and section in out["value"]


def test_laco_continua_enviando_estado_durante_aplicacao_lenta(app, gate) -> None:
    """interface/aplicacao-lenta-fora-do-lock e interface/ritmo-do-websocket: `state` e `fast` seguem saindo.

    Sem isso o processo dos overlays fica sem mensagem e se encerra (overlays/host-nao-fica-orfao, 3 s).
    """
    app._latest_state = RaceState(connected=True)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    sent: list[tuple[float, str]] = []

    class _Ws:
        closed = False

        async def send_str(self, frame: str) -> None:
            sent.append((time.monotonic(), json.loads(frame)["type"]))

    bridge._ws_clients.add(_Ws())
    assert bridge._broadcast_plan(0) == (0.033, True) and bridge._broadcast_plan(1) == (0.033, False)

    async def _go() -> list[tuple[float, str]]:
        loop = asyncio.get_running_loop()
        task = loop.create_task(bridge._broadcast_loop())
        gate.hold()
        applying = loop.run_in_executor(
            None, lambda: app.apply_settings_update({"voice": {"enabled": False}, "_silent": True})
        )
        while not gate.entered.is_set():
            await asyncio.sleep(0.005)
        first = len(sent)
        await asyncio.sleep(0.6)
        during = sent[first:]
        assert not applying.done(), "a aplicacao devia estar parada na operacao lenta"
        gate.release.set()
        await applying
        bridge._stop_event.set()
        await task
        return during

    during = asyncio.run(_go())
    kinds = [k for _t, k in during]
    assert kinds.count("state") >= 2, kinds
    assert kinds.count("fast") >= 6, kinds
    gaps = [b[0] - a[0] for a, b in zip(during, during[1:])]
    assert max(gaps) < 0.3, f"maior intervalo entre quadros: {max(gaps):.3f} s"
    assert app.voice.is_running is False and _saved(app)["voice"]["enabled"] is False


def test_segunda_aplicacao_espera_a_primeira_terminar(app, gate) -> None:
    """interface/aplicacoes-em-fila: nada da segunda e aplicado enquanto a primeira esta na operacao lenta.

    interface/gravacoes-em-ordem: no fim o YAML tem as duas mudancas.
    """
    old_volume = int(app.audio.volume_pct)
    new_volume = 31 if old_volume != 31 else 32
    gate.hold()
    first, out1 = _in_thread(lambda: app.apply_settings_update({"voice": {"enabled": False}, "_silent": True}))
    assert gate.entered.wait(3.0)
    second, out2 = _in_thread(lambda: app.apply_settings_update({"audio": {"volume": new_volume}, "_silent": True}))

    second.join(0.25)
    assert second.is_alive(), "a segunda aplicacao passou na frente da primeira"
    assert int(app.audio.volume_pct) == old_volume
    assert app.get_public_settings()["audio"]["volume"] == old_volume
    assert not app.config_path.exists()

    gate.release.set()
    first.join(3.0)
    second.join(3.0)
    assert not first.is_alive() and not second.is_alive()
    assert "error" not in out1 and "error" not in out2
    saved = _saved(app)
    assert saved["voice"]["enabled"] is False and saved["audio"]["volume"] == new_volume
    assert app._settings_written_seq == app._settings_save_seq == 2
    assert out1["value"]["voice"]["enabled"] is False
    assert out2["value"]["audio"]["volume"] == new_volume


def test_callback_que_grava_configuracao_nao_trava_a_fila(app) -> None:
    """interface/aplicacoes-em-fila: os callbacks rodam com a fila ja livre; um que grava de novo nao trava."""
    seen: list[dict[str, Any]] = []

    def _cb(snapshot: dict[str, Any]) -> None:
        seen.append(snapshot)
        if len(seen) == 1:
            app.apply_settings_update({"ui": {"font_scale": 110}, "_silent": True})

    app.register_overlay_callback(_cb)
    assert _answers(lambda: app.apply_settings_update({"overlays": {"locked": False}, "_silent": True}), timeout=3.0)
    assert _saved(app)["ui"]["font_scale"] == 110 and _saved(app)["overlays"]["locked"] is False


def test_recusa_nao_toca_na_operacao_lenta_nem_grava(app, gate) -> None:
    """interface/aplicacao-lenta-fora-do-lock: confere tudo antes; a recusa nao aplica nada e deixa os locks livres."""
    with pytest.raises(ValueError):
        app.apply_settings_update({"voice": {"enabled": False}, "audio": {"volume": float("inf")}, "_silent": True})
    assert gate.calls == 0 and app.voice.is_running is True
    assert not app.config_path.exists()
    assert _answers(lambda: app.apply_settings_update({"ui": {"font_scale": 100}, "_silent": True}))
    assert _saved(app)["voice"]["enabled"] is True


def test_erro_na_operacao_lenta_devolve_os_locks(app, monkeypatch) -> None:
    """interface/aplicacao-lenta-fora-do-lock: operacao que estoura nao deixa lock preso nem solto a mais."""

    def _boom() -> None:
        raise RuntimeError("driver de audio travou")

    monkeypatch.setattr(app.voice, "stop", _boom)
    with pytest.raises(RuntimeError):
        app.apply_settings_update({"voice": {"enabled": False}, "_silent": True})
    # outro fio consegue ler e aplicar: os dois locks voltaram ao estado livre
    assert _answers(app.get_public_settings)
    assert _answers(lambda: app.apply_settings_update({"ui": {"font_scale": 105}, "_silent": True}))
    assert _saved(app)["ui"]["font_scale"] == 105
    with pytest.raises(RuntimeError):
        app._settings_lock.release()
    with pytest.raises(RuntimeError):
        app._settings_apply_lock.release()


def test_falha_do_env_continua_aviso_com_operacao_lenta_no_mesmo_pedido(app, gate, monkeypatch) -> None:
    """interface/aplicacao-lenta-fora-do-lock: a falha do `.env` vira `warning` e o resto do pedido e aplicado e gravado."""

    def _fail(*_a: Any, **_k: Any) -> Any:
        raise OSError("disco cheio")

    monkeypatch.setattr(main_mod, "save_env_api_keys", _fail)
    app.apply_settings_update(
        {"voice": {"enabled": False}, "ai": {"providers": {"groq": {"api_key": "gsk_TESTE1111"}}}, "_silent": True}
    )
    assert gate.calls == 1 and app.voice.is_running is False
    assert app.last_settings_warning and ".env" in app.last_settings_warning
    assert _saved(app)["voice"]["enabled"] is False
    assert "gsk_TESTE1111" not in app.config_path.read_text(encoding="utf-8")


# --- interface/disco-fora-do-laco ---------------------------------------------------------------


def test_estado_no_laco_nao_enumera_controles(app, monkeypatch) -> None:
    """interface/disco-fora-do-laco: no laco o volante vem do ultimo resultado; a leitura roda no executor a cada 15 s."""
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    threads: list[int] = []

    def _detect(*_a: Any, **_k: Any) -> dict[str, Any]:
        threads.append(threading.get_ident())
        return dict(WHEEL)

    monkeypatch.setattr(web_bridge, "detect_connected_wheel", _detect)

    async def _settle() -> None:
        while bridge._wheel_refreshing:
            await asyncio.sleep(0.005)

    async def _go() -> None:
        loop_thread = threading.get_ident()
        first = bridge.build_state_payload()["wheel_info"]
        assert first["detected"]["detected"] is False and first["detected"]["device_name"] == ""
        assert first["active_model"] == "generic_gt"
        await _settle()
        assert threads and loop_thread not in threads

        second = bridge.build_state_payload()["wheel_info"]
        assert second["detected"] == WHEEL
        await _settle()
        assert len(threads) == 1, "antes dos 15 s nao ha nova leitura"

        bridge._wheel_refresh_at = time.monotonic() - 0.001  # os 15 s venceram
        bridge.build_state_payload()
        await _settle()
        assert len(threads) == 2 and loop_thread not in threads

    assert web_bridge._WHEEL_REFRESH_SEC == 15.0
    asyncio.run(_go())
    assert bridge._wheel_refresh_at > time.monotonic() + 14.0


def test_estado_fora_do_laco_detecta_na_hora_e_respeita_o_modelo_escolhido(app, monkeypatch) -> None:
    """interface/disco-fora-do-laco: chamada direta detecta na hora; modelo escolhido a mao vence o detectado."""
    monkeypatch.setattr(
        web_bridge, "detect_connected_wheel", lambda *a, **k: {**WHEEL, "model_id": OTHER_WHEEL}
    )
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    info = bridge.build_state_payload()["wheel_info"]
    assert info["detected"]["detected"] is True and info["active_model"] == OTHER_WHEEL

    manual = next(m for m in web_bridge.WHEEL_SPECS_BY_ID if m not in (OTHER_WHEEL, "generic_gt"))
    assert manual != OTHER_WHEEL
    assert WebUIBridge._active_wheel_model(manual, info["detected"]) == manual
    assert WebUIBridge._active_wheel_model(manual.upper() + " ", info["detected"]) == manual
    for auto in ("auto", "", None, "modelo_que_nao_existe"):
        assert WebUIBridge._active_wheel_model(auto, info["detected"]) == OTHER_WHEEL
    assert WebUIBridge._active_wheel_model("auto", {}) == web_bridge.DEFAULT_WHEEL_MODEL_ID


def test_falha_ao_enumerar_controles_mantem_o_ultimo_volante(app, monkeypatch) -> None:
    """interface/disco-fora-do-laco: erro na leitura do executor nao derruba o estado nem trava as proximas."""

    def _boom(*_a: Any, **_k: Any) -> dict[str, Any]:
        raise OSError("HID indisponivel")

    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    monkeypatch.setattr(web_bridge, "detect_connected_wheel", _boom)

    async def _go() -> dict[str, Any]:
        bridge.build_state_payload()
        while bridge._wheel_refreshing:
            await asyncio.sleep(0.005)
        return bridge.build_state_payload()["wheel_info"]

    info = asyncio.run(_go())
    assert info["detected"]["detected"] is False
    assert bridge._wheel_refreshing is False and bridge._wheel_refresh_at > time.monotonic()


def test_detalhe_e_debriefing_de_sessao_leem_o_disco_no_executor(app, monkeypatch) -> None:
    """interface/disco-fora-do-laco: telemetria e radio da sessao salva nao sao lidos no laco do servidor."""
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    reads: list[tuple[str, int]] = []

    def _tel(path: Any) -> dict[str, Any]:
        reads.append(("telemetria", threading.get_ident()))
        return {"laps": [{"lap": 1}], "corner_summary": []}

    def _radio(path: Any) -> list[dict[str, Any]]:
        reads.append(("radio", threading.get_ident()))
        return [{"text": "box"}]

    monkeypatch.setattr(SessionStore, "load_session_telemetry", staticmethod(_tel))
    monkeypatch.setattr(SessionStore, "load_session_radio", staticmethod(_radio))
    monkeypatch.setattr(app.strategist, "generate_post_race_debrief", lambda tel, prof: f"voltas: {len(tel['laps'])}")
    bridge._sessions_cache["s1"] = {
        "meta": {"telemetry_path": "t.json", "radio_path": "r.jsonl", "date": "2026-12-31"},
        "profile": None,
        "car": "Carro",
        "track": "Pista",
    }
    request = SimpleNamespace(match_info={"session_id": "s1"})

    async def _go() -> tuple[int, dict[str, Any], dict[str, Any]]:
        detail = await bridge._handle_session_detail(request)
        debrief = await bridge._handle_session_debrief(request)
        return threading.get_ident(), json.loads(detail.body), json.loads(debrief.body)

    loop_thread, detail, debrief = asyncio.run(_go())
    assert [what for what, _t in reads] == ["telemetria", "radio", "telemetria"]
    assert all(t != loop_thread for _w, t in reads)
    assert detail["laps"] == [{"lap": 1}] and detail["radio"] == [{"text": "box"}]
    assert "telemetry_path" not in detail["meta"] and detail["meta"]["date"] == "2026-12-31"
    assert debrief == {"ok": True, "debrief": "voltas: 1"}
