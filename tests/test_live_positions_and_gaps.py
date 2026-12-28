from __future__ import annotations

import pytest

from src.telemetry.iracing_client import (
    IRacingClient,
    compute_live_gap_sec,
    compute_live_race_progress,
)


class _FakeIR:
    is_initialized = True
    is_connected = True

    def __init__(self, data: dict):
        self._data = data

    def freeze_var_buffer_latest(self) -> None:
        pass

    def get_session_info_update_by_key(self, _k: str) -> int:
        return 1

    def __getitem__(self, key: str):
        return self._data.get(key)


def _base_driver_info(est_lap_sec: float = 90.0) -> dict:
    return {
        "DriverCarIdx": 1,
        "DriverCarFuelMaxLtr": 100.0,
        "DriverCarRedLine": 8200.0,
        "DriverCarSLShiftRPM": 7600.0,
        "DriverCarEstLapTime": est_lap_sec,
        "Drivers": [
            {
                "CarIdx": 0,
                "UserName": "Lider",
                "CarNumber": "1",
                "IRating": 2400,
                "LicString": "A 4.0",
                "LicSubLevel": 400,
                "CarScreenName": "Ferrari 296 GT3",
                "CarClassID": 1,
                "CarClassShortName": "GT3",
                "CarClassColor": 0xFFFFFF,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
            {
                "CarIdx": 1,
                "UserName": "Erick",
                "CarNumber": "44",
                "IRating": 2200,
                "LicString": "B 3.5",
                "LicSubLevel": 350,
                "CarScreenName": "Ferrari 296 GT3",
                "CarClassID": 1,
                "CarClassShortName": "GT3",
                "CarClassColor": 0xFFFFFF,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
            {
                "CarIdx": 2,
                "UserName": "Rival B",
                "CarNumber": "7",
                "IRating": 2300,
                "LicString": "B 3.0",
                "LicSubLevel": 300,
                "CarScreenName": "Ferrari 296 GT3",
                "CarClassID": 1,
                "CarClassShortName": "GT3",
                "CarClassColor": 0xFFFFFF,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
        ],
    }


def _make_client(payload: dict) -> IRacingClient:
    client = IRacingClient(reconnect_interval_sec=0.0)
    client._ir = _FakeIR(payload)
    client._connected = True
    return client


def test_live_overtake_mid_lap_updates_positions_gaps_and_rivals() -> None:
    payload = {
        "SessionTick": 100,
        "SessionNum": 0,
        "SessionState": 4,  # Racing
        "IsOnTrack": True,
        "PlayerCarIdx": 1,
        "Lap": 3,
        "LapCompleted": 2,
        "LapDistPct": 0.55,
        "LapLastLapTime": 90.0,
        "LapBestLapTime": 89.5,
        "DriverInfo": _base_driver_info(est_lap_sec=90.0),
        "WeekendInfo": {"TrackDisplayName": "Interlagos", "SubSessionID": 1, "Official": 1},
        "SessionInfo": {"Sessions": [{"SessionType": "Race"}]},
        # CarIdxPosition congelado da volta anterior: Lider=P1, Rival B=P2, Erick=P3
        "CarIdxPosition": [1, 3, 2],
        "CarIdxClassPosition": [1, 3, 2],
        # CarIdxF2Time congelado (mostrava Rival B ainda a frente de Erick)
        "CarIdxF2Time": [0.0, 4.5, 2.0],
        # Ao vivo no meio da volta 3: Erick ultrapassou Rival B!
        "CarIdxLap": [3, 3, 3],
        "CarIdxLapCompleted": [2, 2, 2],
        "CarIdxLapDistPct": [0.60, 0.55, 0.52],
        "CarIdxEstTime": [54.0, 49.5, 46.8],
        "CarIdxOnPitRoad": [False, False, False],
        "CarIdxTrackSurface": [3, 3, 3],
        "CarIdxSessionFlags": [0, 0, 0],
    }

    client = _make_client(payload)
    state = client.read_state()

    # Erick subiu para P2 em tempo real (sem esperar linha S/F!)
    assert state.player_position == 2
    assert [e.car_idx for e in state.standings] == [0, 1, 2]
    assert [e.position for e in state.standings] == [1, 2, 3]
    assert [e.class_position for e in state.standings] == [1, 2, 3]

    # pos_delta recalculado a partir da posicao inicial capturada (Erick comecou P3 -> +1; Rival B comecou P2 -> -1)
    assert state.standings[1].pos_delta == 1
    assert state.standings[2].pos_delta == -1

    # Rivais e gaps em tempo real via CarIdxEstTime (positivo = a frente, negativo = atras)
    assert state.rival_ahead is not None and state.rival_ahead.driver_name == "Lider"
    assert state.rival_ahead.gap_to_player_sec == pytest.approx(4.5, abs=0.05)
    assert state.rival_behind is not None and state.rival_behind.driver_name == "Rival B"
    assert state.rival_behind.gap_to_player_sec == pytest.approx(-2.7, abs=0.05)

    # Gap para lider e intervalo entre carros em tempo real
    assert state.standings[0].gap_to_leader_sec == pytest.approx(0.0, abs=0.01)
    assert state.standings[1].gap_to_leader_sec == pytest.approx(4.5, abs=0.05)
    assert state.standings[1].interval_sec == pytest.approx(4.5, abs=0.05)
    assert state.standings[2].gap_to_leader_sec == pytest.approx(7.2, abs=0.05)
    assert state.standings[2].interval_sec == pytest.approx(2.7, abs=0.05)

    # iRating delta coerente com P2 ao vivo (Erick 2200 > Rival B 2300 em P3)
    assert state.player_irating_delta is not None
    assert state.player_irating_delta == state.standings[1].irating_delta


def test_start_finish_wrap_and_one_tick_flicker_protection() -> None:
    # Lider ja cruzou S/F (volta 4, dist=0.02, est=1.8s), P2 logo atras (volta 3, dist=0.98, est=88.2s)
    prog_leader = compute_live_race_progress(lap=4, laps_completed=3, lap_dist_pct=0.02)
    prog_p2 = compute_live_race_progress(lap=3, laps_completed=2, lap_dist_pct=0.98)
    assert prog_leader is not None and prog_p2 is not None
    assert prog_leader > prog_p2

    gap = compute_live_gap_sec(
        prog_a=prog_leader,
        est_a=1.8,
        prog_b=prog_p2,
        est_b=88.2,
        est_lap_sec=90.0,
    )
    assert gap == pytest.approx(3.6, abs=0.05)

    # Glitch de 1 tick: laps_completed subiu para 3 antes de dist zerar (ainda em 0.99)
    prev = compute_live_race_progress(lap=3, laps_completed=2, lap_dist_pct=0.985)
    glitch = compute_live_race_progress(lap=4, laps_completed=3, lap_dist_pct=0.99, prev_progress=prev)
    assert prev is not None and glitch is not None
    assert glitch == pytest.approx(2.99, abs=0.001)
    assert glitch < prog_leader

    # Antes da linha S/F na largada (laps_completed=-1, lap=0)
    grid_p1 = compute_live_race_progress(lap=0, laps_completed=-1, lap_dist_pct=0.99)
    grid_p5 = compute_live_race_progress(lap=0, laps_completed=-1, lap_dist_pct=0.95)
    after_sf = compute_live_race_progress(lap=1, laps_completed=0, lap_dist_pct=0.02)
    assert grid_p1 is not None and grid_p5 is not None and after_sf is not None
    assert after_sf > grid_p1 > grid_p5


@pytest.mark.parametrize(
    ("session_type", "session_state"),
    [
        ("Practice", 4),
        ("Lone Qualify", 4),
        ("Race", 3),  # ParadeLaps
    ],
)
def test_non_racing_states_respect_official_car_idx_position(session_type: str, session_state: int) -> None:
    payload = {
        "SessionTick": 200,
        "SessionNum": 0,
        "SessionState": session_state,
        "IsOnTrack": True,
        "PlayerCarIdx": 1,
        "Lap": 2,
        "LapCompleted": 1,
        "LapDistPct": 0.90,
        "LapLastLapTime": 90.0,
        "DriverInfo": _base_driver_info(est_lap_sec=90.0),
        "WeekendInfo": {"TrackDisplayName": "Interlagos", "SubSessionID": 1, "Official": 1},
        "SessionInfo": {"Sessions": [{"SessionType": session_type}]},
        "CarIdxPosition": [1, 3, 2],
        "CarIdxClassPosition": [1, 3, 2],
        "CarIdxF2Time": [0.0, 5.0, 2.0],
        # Erick esta fisicamente mais a frente na pista, mas nao deve reordenar fora de Racing/Checkered
        "CarIdxLap": [2, 2, 2],
        "CarIdxLapCompleted": [1, 1, 1],
        "CarIdxLapDistPct": [0.20, 0.90, 0.50],
        "CarIdxEstTime": [18.0, 81.0, 45.0],
        "CarIdxOnPitRoad": [False, False, False],
        "CarIdxTrackSurface": [3, 3, 3],
        "CarIdxSessionFlags": [0, 0, 0],
    }

    state = _make_client(payload).read_state()
    assert state.player_position == 3
    assert [e.car_idx for e in state.standings] == [0, 2, 1]


def test_checkered_flag_locks_finished_car_at_official_position() -> None:
    payload = {
        "SessionTick": 300,
        "SessionNum": 0,
        "SessionState": 5,  # Checkered
        "IsOnTrack": True,
        "PlayerCarIdx": 1,
        "Lap": 10,
        "LapCompleted": 9,
        "LapDistPct": 0.95,
        "LapLastLapTime": 90.0,
        "DriverInfo": _base_driver_info(est_lap_sec=90.0),
        "WeekendInfo": {"TrackDisplayName": "Interlagos", "SubSessionID": 1, "Official": 1},
        "SessionInfo": {"Sessions": [{"SessionType": "Race"}]},
        # CarIdx 0 ja recebeu bandeirada (0x0001) e encostou nos boxes na volta 10; Erick ainda na 10
        "CarIdxPosition": [1, 2, 3],
        "CarIdxClassPosition": [1, 2, 3],
        "CarIdxF2Time": [0.0, 2.5, 6.0],
        "CarIdxLap": [10, 10, 10],
        "CarIdxLapCompleted": [10, 9, 9],
        "CarIdxLapDistPct": [0.05, 0.95, 0.80],
        "CarIdxEstTime": [4.5, 85.5, 72.0],
        "CarIdxOnPitRoad": [True, False, False],
        "CarIdxTrackSurface": [-1, 3, 3],
        "CarIdxSessionFlags": [0x0001, 0, 0],
    }

    state = _make_client(payload).read_state()
    assert [e.car_idx for e in state.standings] == [0, 1, 2]
    assert [e.position for e in state.standings] == [1, 2, 3]
    assert state.player_position == 2


def test_relative_uses_circular_est_time() -> None:
    # Em trecho lento (curva), dist_pct difere pouco mas CarIdxEstTime reflete o tempo real!
    payload = {
        "SessionTick": 400,
        "SessionNum": 0,
        "SessionState": 4,
        "IsOnTrack": True,
        "PlayerCarIdx": 1,
        "Lap": 2,
        "LapCompleted": 1,
        "LapDistPct": 0.99,
        "LapLastLapTime": 90.0,
        "DriverInfo": _base_driver_info(est_lap_sec=90.0),
        "WeekendInfo": {"TrackDisplayName": "Interlagos", "SubSessionID": 1, "Official": 1},
        "SessionInfo": {"Sessions": [{"SessionType": "Race"}]},
        "CarIdxPosition": [1, 2, 3],
        "CarIdxClassPosition": [1, 2, 3],
        "CarIdxF2Time": [0.0, 4.0, 9.0],
        "CarIdxLap": [3, 2, 2],
        "CarIdxLapCompleted": [2, 1, 1],
        "CarIdxLapDistPct": [0.02, 0.99, 0.95],
        # Por dist_pct daria +2.7s e -3.6s; por EstTime da +4.2s e -5.8s
        "CarIdxEstTime": [3.2, 89.0, 83.2],
        "CarIdxOnPitRoad": [False, False, False],
        "CarIdxTrackSurface": [3, 3, 3],
        "CarIdxSessionFlags": [0, 0, 0],
    }

    state = _make_client(payload).read_state()
    rel_by_idx = {r.car_idx: r.gap_to_player_sec for r in state.relative}
    assert rel_by_idx[1] == pytest.approx(0.0, abs=0.01)
    assert rel_by_idx[0] == pytest.approx(4.2, abs=0.05)
    assert rel_by_idx[2] == pytest.approx(-5.8, abs=0.05)
    assert [r.car_idx for r in state.relative] == [0, 1, 2]
