from __future__ import annotations

import asyncio
import math
from pathlib import Path
from typing import Any

import edge_tts
from PySide6.QtWidgets import QApplication

from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.ai.strategist import RaceStrategist
from src.audio.tts_client import EdgeTTSClient
from src.main import RaceEngineerApp
from src.telemetry.lap_analyzer import CornerDef, CornerPass, LapCornerAnalyzer
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.session_store import SessionStore
from src.telemetry.state import (
    DriverInputState,
    FuelState,
    IncidentState,
    PitState,
    RaceState,
    TimingState,
    TrackSurface,
)
from src.ui.desktop.window import PitWallWindow


def _frame(
    *,
    lap: int,
    dist: float,
    lt: float,
    speed: float = 135.0,
    steer: float = 0.0,
    brake: float = 0.0,
    throttle: float = 0.9,
    fuel_l: float = 7.0,
    session_type: str = "Race",
) -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        track_name="Motorsport Arena Oschersleben",
        car_name="Formula Vee - Classic",
        session_type=session_type,
        session_environment="online_official",
        speed_kph=speed,
        gear=3,
        fuel=FuelState(level_l=fuel_l, max_capacity_l=20.0),
        timing=TimingState(current_lap=lap, lap_dist_pct=dist, current_lap_time_sec=lt),
        incidents=IncidentState(track_surface=TrackSurface.ON_TRACK),
        pit=PitState(on_pit_road=False, in_pit_stall=False),
        inputs=DriverInputState(throttle=throttle, brake=brake, steering_rad=steer),
    )


def test_strategist_classifies_401_402_403_and_ui_banner_alerts_and_clears(tmp_path: Path, monkeypatch) -> None:
    qapp = QApplication.instance() or QApplication([])
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    cfg = load_settings(Path("config/settings.default.yaml"))
    cfg["ui"] = {"show_discord_card": False}
    cfg["obs"] = {"enabled": False, "port": 14801}
    app = RaceEngineerApp(
        cfg,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    app.strategist.set_api_key("AQ.TestInvalidKey1234567890")
    win = PitWallWindow(app)
    win.show()
    qapp.processEvents()

    state = MockTelemetryClient().read_state()

    def _raise_503(_q: str, _ctx: str):
        raise RuntimeError("503 UNAVAILABLE. High demand.")

    monkeypatch.setattr(app.strategist, "_call_gemini_structured", _raise_503)
    resp_503 = app.strategist.ask("como esta a corrida", state, speak=False)
    assert resp_503.source == "local_fallback"
    assert app.strategist.last_api_error is None
    win._sync_ai_banner()
    qapp.processEvents()
    assert win._offline_ai_banner.isVisible() is False

    def _raise_401(_q: str, _ctx: str):
        raise RuntimeError("401 UNAUTHENTICATED ACCESS_TOKEN_TYPE_UNSUPPORTED API key not valid.")

    monkeypatch.setattr(app.strategist, "_call_gemini_structured", _raise_401)
    resp_401 = app.strategist.ask("quais overlays eu tenho", state, speak=False)
    assert resp_401.source == "local_fallback"
    assert app.strategist.last_api_error is not None
    assert "401" in app.strategist.last_api_error

    win._refresh_ui()
    qapp.processEvents()
    assert win._offline_ai_banner.isVisible() is True
    assert "401" in win._lbl_offline_ai.text()
    assert win._btn_setup_api.text() == "Corrigir Chave API"

    # Dismiss hides banner only for this error message
    win._dismiss_offline_ai_banner()
    qapp.processEvents()
    assert win._offline_ai_banner.isVisible() is False

    # Updating API key clears last_api_error and keeps banner hidden
    app.strategist.set_api_key("AIzaNewValidKey12345678901234567890")
    assert app.strategist.last_api_error is None
    win._sync_ai_banner()
    qapp.processEvents()
    assert win._offline_ai_banner.isVisible() is False

    # 402 and 403 classification check
    strat = RaceStrategist()
    strat.set_api_key("AIzaTestKey12345678901234567890")
    monkeypatch.setattr(strat, "_call_gemini_structured", lambda _q, _c: (_ for _ in ()).throw(RuntimeError("402 prepayment credits depleted")))
    strat.ask("status?", state, speak=False)
    assert strat.last_api_error is not None and "402" in strat.last_api_error

    strat.set_api_key("AIzaTestKey403_1234567890123456")
    monkeypatch.setattr(strat, "_call_gemini_structured", lambda _q, _c: (_ for _ in ()).throw(RuntimeError("403 PERMISSION_DENIED")))
    strat.ask("status?", state, speak=False)
    assert strat.last_api_error is not None and "403" in strat.last_api_error

    win.close()
    app.stop()


def test_edge_tts_faster_bounded_timeouts(monkeypatch) -> None:
    captured: dict[str, Any] = {}

    class _FakeCommunicate:
        def __init__(self, text: str, **kwargs: Any) -> None:
            captured["text"] = text
            captured.update(kwargs)

        async def stream(self):
            yield {"type": "audio", "data": b"fake_mp3"}

    monkeypatch.setattr(edge_tts, "Communicate", _FakeCommunicate)
    client = EdgeTTSClient(voice_name="pt-BR-AntonioNeural", rate="+40%")
    out = asyncio.run(client._fetch_mp3("Teste rapido"))
    assert out == b"fake_mp3"
    assert captured["connect_timeout"] <= 4
    assert captured["receive_timeout"] <= 8
    assert captured["max_retries"] <= 2
    assert captured["connector"].force_close is True


def test_lap_analyzer_ignores_stale_lap_time_carryover_and_ghost_prelap(tmp_path: Path) -> None:
    store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    analyzer = LapCornerAnalyzer(output_dir=tmp_path / "sessions", session_store=store)

    # Pre-lap standing grid: 2 empty frames then Lap 1 starts -> must NOT emit ghost LapRecord
    analyzer.record_frame(_frame(lap=0, dist=0.99, lt=0.0, speed=0.0, fuel_l=7.0))
    analyzer.record_frame(_frame(lap=1, dist=0.002, lt=0.1, speed=10.0, fuel_l=7.0))
    assert analyzer.laps == []

    def _run_lap(lap_num: int, lap_total: float, fuel_start: float, fuel_end: float, stale_prefix_lt: float | None = None) -> None:
        steps = 120
        for i in range(steps):
            frac = i / float(steps)
            dist = 0.005 + frac * 0.985
            if stale_prefix_lt is not None and i < 4:
                lt = stale_prefix_lt + i * 0.4
            else:
                lt = frac * lap_total
            speed = 145.0
            steer = 0.0
            brake = 0.0
            if 0.14 <= dist <= 0.24:
                drop = math.sin(((dist - 0.14) / 0.10) * math.pi)
                speed = 145.0 - 65.0 * drop
                steer = 0.42 * drop
                brake = 0.55 if dist < 0.19 else 0.0
            elif 0.55 <= dist <= 0.65:
                drop = math.sin(((dist - 0.55) / 0.10) * math.pi)
                speed = 145.0 - 55.0 * drop
                steer = -0.38 * drop
                brake = 0.45 if dist < 0.60 else 0.0
            analyzer.record_frame(
                _frame(
                    lap=lap_num,
                    dist=dist,
                    lt=lt,
                    speed=speed,
                    steer=steer,
                    brake=brake,
                    fuel_l=fuel_start + (fuel_end - fuel_start) * frac,
                )
            )

    _run_lap(1, 118.9, 7.0, 6.4)
    # Lap 2 starts with stale LapCurrentLapTime carried over from Lap 1 (119.2..120.4s)
    _run_lap(2, 107.2, 6.4, 5.8, stale_prefix_lt=119.2)
    analyzer.record_frame(_frame(lap=3, dist=0.004, lt=107.5, speed=145.0, fuel_l=5.8))

    assert len(analyzer.laps) == 2
    assert analyzer.laps[0].lap_time_sec is not None and 117.0 <= analyzer.laps[0].lap_time_sec <= 119.5
    assert analyzer.laps[1].lap_time_sec is not None and 105.0 <= analyzer.laps[1].lap_time_sec <= 108.5
    assert analyzer.laps[1].clean is True


def test_live_coach_silences_extreme_incident_loss_above_3s(tmp_path: Path) -> None:
    store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    analyzer = LapCornerAnalyzer(
        output_dir=tmp_path / "sessions",
        session_store=store,
        min_callout_interval_sec=10.0,
        loss_threshold_sec=0.48,
        max_loss_callout_sec=3.0,
        min_baseline_laps=2,
    )
    analyzer._corners = [
        CornerDef(
            corner_id=1,
            entry_start_pct=0.10,
            apex_pct=0.16,
            exit_end_pct=0.22,
            ref_entry_speed_kph=150.0,
            ref_apex_speed_kph=82.0,
            ref_exit_speed_kph=106.0,
        )
    ]
    for lap in (1, 2, 3):
        analyzer._history_by_corner.setdefault(1, []).append(
            CornerPass(1, lap, 12.0, 150.0, 12.0, 0.5, 0.0, 16.0, 82.0, 3, 16.0, 106.0, True)
        )

    st = _frame(lap=4, dist=0.24, lt=30.0)
    spin_pass = CornerPass(1, 4, 17.6, 82.0, 13.0, 0.3, 0.0, 15.0, 52.0, 2, 15.0, 105.0, True)
    assert analyzer._evaluate_live_callout(spin_pass, st) is None

    normal_loss = CornerPass(1, 4, 12.85, 148.0, 12.0, 0.5, 0.0, 16.0, 74.0, 3, 16.0, 104.0, True)
    callout = analyzer._evaluate_live_callout(normal_loss, st)
    assert callout is not None
    assert callout.kind == "loss"


def test_command_router_fuel_only_without_liters_and_nao_trocar_os_pneus() -> None:
    router = CommandRouter()

    # 1) Practice with 45 L + 4 tires + WS programmed, no laps_remain -> keeps 45 L, clears tires & WS
    mock_prac = MockTelemetryClient()
    pit_prac = PitController(telemetry_client=mock_prac, audio_player=None, announce_confirmations=False)
    st_prac = RaceState(
        connected=True,
        session_type="Practice",
        session_laps_remain=None,
        fuel=FuelState(level_l=23.7, max_capacity_l=50.0, avg_per_lap_l=None),
        pit=PitState(pit_sv_flags=0x10 | 0x0F | 0x20, pit_sv_fuel_l=45.0),
    )
    res1 = router.try_handle_local("quero entrar no box e apenas abastecer", st_prac, pit_prac)
    assert res1.handled is True
    actions1 = [(h.action, h.value) for h in pit_prac.history]
    assert actions1[0] == ("clear", 0)
    assert ("fuel", 45) in actions1
    assert not any(h.command_type == "chat_macro" for h in pit_prac.history)
    assert "45 litros mantidos" in res1.reply

    # 2) Race with laps_remain + avg -> clear_all + auto fuel + chat macro 1
    mock_race = MockTelemetryClient()
    pit_race = PitController(telemetry_client=mock_race, audio_player=None, announce_confirmations=False)
    st_race = RaceState(
        connected=True,
        session_type="Race",
        session_laps_remain=10,
        fuel=FuelState(level_l=5.0, max_capacity_l=60.0, avg_per_lap_l=2.5),
        pit=PitState(pit_sv_flags=0x0F | 0x20, pit_sv_fuel_l=0.0),
    )
    res2 = router.try_handle_local("quero entrar no box e apenas abastecer", st_race, pit_race)
    assert res2.handled is True
    assert pit_race.history[0].action == "clear"
    assert any(h.action == "fuel" and h.value >= 20 for h in pit_race.history)
    assert "calculados até o fim" in res2.reply

    # 3) "eu quero entrar no box e nao trocar os pneus em apenas abastecer" -> no duplicate clear_tires
    parsed3 = router.parse_local_actions("eu quero entrar no box e nao trocar os pneus em apenas abastecer")
    names3 = [a.name for a in parsed3]
    assert names3[0] == "clear_all"
    assert "clear_tires" not in names3
    assert "set_fuel_only" in names3
    assert "send_chat_macro" not in names3

    # 4) Standalone "nao quero trocar os pneus" resolves locally to clear_tires
    mock_t = MockTelemetryClient()
    pit_t = PitController(telemetry_client=mock_t, audio_player=None, announce_confirmations=False)
    res4 = router.try_handle_local("nao quero trocar os pneus", st_prac, pit_t)
    assert res4.handled is True
    assert [(h.action, h.value) for h in pit_t.history] == [("clear_tires", 0)]
