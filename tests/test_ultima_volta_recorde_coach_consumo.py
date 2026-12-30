"""Regressoes vistas nos registros reais de VIR (2026-12-30)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket

import pytest

from src.ai.strategist import RaceStrategist
from src.telemetry.iracing_client import IRacingClient
from src.telemetry.lap_analyzer import CornerPass, LapCornerAnalyzer
from src.telemetry.session_store import SessionStore
from src.telemetry.state import FuelState, IncidentState, PitState, RaceState, TimingState, TrackSurface

CAR, TRACK = "BMW M2 Racing (G87)", "Virginia International Raceway"
LAP_SEC = 100.0
STEPS = 250


def _frame(lap: int, dist: float, *, lap_sec: float = LAP_SEC, lt: float | None = None, pos: int = 3, **kw) -> RaceState:
    finished = kw.pop("finished", False)
    return RaceState(
        connected=True,
        is_on_track=True,
        track_name=TRACK,
        car_name=CAR,
        session_type="Race",
        session_environment="offline",
        session_state=5 if finished else 4,
        active_flags=["checkered"] if finished else [],
        race_finished=finished,
        player_position=pos,
        total_cars=12,
        speed_kph=kw.pop("speed", 150.0),
        gear=4,
        fuel=FuelState(level_l=40.0 - 1.4 * (lap + dist)),
        timing=TimingState(current_lap=lap, lap_dist_pct=dist, current_lap_time_sec=dist * lap_sec if lt is None else lt),
        incidents=IncidentState(track_surface=TrackSurface.ON_TRACK),
        pit=kw.pop("pit", PitState()),
    )


def _drive(an: LapCornerAnalyzer, lap: int, start: float = 0.0, end: float = 1.0, **kw) -> None:
    for i in range(int(start * STEPS), int(end * STEPS)):
        an.record_frame(_frame(lap, i / STEPS, **kw))


@pytest.fixture
def analyzer(tmp_path: Path) -> LapCornerAnalyzer:
    store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    return LapCornerAnalyzer(output_dir=tmp_path / "sessions", session_store=store)


def _saved(an: LapCornerAnalyzer) -> dict:
    assert an.session_file is not None
    return json.loads(an.session_file.read_text(encoding="utf-8"))


# --- 1. Ultima volta -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("flag_at", [0.02, 0.4, 0.996])
def test_last_lap_is_saved_when_leader_takes_flag_before_player(analyzer, flag_at: float) -> None:
    _drive(analyzer, 1, lap_sec=110.0)
    _drive(analyzer, 2, end=flag_at)
    _drive(analyzer, 2, start=flag_at, finished=True)
    analyzer.record_frame(_frame(3, 0.002, finished=True))
    _drive(analyzer, 3, start=0.01, finished=True, lap_sec=160.0)  # resfriamento
    analyzer.record_frame(_frame(4, 0.002, finished=True))

    laps = analyzer.laps
    assert [l.lap for l in laps] == [1, 2]
    assert laps[-1].clean and laps[-1].lap_time_sec == pytest.approx(99.6, abs=0.5)
    assert laps[-1].fuel_used_l == pytest.approx(1.4, abs=0.05)
    assert _saved(analyzer)["laps"][-1]["lap_time_sec"] == laps[-1].lap_time_sec


@pytest.mark.parametrize("counter_lag", [0, 1])
def test_winner_last_lap_saved_when_flag_and_line_come_together(analyzer, counter_lag: int) -> None:
    """Vencendo, a bandeira surge no tick da linha, as vezes com o contador de volta atrasado e o relogio ja zerado."""
    _drive(analyzer, 1, pos=1)
    _drive(analyzer, 2, pos=1)
    analyzer.record_frame(_frame(2, 0.998, pos=1, lt=0.0, finished=True))
    if counter_lag:
        analyzer.record_frame(_frame(2, 0.001, pos=1, finished=True))
    _drive(analyzer, 3, start=0.004, pos=1, finished=True, lap_sec=160.0)
    analyzer.record_frame(_frame(4, 0.002, pos=1, finished=True))

    assert [l.lap for l in analyzer.laps] == [1, 2]
    assert analyzer.laps[-1].lap_time_sec == pytest.approx(99.6, abs=0.5)


def test_winner_cooldown_lap_not_recorded_when_flag_comes_one_tick_after_line(analyzer) -> None:
    _drive(analyzer, 1, pos=1)
    _drive(analyzer, 2, pos=1)
    analyzer.record_frame(_frame(3, 0.001, pos=1))
    _drive(analyzer, 3, start=0.004, pos=1, finished=True, lap_sec=160.0)
    analyzer.record_frame(_frame(4, 0.002, pos=1, finished=True))
    assert [l.lap for l in analyzer.laps] == [1, 2]


def test_crash_on_last_lap_keeps_real_final_position_and_no_fake_lap(analyzer) -> None:
    _drive(analyzer, 1, pos=1)
    _drive(analyzer, 2, end=0.95, pos=1)
    assert _saved(analyzer)["final_position"] == 1

    analyzer._last_result_save = 0.0  # pula o intervalo minimo entre gravacoes
    analyzer.record_frame(_frame(2, 0.95, pos=3, finished=True, speed=0.0))
    # Guincho para o box logo depois da linha: nao pode virar volta completa
    analyzer.record_frame(_frame(2, 0.06, pos=3, finished=True, pit=PitState(on_pit_road=True, in_pit_stall=True)))
    analyzer.record_frame(_frame(2, 0.06, pos=0, finished=True))

    assert [l.lap for l in analyzer.laps] == [1]
    assert _saved(analyzer)["final_position"] == 3


def test_offline_restart_after_checkered_records_again(analyzer) -> None:
    _drive(analyzer, 1)
    _drive(analyzer, 2, end=0.4)
    _drive(analyzer, 2, start=0.4, finished=True)
    analyzer.record_frame(_frame(3, 0.002, finished=True))
    _drive(analyzer, 1)
    analyzer.record_frame(_frame(2, 0.002))
    assert [l.lap for l in analyzer.laps] == [1, 2, 1]


# --- 2. Recorde ----------------------------------------------------------------------------------------------


def _store_with_session(tmp_path: Path, best: float | None, fuel: float | None = None, env: str = "offline", name: str = "a") -> tuple[SessionStore, Path]:
    store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    path = store.env_dir(CAR, TRACK, env) / f"{name}_telemetry.json"
    store.update_profile_from_session(
        car_name=CAR, track_name=TRACK, environment=env, session_type="Race", session_file=path,
        laps=[{"lap": 2, "lap_time_sec": best, "clean": True, "fuel_used_l": fuel}], corner_summary=[],
    )
    return store, path


def _timed(last: float | None, best: float | None) -> RaceState:
    st = _frame(5, 0.1)
    st.timing.last_lap_time_sec, st.timing.best_lap_time_sec = last, best
    return st


def test_faster_last_lap_is_reported_as_the_record(tmp_path: Path) -> None:
    """Caso real: a IA disse 'ultima volta 1:40.7, mas seu recorde e 1:42.0'."""
    store, _ = _store_with_session(tmp_path, 101.994)
    cmp_ = store.get_lap_comparison(_timed(100.7, 100.7))
    assert cmp_["recorde_atual"] == "1:40.700"
    assert cmp_["recorde_antes_desta_sessao"] == "1:41.994"
    assert cmp_["bateu_recorde_nesta_sessao"] is True
    assert cmp_["ultima_volta_vs_recorde"] == "a última volta é o recorde"


def test_comparison_ignores_current_session_file_and_handles_missing_data(tmp_path: Path) -> None:
    store, current = _store_with_session(tmp_path, 100.7)
    cmp_ = store.get_lap_comparison(_timed(102.2, 100.7), current)
    assert cmp_["recorde_antes_desta_sessao"] is None
    assert cmp_["bateu_recorde_nesta_sessao"] is None
    assert cmp_["ultima_volta_vs_recorde"] == "1.500s mais lenta que o recorde"

    uncounted = store.get_lap_comparison(_timed(99.7, None))
    assert "1.000s mais rápida" in uncounted["ultima_volta_vs_recorde"]
    assert uncounted["recorde_atual"] == "1:40.700"

    empty = SessionStore(base_dir=tmp_path / "x", mock_dir=tmp_path / "y")
    assert empty.get_lap_comparison(_timed(None, None)) is None


def test_ai_context_never_sends_a_record_slower_than_the_live_best(tmp_path: Path) -> None:
    store, _ = _store_with_session(tmp_path, 101.994)
    ctx = RaceStrategist(session_store=store).build_context(_timed(100.7, 100.7), "qual o meu recorde offline?")
    assert ctx["comparativo_tempos"]["recorde_atual"] == "1:40.700"
    assert ctx["career_history"]["pb_offline_sec"] == 100.7


# --- 3. Coach ------------------------------------------------------------------------------------------------


def _pass(lap: int, sec: float) -> CornerPass:
    return CornerPass(1, lap, sec, 180.0, 9.0, 0.8, 0.0, 11.0, 90.0, 3, 12.0, 106.0, True)


def test_coach_does_not_announce_gain_against_race_start_lap(analyzer) -> None:
    """Tempos reais da curva 1 em VIR: anunciava 'Ganhou 2.8 segundos' na volta 3."""
    analyzer.record_frame(_frame(1, 0.0))
    analyzer._record_corner_history(1, _pass(1, 14.1))
    analyzer._record_corner_history(1, _pass(2, 13.2))
    assert [p.lap for p in analyzer._history_by_corner[1]] == [2]
    assert analyzer._evaluate_live_callout(_pass(3, 10.8), _frame(3, 0.13)) is None


def test_coach_silences_implausible_gain_but_keeps_real_one(analyzer) -> None:
    analyzer.record_frame(_frame(2, 0.0))
    for lap in (2, 3):
        analyzer._record_corner_history(1, _pass(lap, 13.0))
    assert analyzer._evaluate_live_callout(_pass(4, 10.8), _frame(4, 0.13)) is None
    real = analyzer._evaluate_live_callout(_pass(4, 12.4), _frame(4, 0.13))
    assert real is not None and real.kind == "gain" and real.delta_sec == pytest.approx(-0.6)


# --- 4. Consumo ----------------------------------------------------------------------------------------------


def test_recent_avg_fuel_prefers_same_environment(tmp_path: Path) -> None:
    store, _ = _store_with_session(tmp_path, 100.0, fuel=1.43)
    assert store.get_recent_avg_fuel(CAR, TRACK, "offline") == pytest.approx(1.43)
    assert store.get_recent_avg_fuel(CAR, TRACK, "online_official") == pytest.approx(1.43)
    _store_with_session(tmp_path, 100.0, fuel=1.50, env="online_official", name="b")
    assert store.get_recent_avg_fuel(CAR, TRACK, "online_official") == pytest.approx(1.50)
    assert store.get_recent_avg_fuel("Outro", TRACK, "offline") is None
    assert store.get_recent_avg_fuel(CAR, TRACK, "mock") is None


class _FakeSDK:
    def __init__(self) -> None:
        self.data = {
            "SessionNum": 0,
            "DriverInfo": {"DriverCarIdx": 0, "Drivers": [{"CarIdx": 0, "CarScreenName": CAR, "UserName": "P"}]},
            "WeekendInfo": {"TrackDisplayName": TRACK},
            "SessionInfo": {"Sessions": [{"SessionType": "Race"}]},
        }
        self.update = 1

    def __getitem__(self, key: str):
        return self.data.get(key)

    def get_session_info_update_by_key(self, _key: str) -> int:
        return self.update


def test_client_loads_saved_fuel_once_and_live_average_wins() -> None:
    client = IRacingClient()
    client._ir = sdk = _FakeSDK()
    calls: list[tuple[str, str, str]] = []
    client.fuel_history_lookup = lambda *key: calls.append(key) or 1.43
    for _ in range(3):
        sdk.update += 1
        client._refresh_session_yaml_if_needed()
    assert calls == [(CAR, TRACK, "offline")]
    assert client._prior_session_avg_fuel_l == 1.43

    client._lap_fuel_history.append(1.6)
    assert client._compute_filtered_avg_fuel() == 1.6


def test_client_survives_broken_fuel_history() -> None:
    client = IRacingClient()
    client._ir = _FakeSDK()

    def _boom(*_key: str) -> float:
        raise OSError("disco")

    client.fuel_history_lookup = _boom
    client._refresh_session_yaml_if_needed()
    assert client._prior_session_avg_fuel_l is None


def test_snapshot_tells_ai_when_average_is_historical() -> None:
    st = _frame(1, 0.0)
    st.fuel = FuelState(level_l=45.0, avg_per_lap_l=1.43, laps_remaining=31.4, avg_is_historical=True)
    assert st.to_ai_snapshot()["fuel"]["avg_from_previous_sessions"] is True


# --- Isolamento da suite -------------------------------------------------------------------------------------


def test_suite_never_sees_real_keys_or_external_network() -> None:
    assert RaceStrategist().is_configured is False
    assert not any(v for k, v in os.environ.items() if k.startswith(("GROQ_API_KEY", "GEMINI_API_KEY")))
    with pytest.raises(OSError, match="bloqueada"):
        socket.create_connection(("api.groq.com", 443), timeout=1)
    with pytest.raises(OSError, match="bloqueada"):
        socket.create_connection(("1.1.1.1", 443), timeout=1)
