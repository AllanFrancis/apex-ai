from __future__ import annotations

import pytest

from src.telemetry.iracing_client import parse_starting_grid
from tests.test_live_positions_and_gaps import _base_driver_info, _make_client

# Ordem do grid (CarIdx): Rival B (#7), Erick (#44, piloto), Lider (#1). Por numero do carro seria 0, 2, 1.
GRID = {"Results": [{"Position": i, "ClassPosition": i, "CarIdx": c} for i, c in enumerate((2, 1, 0))]}


def _payload(**extra) -> dict:
    return {
        "SessionTick": 10,
        "SessionNum": 0,
        "SessionState": 1,  # GetInCar
        "PlayerCarIdx": 1,
        "Lap": 0,
        "LapCompleted": -1,
        "LapDistPct": 0.97,
        "DriverInfo": _base_driver_info(),
        "WeekendInfo": {"TrackDisplayName": "VIR", "SubSessionID": 1, "Official": 1},
        "SessionInfo": {"Sessions": [{"SessionType": "Race", "ResultsPositions": None}]},
        "QualifyResultsInfo": GRID,
        "CarIdxPosition": [0, 0, 0],
        "CarIdxClassPosition": [0, 0, 0],
        "CarIdxF2Time": [0.0, 0.0, 0.0],
        "CarIdxLap": [0, 0, 0],
        "CarIdxLapCompleted": [-1, -1, -1],
        "CarIdxLapDistPct": [0.96, 0.97, 0.98],
        "CarIdxEstTime": [86.4, 87.3, 88.2],
        "CarIdxOnPitRoad": [False, False, False],
        "CarIdxTrackSurface": [3, 3, 3],
        "CarIdxSessionFlags": [0, 0, 0],
        **extra,
    }


@pytest.mark.parametrize("session_state", [1, 2, 3])
def test_before_the_start_shows_the_real_grid(session_state: int) -> None:
    state = _make_client(_payload(SessionState=session_state)).read_state()
    assert [(e.car_idx, e.position, e.class_position) for e in state.standings] == [(2, 1, 1), (1, 2, 2), (0, 3, 3)]
    assert state.player_position == 2
    assert state.rival_ahead is not None and state.rival_ahead.car_idx == 2
    assert state.rival_behind is not None and state.rival_behind.car_idx == 0
    snapshot = state.to_ai_snapshot()
    assert snapshot["session"]["class_position"] == 2


def test_grid_wins_over_stale_best_laps() -> None:
    state = _make_client(_payload(CarIdxBestLapTime=[90.0, 95.0, 99.0])).read_state()
    assert [e.car_idx for e in state.standings] == [2, 1, 0]


def test_positions_gained_count_from_the_grid() -> None:
    client = _make_client(_payload())
    client.read_state()
    # Largou: o Lider (#1), ultimo no grid, passou todos antes de a SDK publicar a posicao oficial
    client._ir._data.update(
        SessionTick=20, SessionState=4, CarIdxLap=[1, 1, 1], CarIdxLapCompleted=[0, 0, 0],
        CarIdxLapDistPct=[0.30, 0.20, 0.10], CarIdxEstTime=[27.0, 18.0, 9.0], Lap=1, LapCompleted=0, LapDistPct=0.2,
    )
    state = client.read_state()
    assert [(e.car_idx, e.start_position, e.pos_delta) for e in state.standings] == [(0, 3, 2), (1, 2, 0), (2, 1, -2)]


def test_official_position_still_wins_and_practice_ignores_the_grid() -> None:
    official = _make_client(_payload(CarIdxPosition=[1, 3, 2], CarIdxClassPosition=[1, 3, 2])).read_state()
    assert [e.car_idx for e in official.standings] == [0, 2, 1]
    practice = _make_client(
        _payload(SessionState=4, SessionInfo={"Sessions": [{"SessionType": "Practice"}]})
    ).read_state()
    assert [e.car_idx for e in practice.standings] == [0, 2, 1]  # sem tempos: numero do carro
    assert practice.player_position == 0


def test_grid_parser_accepts_missing_data() -> None:
    assert parse_starting_grid(None) == {}
    assert parse_starting_grid({"Results": None}) == {}
    assert parse_starting_grid({"Results": [{"Position": 0, "CarIdx": 5}, {"Position": 1}]}) == {5: 1}


class _LazyIR:
    """Imita o pyirsdk: a versao de uma secao so avanca quando a secao e pedida de novo."""

    is_initialized = True
    is_connected = True

    def __init__(self, data: dict) -> None:
        self._data = data
        self._seen: dict[str, int] = {}
        self.session_info_update = 1

    def freeze_var_buffer_latest(self) -> None:
        pass

    def get_session_info_update_by_key(self, key: str) -> int | None:
        return self._seen.get(key)

    def __getitem__(self, key: str):
        self._seen[key] = self.session_info_update
        return self._data.get(key)


def test_grid_and_drivers_that_arrive_later_are_picked_up() -> None:
    data = _payload(QualifyResultsInfo=None)
    everyone = data["DriverInfo"]
    data["DriverInfo"] = {**everyone, "Drivers": everyone["Drivers"][:2]}
    client = _make_client(data)
    client._ir = _LazyIR(data)
    assert [e.car_idx for e in client.read_state().standings] == [0, 1]

    data.update(SessionTick=20, DriverInfo=everyone, QualifyResultsInfo=GRID)
    client._ir.session_info_update = 2
    assert [e.car_idx for e in client.read_state().standings] == [2, 1, 0]
