"""Correcoes do code review na telemetria (SPEC-20261231-1514)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from src.telemetry.lap_analyzer import LapCornerAnalyzer, LapRecord
from src.telemetry.session_store import SessionStore
from src.telemetry.state import (
    FuelState,
    IncidentState,
    RaceState,
    TimingState,
    TrackSurface,
    compute_fuel_strategy,
)
from tests.test_live_positions_and_gaps import _base_driver_info, _make_client


def _timed_race(player: float, leader: float) -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_state=4,
        session_time_remain_sec=200.0,
        leader_est_lap_time_sec=90.0,
        leader_lap_dist_pct=leader,
        timing=TimingState(current_lap=10, lap_dist_pct=player),
        fuel=FuelState(level_l=5.0, avg_per_lap_l=2.0, max_capacity_l=60.0),
    )


@pytest.mark.parametrize(
    ("player", "leader", "expected_laps"),
    [
        (0.94, 0.95, 3.06),  # piloto atras do lider na volta: cruza depois dele
        (0.06, 0.17, 2.94),
        (0.95, 0.06, 3.05),  # lider ja cruzou, piloto ainda nao: uma volta a mais
        (0.50, 0.20, 3.50),
        (0.505, 0.50, 2.495),  # dentro da folga de 1%: e o proprio lider, sem volta a mais
        (0.52, 0.50, 3.48),  # fora da folga
    ],
)
def test_corrida_por_tempo_conta_a_volta_de_quem_esta_a_frente_do_lider(
    player: float, leader: float, expected_laps: float
) -> None:
    # telemetria/combustivel-ate-o-fim
    result = compute_fuel_strategy(_timed_race(player, leader))
    assert result["race_laps_remaining_est"] == pytest.approx(expected_laps, abs=0.011)


def test_volta_a_mais_tira_o_chega_ao_fim_e_pede_mais_combustivel() -> None:
    # telemetria/combustivel-ate-o-fim: 5 L a 2 L/volta nao cobrem 3,05 voltas
    result = compute_fuel_strategy(_timed_race(0.95, 0.06))
    assert result["can_finish_without_pit"] is False
    assert result["fuel_to_add_l"] > 2.0


def _finish_payload() -> dict:
    drivers = _base_driver_info(90.0)
    drivers["Drivers"].append({**drivers["Drivers"][2], "CarIdx": 3, "UserName": "Abandonou", "CarNumber": "9"})
    return {
        "SessionTick": 300,
        "SessionNum": 0,
        "SessionState": 4,
        "IsOnTrack": True,
        "PlayerCarIdx": 1,
        "Lap": 10,
        "LapCompleted": 9,
        "LapDistPct": 0.50,
        "LapLastLapTime": 90.0,
        "DriverInfo": drivers,
        "WeekendInfo": {"TrackDisplayName": "Interlagos", "SubSessionID": 1, "Official": 1},
        "SessionInfo": {"Sessions": [{"SessionType": "Race"}]},
        "CarIdxPosition": [1, 2, 3, 4],
        "CarIdxClassPosition": [1, 2, 3, 4],
        "CarIdxF2Time": [0.0, 40, 50, 0],
        "CarIdxLap": [11, 10, 10, 3],
        "CarIdxLapCompleted": [10, 9, 9, 2],
        "CarIdxLapDistPct": [0.02, 0.50, 0.40, -1.0],
        "CarIdxEstTime": [2, 45, 36, 0],
        "CarIdxOnPitRoad": [False] * 4,
        "CarIdxTrackSurface": [3, 3, 3, -1],
        "CarIdxSessionFlags": [0, 0, 0, 0],
    }


def test_abandonado_nao_passa_a_frente_de_quem_ainda_corre_apos_a_bandeirada() -> None:
    # telemetria/posicao-ao-vivo
    payload = _finish_payload()
    client = _make_client(payload)
    before = client.read_state()
    payload.update({"SessionTick": 301, "SessionState": 5, "CarIdxSessionFlags": [0x0001, 0, 0, 0]})
    after = client.read_state()

    assert [e.car_idx for e in before.standings] == [0, 1, 2, 3]
    assert [e.car_idx for e in after.standings] == [0, 1, 2, 3]
    assert after.player_position == 2
    assert after.rival_ahead is not None and after.rival_ahead.car_idx == 0


def test_quem_corria_na_bandeirada_e_saiu_do_mundo_fica_na_posicao_oficial() -> None:
    # telemetria/posicao-ao-vivo: terminou a corrida e saiu do carro, sem a marca da bandeirada na leitura
    payload = _finish_payload()
    payload.update({"SessionState": 5, "CarIdxSessionFlags": [0x0001, 0, 0, 0]})
    client = _make_client(payload)
    client.read_state()
    payload.update(
        {
            "SessionTick": 302,
            "CarIdxTrackSurface": [-1, 3, 3, -1],
            "CarIdxLapDistPct": [-1.0, 0.60, 0.50, -1.0],
            "CarIdxSessionFlags": [0, 0, 0, 0],
        }
    )
    state = client.read_state()
    assert [e.car_idx for e in state.standings][:3] == [0, 1, 2]
    assert state.player_position == 2


def _analyzer(tmp_path: Path) -> LapCornerAnalyzer:
    store = SessionStore(base_dir=tmp_path / "s", mock_dir=tmp_path / "m")
    return LapCornerAnalyzer(output_dir=tmp_path / "s", session_store=store)


def _frame(session: str, lap: int = 3, dist: float = 0.5, car: str = "Carro") -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        session_type=session,
        track_name="Pista",
        car_name=car,
        timing=TimingState(current_lap=lap, lap_dist_pct=dist, current_lap_time_sec=40.0),
        speed_kph=150,
        incidents=IncidentState(track_surface=TrackSurface.ON_TRACK),
    )


def _lap() -> LapRecord:
    return LapRecord(lap=2, lap_time_sec=90.0, clean=True, in_pit=False, max_speed_kph=200, abs_ratio=0, fuel_used_l=2.0)


def test_pedir_o_log_do_radio_antes_da_leitura_nao_esconde_a_troca_de_sessao(tmp_path: Path) -> None:
    # telemetria/sessao-nova
    analyzer = _analyzer(tmp_path)
    analyzer.record_frame(_frame("Practice"))
    analyzer._laps.append(_lap())
    practice_file = analyzer.session_file
    race = _frame("Race", lap=0, dist=0.97)

    analyzer.ensure_session_files(race)
    assert analyzer._laps == []
    analyzer.record_frame(race)

    assert analyzer._laps == []
    assert analyzer.session_file != practice_file
    assert "race" in analyzer.session_file.name.lower()


def test_pedir_os_arquivos_na_mesma_sessao_nao_apaga_as_voltas(tmp_path: Path) -> None:
    # telemetria/sessao-nova: so a troca zera
    analyzer = _analyzer(tmp_path)
    analyzer.record_frame(_frame("Practice"))
    analyzer._laps.append(_lap())
    first = analyzer.ensure_session_files(_frame("Practice", lap=4))
    assert len(analyzer._laps) == 1
    assert analyzer.ensure_session_files(_frame("Practice", lap=5)) == first


def _session_payload() -> dict:
    return {
        "SessionTick": 1,
        "SessionNum": 0,
        "SessionState": 4,
        "IsOnTrack": True,
        "PlayerCarIdx": 1,
        "Lap": 5,
        "LapCompleted": 4,
        "LapDistPct": 0.5,
        "LapLastLapTime": 95.0,
        "FuelLevel": 30.0,
        "DriverInfo": _base_driver_info(),
        "WeekendInfo": {"TrackDisplayName": "Interlagos"},
        "SessionInfo": {"Sessions": [{"SessionType": "Practice"}, {"SessionType": "Race"}]},
        "CarIdxPosition": [1, 2, 3],
        "CarIdxLap": [5, 5, 5],
        "CarIdxLapCompleted": [4, 4, 4],
        "CarIdxLapDistPct": [0.6, 0.5, 0.4],
        "CarIdxTrackSurface": [3, 3, 3],
    }


def test_troca_de_session_num_zera_voltas_recentes_consumo_e_stint_dos_rivais() -> None:
    # telemetria/sessao-nova
    payload = _session_payload()
    client = _make_client(payload)
    practice = client.read_state()
    client._last_lap_fuel_used = 2.7
    assert practice.timing.recent_lap_times_sec == [95.0]
    assert max(r.stint_laps for r in practice.standings) >= 5

    payload.update(
        {
            "SessionNum": 1,
            "SessionTick": 2,
            "SessionState": 1,
            "Lap": 0,
            "LapCompleted": -1,
            "LapLastLapTime": -1.0,
            "CarIdxLap": [0, 0, 0],
            "CarIdxLapCompleted": [-1, -1, -1],
        }
    )
    race = client.read_state()

    assert race.session_type == "Race"
    assert race.timing.recent_lap_times_sec == []
    assert race.fuel.last_lap_used_l is None
    assert [r.stint_laps for r in race.standings] == [1, 1, 1]


def _pit_payload() -> dict:
    payload = _session_payload()
    payload.update(
        {
            "Lap": 0,
            "LapCompleted": 0,
            "LapDistPct": 0.03,
            "LapLastLapTime": -1.0,
            "OnPitRoad": True,
            "PlayerCarInPitStall": True,
            "CarIdxTrackSurface": [3, 1, 3],
        }
    )
    return payload


def test_entrar_no_carro_na_vaga_nao_conta_como_parada() -> None:
    # telemetria/parada-so-depois-da-pista
    state = _make_client(_pit_payload()).read_state()
    assert state.pit.pit_stops_count == 0


def test_parada_conta_depois_de_o_carro_ter_ido_a_pista_e_zera_na_sessao_nova() -> None:
    # telemetria/parada-so-depois-da-pista
    payload = _pit_payload()
    client = _make_client(payload)
    client.read_state()

    payload.update({"SessionTick": 2, "PlayerCarInPitStall": False})  # saiu da vaga, ainda no pit road
    assert client.read_state().pit.pit_stops_count == 0
    payload.update({"SessionTick": 3, "PlayerCarInPitStall": True})  # voltou sem ir a pista
    assert client.read_state().pit.pit_stops_count == 0

    payload.update({"SessionTick": 4, "OnPitRoad": False, "PlayerCarInPitStall": False, "LapDistPct": 0.4})
    client.read_state()
    payload.update({"SessionTick": 5, "OnPitRoad": True, "PlayerCarInPitStall": True, "LapDistPct": 0.03})
    assert client.read_state().pit.pit_stops_count == 1

    payload.update({"SessionTick": 6, "SessionNum": 1})  # sessao nova, ainda na vaga
    assert client.read_state().pit.pit_stops_count == 0
    payload.update({"SessionTick": 7, "PlayerCarInPitStall": False})
    client.read_state()
    payload.update({"SessionTick": 8, "PlayerCarInPitStall": True})
    assert client.read_state().pit.pit_stops_count == 0


def test_relatorio_da_sessao_e_trocado_de_uma_vez(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # telemetria/relatorio-gravado-inteiro
    analyzer = _analyzer(tmp_path)
    analyzer.record_frame(_frame("Practice"))
    analyzer._laps.append(_lap())
    session_file, _radio = analyzer.ensure_session_files(_frame("Practice"))
    analyzer._save_session_report_unlocked()
    good = json.loads(session_file.read_text(encoding="utf-8"))
    assert len(good["laps"]) == 1

    # a queda no meio da gravacao atinge so o temporario
    original = Path.write_text

    def _cut(self: Path, data: str, *args, **kwargs):
        if self.name.endswith(".tmp"):
            original(self, data[: len(data) // 2], *args, **kwargs)
            raise OSError("queda no meio da gravacao")
        return original(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", _cut)
    analyzer._laps.append(copy.copy(analyzer._laps[0]))
    analyzer._save_session_report_unlocked()
    monkeypatch.undo()

    assert json.loads(session_file.read_text(encoding="utf-8")) == good
