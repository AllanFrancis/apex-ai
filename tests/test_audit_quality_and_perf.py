from __future__ import annotations

import pytest

import shutil
import statistics
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.ai.strategist import RaceStrategist
from src.main import RaceEngineerApp
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.session_store import SessionStore
from src.telemetry.state import (
    CarDiagnosticsState,
    FuelState,
    IncidentState,
    PitState,
    RaceState,
    TimingState,
)
from src.ui.web_bridge import WebUIBridge

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


def _make_state(
    *,
    pit_sv_flags: int = 0x0F,
    pit_sv_fuel_l: float = 0.0,
    repair_req: float = 0.0,
    repair_opt: float = 0.0,
    oil_temp: float | None = 96.0,
    water_temp: float | None = 88.0,
    total_cars: int = 12,
    sof: int = 2169,
    fuel_l: float = 20.0,
    avg_fuel: float = 2.5,
) -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        player_position=4,
        total_cars=total_cars,
        sof=sof,
        session_laps_remain=5,
        fuel=FuelState(level_l=fuel_l, avg_per_lap_l=avg_fuel, laps_remaining=fuel_l / avg_fuel, max_capacity_l=100.0),
        timing=TimingState(current_lap=3, last_lap_time_sec=92.0, best_lap_time_sec=91.5),
        pit=PitState(pit_sv_flags=pit_sv_flags, pit_sv_fuel_l=pit_sv_fuel_l, pit_sv_tire_compound=0),
        incidents=IncidentState(my_incident_count=4, incident_limit=17),
        diagnostics=CarDiagnosticsState(
            water_temp_c=water_temp,
            oil_temp_c=oil_temp,
            brake_bias_pct=54.2,
            pit_repair_left_sec=repair_req,
            pit_opt_repair_left_sec=repair_opt,
        ),
    )


def test_box_plan_and_stt_glitches_use_local_factual_without_hallucinating_ws() -> None:
    router = CommandRouter()
    # ws bit (0x20) desligado — somente 4 pneus (0x0F)
    state = _make_state(pit_sv_flags=0x0F, pit_sv_fuel_l=0.0)
    for phrase in ("O que tá no box?", "optemos no box", "pouco temos no box"):
        res = router.try_handle_factual_query(phrase, state)
        assert res.handled is True, phrase
        assert "quatro pneus" in res.reply.lower(), phrase
        assert "para-brisa" not in res.reply.lower(), phrase


def test_car_condition_factual_handles_healthy_damaged_and_missing_oil_temp() -> None:
    router = CommandRouter()

    # Saudavel e sem oleo reportado (ex.: Formula Vee)
    ok_state = _make_state(oil_temp=None, water_temp=72.0, repair_req=0.0)
    for q in ("qual a condição do carro?", "4 condicao do carro"):
        res = router.try_handle_factual_query(q, ok_state)
        assert res.handled is True, q
        assert "sem danos" in res.reply.lower()
        assert "água a 72 graus" in res.reply.lower()
        assert "óleo" not in res.reply.lower()
        assert "4 incidentes de 17" in res.reply.lower()

    # Com reparo obrigatorio
    dmg_state = _make_state(repair_req=18.0, water_temp=90.0, oil_temp=101.0)
    res_dmg = router.try_handle_factual_query("qual a condição do carro?", dmg_state)
    assert res_dmg.handled is True
    assert "reparo obrigatório de 18 segundos" in res_dmg.reply.lower()
    assert "óleo a 101 graus" in res_dmg.reply.lower()


def test_voices_catalog_grid_count_and_compound_query_routing() -> None:
    router = CommandRouter()
    state = _make_state(total_cars=10, sof=1394)

    res_v = router.try_handle_factual_query("quais vozes você tem?", state)
    assert res_v.handled is True
    assert "9 vozes" in res_v.reply.lower()  # voz/voz-helena-offline
    # box/resposta-em-duas-frases: conta as vozes e da um exemplo, sem ler a lista inteira
    assert "5 funcionam sem internet" in res_v.reply.lower()
    assert "4 são online" in res_v.reply.lower()
    assert "antônio" not in res_v.reply.lower() and "raquel" not in res_v.reply.lower()
    assert "'troca a voz para " in res_v.reply

    res_c = router.try_handle_factual_query("quantas pessoas tem na corrida", state)
    assert res_c.handled is True
    assert "10 carros" in res_c.reply.lower()
    assert "sof" in res_c.reply.lower()
    assert "soft" not in res_c.reply.lower()

    # Pergunta composta com 2 dominios vai ao Gemini (handled=False)
    res_comp = router.try_handle_factual_query("quantas pessoas tem na corrida e qual o SOF?", state)
    assert res_comp.handled is False

    # Mesmo dominio com "e" continua local
    res_weather = router.try_handle_factual_query("qual a temperatura da pista e chance de chuva?", state)
    assert res_weather.handled is True

    # Frases de clima/combustivel misturadas com pedido de acao devem ir para a IA (handled=False)
    for action_mixed in (
        "está chovendo forte, prepara pneu de chuva e combustível automático até o fim",
        "tá chovendo, coloca pneu de chuva",
        "quanto de combustível eu tenho e já abastece 30 litros",
    ):
        assert router.try_handle_factual_query(action_mixed, state).handled is False, action_mixed

    # Perguntas puramente factuais continuam locais
    for pure_factual in (
        "tá chovendo?",
        "o que está programado no box?",
        "como trocar de voz?",
    ):
        assert router.try_handle_factual_query(pure_factual, state).handled is True, pure_factual


def test_whisper_typos_unknown_overlay_and_abs_word_boundary() -> None:
    router = CommandRouter()
    state = _make_state()
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)

    # "desmarque" e "voleide grid" / "oculto"
    acts_fuel_tire = CommandRouter.parse_local_actions("coloca 50 litros e desmarque os pneus")
    assert any(a.name == "set_fuel" and a.params["liters"] == 50 for a in acts_fuel_tire)
    assert any(a.name == "clear_tires" for a in acts_fuel_tire)

    for ov_cmd in ("ocultou um voleide grid", "oculto o overlay de grid"):
        acts_ov = CommandRouter.parse_local_actions(ov_cmd)
        assert any(a.name == "set_overlay" and a.params == {"target": "standings", "enabled": False} for a in acts_ov), ov_cmd

    # Overlay inexistente nunca deve abrir tela de Overlays & OBS
    nav_calls: list[tuple[str, str | None]] = []
    res_unknown = router.try_handle_local(
        "carol, overlay de garagem",
        state,
        pit,
        ui_nav_handler=lambda tab, sub: nav_calls.append((tab, sub)),
    )
    assert res_unknown.handled is True
    assert res_unknown.executed_descriptions == []
    assert nav_calls == []
    assert "não achei esse overlay" in res_unknown.reply.lower()

    # Fallback local: "ababstecer" nunca casa "abs"
    fb = RaceStrategist._local_fallback("não quero ababstecer no boz", state)
    assert "abs" not in fb.lower()
    assert "freio" not in fb.lower()


def test_chopped_and_dangling_messages_blocked_locally() -> None:
    router = CommandRouter()
    state = _make_state()
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)

    for cut in (
        "troca os",
        "troca só os",
        "abastece cinquenta e",
        "manda no chat o",
        "desativa o",
        "é... hã... tá",
        "box nessa",
    ):
        assert CommandRouter.is_corrupted_or_noise(cut) is True, cut
        res = router.try_handle_local(cut, state, pit)
        assert res.handled is True
        assert res.executed_descriptions == []
        assert "repete o pedido" in res.reply.lower()

    # Frases curtas validas nao podem ser barradas
    for valid in ("do bem", "tudo bem", "volta limpa", "ar limpo", "pista limpa", "qual o sof"):
        assert CommandRouter.is_corrupted_or_noise(valid) is False, valid


def test_gemini_503_retries_once_and_429_does_not_set_fatal_key_error() -> None:
    strat = RaceStrategist(api_key="AIzaSyFakeTestKeyForUnitTests1234567890", model="gemini-3.5-flash-lite")
    state = _make_state()
    calls = {"n": 0}

    class _FakeChunk:
        def __init__(self, text: str) -> None:
            self.text = text

    class _FakeModels:
        @staticmethod
        def generate_content_stream(**_kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("503 UNAVAILABLE high demand")
            return iter([_FakeChunk('{"reply": "Ritmo firme na volta.", "actions": []}')])

    class _FakeClient:
        models = _FakeModels()

    with patch.object(strat, "_get_client", return_value=_FakeClient()), patch("src.ai.strategist.time.sleep", return_value=None):
        resp = strat.ask("vale a pena forcar agora?", state, speak=False)
    assert resp.source == "gemini"
    assert calls["n"] == 2
    assert "Ritmo firme" in resp.text

    # 429 nao deve marcar chave como invalida em last_api_error
    class _FakeModels429:
        @staticmethod
        def generate_content_stream(**_kwargs):
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")

    class _FakeClient429:
        models = _FakeModels429()

    with patch.object(strat, "_get_client", return_value=_FakeClient429()):
        resp_429 = strat.ask("vale a pena forcar agora?", state, speak=False)
    assert resp_429.source == "local_fallback"
    assert strat.last_api_error is None


def test_fuel_auto_zero_liters_and_web_bridge_state_cache() -> None:
    # Tanque cheio (20 L > (5 + 0.8) * 2.5 = 14.5 L) -> 0 L necessarios
    full_state = _make_state(fuel_l=20.0, avg_fuel=2.5)
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)
    res = CommandRouter().try_handle_local("combustivel ate o fim", full_state, pit)
    assert res.handled is True
    assert "suficiente até o fim" in res.reply.lower()
    assert "0 litros" not in res.reply.lower()

    tmp = Path(tempfile.mkdtemp(prefix="apex_bridge_cache_"))
    try:
        settings = load_settings(Path("config/settings.default.yaml"))
        settings["obs"] = {"enabled": False, "port": 14751}
        settings["companion"] = {"enabled": False, "port": 14782, "allow_controls": False, "pin": ""}
        settings["voice"]["enabled"] = False
        cfg_path = tmp / "settings.yaml"
        cfg_path.write_text("", encoding="utf-8")

        app = RaceEngineerApp(
            settings=settings,
            config_path=cfg_path,
            mode="mock",
            dry_run_audio=True,
            enable_voice=False,
            env_path=tmp / ".env",
        )
        app.session_store = SessionStore(base_dir=tmp / "sessions", mock_dir=tmp / "mock_sessions")
        app.lap_analyzer.session_store = app.session_store
        app.track_map.cache_dir = tmp / "track_maps"
        app._latest_state = app.telemetry.read_state()

        bridge = WebUIBridge(app, host="127.0.0.1", port=0)
        p1 = bridge.build_state_payload()
        p2 = bridge.build_state_payload()
        assert p1["obs"]["specs"] is p2["obs"]["specs"]

        times = []
        for _ in range(200):
            t0 = time.perf_counter()
            bridge.build_state_payload()
            times.append((time.perf_counter() - t0) * 1000)
        assert statistics.mean(times) < 1.5, f"build_state_payload ainda lento: {statistics.mean(times):.3f} ms"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
