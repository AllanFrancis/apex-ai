from __future__ import annotations

import pytest

from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from src.actions.command_router import CommandRouter, VALID_OVERLAY_IDS
from src.actions.pit_controller import PitController
from src.ai.strategist import RaceStrategist
from src.main import RaceEngineerApp
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import FuelState, RaceState, TimingState
from src.ui.desktop.extra_overlays import ApexAIOverlayWidget
from src.ui.desktop.overlays import DEFAULT_OVERLAY_CONFIG, OverlayManager

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


def _make_state(*, connected: bool = True, is_on_track: bool = True) -> RaceState:
    return RaceState(
        connected=connected,
        is_on_track=is_on_track,
        player_position=4,
        total_cars=10,
        sof=1282,
        track_name="Langley Speedway",
        car_name="Mini Stock",
        fuel=FuelState(level_l=34.5, avg_per_lap_l=0.1, laps_remaining=345.0, max_capacity_l=45.0),
        timing=TimingState(current_lap=19, last_lap_time_sec=17.9, best_lap_time_sec=17.62),
    )


def test_apex_ai_native_overlay_widget_manager_and_reset(tmp_path: Path) -> None:
    _ = QApplication.instance() or QApplication([])
    assert "apex_ai" in DEFAULT_OVERLAY_CONFIG
    assert "apex_ai" in VALID_OVERLAY_IDS

    # Renderizar widget em multiplos estados sem erros de QPainter
    widget = ApexAIOverlayWidget()
    widget.resize(420, 116)
    img = QImage(420, 116, QImage.Format.Format_ARGB32_Premultiplied)
    scenarios = [
        (_make_state(connected=False, is_on_track=False), {}, False),
        (_make_state(connected=True, is_on_track=False), {"voice_enabled": True, "voice_status": "listening"}, False),
        (
            _make_state(connected=True, is_on_track=True),
            {
                "voice_enabled": True,
                "is_speaking": True,
                "output_rms": 0.4,
                "last_pilot": {"text": "qual o combustivel?"},
                "last_reply": {"text": "Você tem 34.5 litros no tanque."},
                "last_action": {"text": "barra de delta ativado"},
            },
            False,
        ),
        (_make_state(connected=False, is_on_track=False), {}, True),
    ]
    for st, live, preview in scenarios:
        widget.set_preview_mode(preview)
        widget.set_live_data(st, live)
        img.fill(0)
        widget.render(img)

    # OverlayManager inclui apex_ai e exibe conectado mesmo fora da pista
    mgr = OverlayManager(
        get_state=lambda: _make_state(connected=True, is_on_track=False),
        initial_config={"locked": True, "apex_ai": {"enabled": True}},
        get_apex_live=lambda: {"voice_enabled": True, "voice_status": "listening"},
    )
    try:
        assert "apex_ai" in mgr.windows
        assert mgr._should_show_overlay("apex_ai", _make_state(connected=True, is_on_track=False)) is True
        assert mgr._should_show_overlay("apex_ai", _make_state(connected=False, is_on_track=False)) is False
    finally:
        mgr.close_all()

    # reset_overlay_positions reseta apex_ai
    settings = load_settings(Path("config/settings.default.yaml"))
    settings["obs"] = {"enabled": False, "port": 14761}
    settings["voice"]["enabled"] = False
    settings["overlays"]["apex_ai"] = {"enabled": True, "x": 123, "y": 456, "w": 420, "h": 116}
    app = RaceEngineerApp(
        settings=settings,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    updated = app.reset_overlay_positions()
    assert updated["apex_ai"]["x"] is None and updated["apex_ai"]["y"] is None


def test_speech_speed_and_voice_switch_commands_no_download_in_race(tmp_path: Path) -> None:
    settings = load_settings(Path("config/settings.default.yaml"))
    settings["obs"] = {"enabled": False, "port": 14762}
    settings["voice"]["enabled"] = False
    settings["audio"]["tts_provider"] = "piper"
    settings["audio"]["piper_voice"] = "pt_BR-faber-medium"
    settings["audio"]["piper_speed"] = 1.18
    app = RaceEngineerApp(
        settings=settings,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    state = _make_state()

    # Velocidade da fala por comando local
    r_fast = app.strategist.ask("fala mais rápido", state, speak=False)
    assert r_fast.source == "local_command"
    assert "13 por cento mais rápida" in r_fast.text
    assert app.settings["audio"]["piper_speed"] == 1.33
    assert app.settings["audio"]["volume"] == 100  # nao alterou volume!

    r_slow = app.strategist.ask("fala mais devagar", state, speak=False)
    assert r_slow.source == "local_command"
    assert "fala na velocidade normal" in r_slow.text

    r_set = app.strategist.ask("velocidade da fala em 1.4", state, speak=False)
    assert r_set.source == "local_command"
    assert "19 por cento mais rápida" in r_set.text

    r_norm = app.strategist.ask("velocidade normal da voz", state, speak=False)
    assert r_norm.source == "local_command"
    assert "fala na velocidade normal" in r_norm.text

    # Troca para voz NAO baixada (Cadu) -> NAO baixa durante a corrida e avisa sem "Confirmado:"
    fake_catalog = [
        {"id": "piper:pt_BR-faber-medium", "provider": "piper", "voice": "pt_BR-faber-medium", "label": "Faber (Padrão)", "gender": "M", "mode": "offline", "installed": True},
        {"id": "piper:pt_BR-cadu-medium", "provider": "piper", "voice": "pt_BR-cadu-medium", "label": "Cadu (Grave Local)", "gender": "M", "mode": "offline", "installed": False},
        {"id": "edge:pt-BR-FranciscaNeural", "provider": "edge", "voice": "pt-BR-FranciscaNeural", "label": "Francisca (BR Online)", "gender": "F", "mode": "online", "installed": True},
    ]
    with (
        patch("src.main.list_voice_catalog", return_value=fake_catalog),
        patch("src.main.download_piper_voice") as mock_dl,
        patch.object(app, "select_voice", wraps=app.select_voice) as mock_sel,
    ):
        r_missing = app.strategist.ask("troca a voz para Cadu", state, speak=False)
        assert mock_dl.call_count == 0
        assert "ainda não foi baixada" in r_missing.text
        assert not r_missing.text.startswith("Confirmado:")
        assert "Faber" in r_missing.text

        # Troca para voz disponivel (Francisca) -> troca sem download
        with patch("src.main.is_piper_model_available", return_value=True):
            r_ok = app.strategist.ask("troca para voz feminina", state, speak=False)
        assert mock_dl.call_count == 0
        assert mock_sel.called
        assert "Francisca" in r_ok.text
        assert r_ok.text.startswith("Confirmado:")

    # Pergunta informativa continua sendo factual
    r_info = app.strategist.ask("como trocar de voz?", state, speak=False)
    assert r_info.source == "local_factual"
    assert "9 vozes" in r_info.text.lower()  # voz/voz-helena-offline: a Helena e a quinta offline


def test_oval_log_fixes_and_conversational_history_for_nao_entendi() -> None:
    router = CommandRouter()
    state = _make_state()
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)

    # 1) Whisper "ativaram o overlay de delta" e controle do overlay apex_ai
    res_delta = router.try_handle_local("ativaram o overlay de delta", state, pit, overlay_handler=MagicMock())
    assert res_delta.handled is True
    assert "barra de delta ativada" in res_delta.executed_descriptions

    ov_mock = MagicMock()
    res_apex_on = router.try_handle_local("mostra o overlay do apex", state, pit, overlay_handler=ov_mock)
    assert res_apex_on.handled is True
    ov_mock.assert_called_with({"apex_ai": {"enabled": True}})

    ov_mock.reset_mock()
    res_apex_off = router.try_handle_local("oculta a bolinha da ia", state, pit, overlay_handler=ov_mock)
    assert res_apex_off.handled is True
    ov_mock.assert_called_with({"apex_ai": {"enabled": False}})

    # 2) "desativa tudo no box" -> clear_all (sem afetar "desativa todos os overlays")
    res_clear = router.try_handle_local("desativa tudo no box", state, pit)
    assert res_clear.handled is True
    assert "box limpo" in res_clear.executed_descriptions

    res_ov_all = router.try_handle_local("desativa todos os overlays", state, pit, overlay_handler=ov_mock)
    assert res_ov_all.handled is True
    assert "todos os overlays ocultados" in res_ov_all.executed_descriptions

    # 3) Correcoes foneticas reais dos logs do oval
    assert router.try_handle_factual_query("call plan de box", state).handled is True
    assert router.try_handle_factual_query("soficais", state).handled is True
    assert any(a.name == "fast_repair" for a in router.parse_local_actions("ativando box, apenas repair o rapido"))

    # 4) Historico reforca ULTIMA FALA DO ENGENHEIRO + preserva corner_analysis em "nao entendi" + callout automatico
    fake_analyzer = MagicMock()
    fake_analyzer.build_ai_summary.return_value = {"corners": [{"id": 1, "gain_s": 0.2}]}
    strat = RaceStrategist(lap_analyzer=fake_analyzer, provider_keys={})
    strat._record_turn(
        state,
        "como faço para ser mais rapido",
        "Foque na entrada da curva um e da curva cinco.",
        [],
    )
    hist_block = strat._format_history_block()
    assert "ÚLTIMA FALA DO ENGENHEIRO" in hist_block
    assert "curva um e da curva cinco" in hist_block

    ctx = strat.build_context(state, question="não entendi")
    assert "corner_analysis" in ctx

    fb_reply = strat._local_fallback_with_history("não entendi", state)
    assert "Repetindo:" in fb_reply and "curva um" in fb_reply

    strat.record_radio_callout(state, "coach_c5_1", "Ótima passagem na curva cinco!")
    assert "Ótima passagem na curva cinco!" in strat._format_history_block()
    assert "Ótima passagem na curva cinco!" in strat._local_fallback_with_history("pode repetir?", state)


def test_apex_ai_fluid_orb_and_optional_context_cards() -> None:
    from src.telemetry.state import RivalInfo, TrackWetness
    from src.telemetry.track_map import build_interlagos_preset
    from src.ui.desktop.extra_overlays import detect_apex_context_card
    from src.ui.overlay_host import apply_bridge_messages_to_state

    _ = QApplication.instance() or QApplication([])

    assert detect_apex_context_card("como está o grid?") == "grid"
    assert detect_apex_context_card("qual o gap pro líder?") == "grid"
    assert detect_apex_context_card("quanto de combustível tenho?") == "fuel"
    assert detect_apex_context_card("como estão os pneus?") == "tires"
    assert detect_apex_context_card("mostra o mapa da pista") == "map"
    assert detect_apex_context_card("vai ter chuva ou vento?") == "weather"
    assert detect_apex_context_card("o que tá marcado no box?") == "pit"
    assert detect_apex_context_card("boa noite") is None

    state = _make_state(connected=True, is_on_track=True)
    state.session_laps_remain = 15
    state.weather.track_temp_c = 34.0
    state.weather.air_temp_c = 25.0
    state.weather.precipitation_pct = 15.0
    state.weather.wind_vel_kph = 12.5
    state.weather.wind_dir_deg = 90.0
    state.weather.track_wetness = TrackWetness.DRY
    state.tires.fl.cold_pressure_bar = 1.52
    state.tires.fl.last_pit_temp_c = 89.0
    state.tires.fl.last_pit_wear_pct = 78.0
    state.pit.pit_sv_flags = 0x10 | 0x0F | 0x20 | 0x40
    state.pit.pit_sv_fuel_l = 35.0
    state.relative = [
        RivalInfo(car_idx=1, driver_name="P3 Rival", car_number="7", position=3, lap_dist_pct=0.5, on_pit_road=False, gap_to_player_sec=-0.6),
        RivalInfo(car_idx=2, driver_name="Você", car_number="44", position=4, lap_dist_pct=0.49, on_pit_road=False, gap_to_player_sec=0.0, is_player=True),
        RivalInfo(car_idx=3, driver_name="P5 Rival", car_number="12", position=5, lap_dist_pct=0.47, on_pit_road=False, gap_to_player_sec=0.9),
    ]
    pts = build_interlagos_preset()

    widget = ApexAIOverlayWidget()
    widget.set_show_context_cards(False)
    widget.set_live_data(
        state,
        {"voice_enabled": True, "voice_status": "listening", "last_pilot": {"text": "como está o grid?"}},
    )
    assert widget.desired_base_height() == widget.BASE_HEIGHT_COMPACT

    widget.set_show_context_cards(True)
    img_exp = QImage(420, widget.BASE_HEIGHT_EXPANDED, QImage.Format.Format_ARGB32_Premultiplied)
    prompts = (
        ("como está o grid?", "grid", "listening"),
        ("quanto de combustível?", "fuel", "speaking"),
        ("desgaste dos pneus?", "tires", "thinking"),
        ("mostra o mapa da pista", "map", "ptt_recording"),
        ("como está a chuva e vento?", "weather", "listening"),
        ("o que tem no box?", "pit", "speaking"),
    )
    for text, expected_card, v_status in prompts:
        widget.set_live_data(
            state,
            {
                "voice_enabled": True,
                "voice_status": v_status,
                "is_speaking": v_status == "speaking",
                "output_rms": 0.45 if v_status == "speaking" else 0.0,
                "voice_rms": 0.25 if v_status == "ptt_recording" else 0.02,
                "last_pilot": {"text": text},
                "last_reply": {"text": f"Resposta sobre {expected_card}."},
            },
            track_points=pts if expected_card == "map" else None,
        )
        assert widget._active_card == expected_card
        assert widget.BASE_HEIGHT_COMPACT < widget.desired_base_height() <= 274
        widget.resize(420, widget.BASE_HEIGHT_EXPANDED)
        img_exp.fill(0)
        widget.render(img_exp)

    # OverlayManager expande/recolhe conforme show_context_cards
    live_payload = {
        "voice_enabled": True,
        "voice_status": "listening",
        "last_pilot": {"text": "como está o grid?"},
    }
    mgr = OverlayManager(
        get_state=lambda: state,
        initial_config={"locked": True, "apex_ai": {"enabled": True, "show_context_cards": False}},
        get_apex_live=lambda: live_payload,
    )
    try:
        mgr._tick_fast()
        assert mgr.windows["apex_ai"].height() == ApexAIOverlayWidget.BASE_HEIGHT_COMPACT
        mgr.apply_config({"locked": True, "apex_ai": {"enabled": True, "show_context_cards": True}})
        mgr._tick_fast()
        assert mgr.windows["apex_ai"].height() == mgr.apex_ai_widget.desired_base_height()
    finally:
        mgr.close_all()

    # apply_bridge_messages_to_state desserializa pneus, vento e pit.scheduled completo
    st_bridge = RaceState()
    apply_bridge_messages_to_state(
        st_bridge,
        {
            "type": "state",
            "session": {"connected": True, "is_on_track": True},
            "weather": {"track_temp_c": 30, "air_temp_c": 22, "precipitation_pct": 10, "wind_vel_kph": 14.5, "wind_dir_deg": 45, "wetness": "Umidade leve"},
            "tires": {
                "compound": "W",
                "stint_laps": 7,
                "fl": {"cold_pressure_bar": 1.61, "last_pit_temp_c": 81, "last_pit_wear_pct": 88},
            },
            "fuel": {"level_l": 20, "pit_sv_fuel_l": 30},
            "pit": {
                "scheduled": {
                    "fuel_enabled": True,
                    "fuel_liters": 30,
                    "tires": ["LF", "RF", "LR", "RR"],
                    "windshield_tearoff": True,
                    "fast_repair": True,
                    "tire_compound": "wet",
                }
            },
        },
    )
    assert st_bridge.weather.wind_vel_kph == 14.5
    assert st_bridge.weather.wind_dir_deg == 45.0
    assert st_bridge.weather.track_wetness == TrackWetness.VERY_LIGHTLY_WET
    assert st_bridge.tires.compound_label == "W"
    assert st_bridge.pit.stint_laps == 7
    assert st_bridge.tires.fl.cold_pressure_bar == 1.61
    assert st_bridge.pit.pit_sv_flags == (0x01 | 0x02 | 0x04 | 0x08 | 0x10 | 0x20 | 0x40)
    assert st_bridge.pit.pit_sv_tire_compound == 1
