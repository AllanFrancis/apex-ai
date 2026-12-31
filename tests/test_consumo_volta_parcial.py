"""Que voltas entram na média de consumo e quantas voltas faltam para a bandeirada."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.telemetry.iracing_client import IRacingClient
from src.telemetry.lap_analyzer import LapCornerAnalyzer
from src.telemetry.session_store import SessionStore
from src.telemetry.state import (
    FuelState,
    IncidentState,
    PitState,
    RaceState,
    TimingState,
    TrackSurface,
    compute_fuel_strategy,
)

STEPS = 250
LITERS = 3.0


# --- Média ao vivo --------------------------------------------------------------------------------


def _tick(client: IRacingClient, lap: int, dist: float, **kw) -> None:
    client._update_lap_and_fuel_metrics(lap, 60.0 - LITERS * (lap + dist), None, False, False, lap_dist_pct=dist, **kw)


@pytest.mark.parametrize("start", [0.8, 0.3, 0.021, -1.0])
def test_volta_vista_do_meio_nao_vira_media(start: float) -> None:
    """telemetria/consumo-volta-valida"""
    client = IRacingClient()
    _tick(client, 4, start)
    _tick(client, 5, 0.001)
    assert client._compute_filtered_avg_fuel() is None and client._last_lap_fuel_used is None
    _tick(client, 6, 0.001)
    assert client._compute_filtered_avg_fuel() == pytest.approx(LITERS)


@pytest.mark.parametrize("start", [0.0, 0.02])
def test_volta_vista_desde_a_linha_vale(start: float) -> None:
    """telemetria/consumo-volta-valida"""
    client = IRacingClient()
    _tick(client, 4, start)
    _tick(client, 5, start)
    assert client._compute_filtered_avg_fuel() == pytest.approx(LITERS)


def test_contador_que_volta_no_meio_da_pista_descarta_o_pedaco() -> None:
    """telemetria/consumo-volta-valida"""
    client = IRacingClient()
    _tick(client, 9, 0.0)
    client._update_lap_and_fuel_metrics(1, 50.0, None, False, False, lap_dist_pct=0.7)
    client._update_lap_and_fuel_metrics(2, 49.2, None, False, False, lap_dist_pct=0.001)
    assert client._compute_filtered_avg_fuel() is None
    client._update_lap_and_fuel_metrics(3, 46.2, None, False, False, lap_dist_pct=0.001)
    assert client._compute_filtered_avg_fuel() == pytest.approx(3.0)


def test_pista_suja_no_primeiro_instante_continua_descartando() -> None:
    """telemetria/consumo-volta-valida"""
    client = IRacingClient()
    _tick(client, 4, 0.0, raw_flags=0x4000)
    _tick(client, 5, 0.0)
    assert client._compute_filtered_avg_fuel() is None


# --- Consumo salvo --------------------------------------------------------------------------------


@pytest.fixture
def analyzer(tmp_path: Path) -> LapCornerAnalyzer:
    store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    return LapCornerAnalyzer(output_dir=tmp_path / "sessions", session_store=store)


def _drive(an: LapCornerAnalyzer, lap: int, start: float = 0.0, end: float = 1.0, *, liters: float = LITERS, **kw) -> None:
    for i in range(int(start * STEPS), int(end * STEPS)):
        dist = i / STEPS
        an.record_frame(
            RaceState(
                connected=True,
                is_on_track=True,
                track_name="Pista",
                car_name="Carro",
                session_type="Race",
                speed_kph=150.0,
                fuel=FuelState(level_l=60.0 - LITERS * (lap - 1) - liters * dist),
                timing=TimingState(current_lap=lap, lap_dist_pct=dist, current_lap_time_sec=dist * 100.0),
                incidents=IncidentState(track_surface=TrackSurface.ON_TRACK),
                pit=PitState(),
                **kw,
            )
        )


def _fuel(an: LapCornerAnalyzer) -> list[float | None]:
    return [None if l.fuel_used_l is None else round(l.fuel_used_l) for l in an.laps]


@pytest.mark.parametrize(
    "slow", [{"active_flags": ["caution"]}, {"active_flags": ["caution_waving"]}, {"session_state": 2}, {"session_state": 3}]
)
def test_volta_lenta_por_regra_fica_no_relatorio_sem_consumo(analyzer, slow: dict) -> None:
    """telemetria/consumo-salvo-sem-caution"""
    _drive(analyzer, 1)
    _drive(analyzer, 2, end=0.5)
    _drive(analyzer, 2, start=0.5, end=0.6, **slow)
    _drive(analyzer, 2, start=0.6)
    _drive(analyzer, 3)
    _drive(analyzer, 4, end=0.1)
    assert [l.lap for l in analyzer.laps] == [1, 2, 3]
    assert _fuel(analyzer) == [3, None, 3]
    sessions = analyzer.store.load_profile("Carro", "Pista", "offline")["sessions"]
    assert sessions[-1]["avg_fuel_per_lap_l"] == pytest.approx(LITERS, abs=0.05)


@pytest.mark.parametrize("flag", ["yellow", "blue", "green"])
def test_outras_bandeiras_nao_tiram_o_consumo(analyzer, flag: str) -> None:
    """telemetria/consumo-salvo-sem-caution"""
    _drive(analyzer, 1, active_flags=[flag])
    _drive(analyzer, 2, end=0.1)
    assert _fuel(analyzer) == [3]


def test_gravacao_que_comeca_no_meio_nao_salva_consumo(analyzer) -> None:
    """telemetria/consumo-salvo-sem-caution"""
    _drive(analyzer, 1, start=0.05)
    _drive(analyzer, 2)
    _drive(analyzer, 3, end=0.1)
    assert _fuel(analyzer) == [None, 3]


def test_contador_que_volta_zera_a_marca_de_caution(analyzer) -> None:
    """telemetria/consumo-salvo-sem-caution"""
    _drive(analyzer, 5, end=0.5, active_flags=["caution"])
    _drive(analyzer, 1)
    _drive(analyzer, 2)
    _drive(analyzer, 3, end=0.1)
    # A volta 1 depois do reinicio e descartada como salto de posicao; a 2 vale
    assert _fuel(analyzer)[-1] == 3


@pytest.mark.parametrize(("flags", "liters"), [([], 3), (["caution"], None)])
def test_ultima_volta_com_bandeirada_conta_se_nao_teve_caution(analyzer, flags: list, liters: int | None) -> None:
    """telemetria/consumo-salvo-sem-caution"""
    _drive(analyzer, 1)
    _drive(analyzer, 2, end=0.4)
    _drive(analyzer, 2, start=0.4, active_flags=["checkered", *flags], race_finished=True, session_state=5)
    _drive(analyzer, 3, end=0.02, active_flags=["checkered"], race_finished=True, session_state=5)
    assert _fuel(analyzer) == [3, liters]


# --- Voltas até o fim -----------------------------------------------------------------------------


def _race(laps: int | None, time_left: float | None, **kw) -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_laps_remain=laps,
        session_time_remain_sec=time_left,
        leader_est_lap_time_sec=kw.pop("ref", 90.0),
        leader_lap_dist_pct=0.0,
        timing=TimingState(current_lap=2, lap_dist_pct=0.0),
        fuel=FuelState(level_l=10.0, avg_per_lap_l=2.0, max_capacity_l=100.0),
        **kw,
    )


@pytest.mark.parametrize(
    ("laps", "time_left", "expected"),
    [
        (30, 901.0, 11.0),  # o tempo acaba antes
        (8, 901.0, 8.0),  # as voltas acabam antes
        (30, None, 30.0),
        (30, 0.0, 30.0),
        (30, 604790.0, 30.0),  # tempo "ilimitado" da SDK ja contando
        (None, 901.0, 11.0),
        (0, 901.0, 0.0),
    ],
)
def test_com_os_dois_limites_vale_o_que_acabar_primeiro(laps, time_left, expected: float) -> None:
    """telemetria/combustivel-ate-o-fim"""
    plan = compute_fuel_strategy(_race(laps, time_left))
    assert plan["race_laps_remaining_est"] == pytest.approx(expected)
    if expected:
        assert plan["fuel_to_add_l"] == pytest.approx((expected + 0.8) * 2.0 - 10.0)


def test_antes_da_largada_o_relogio_nao_encurta_a_corrida() -> None:
    """telemetria/combustivel-ate-o-fim"""
    for waiting in (1, 2, 3):
        assert compute_fuel_strategy(_race(30, 60.0, session_state=waiting))["race_laps_remaining_est"] == 30.0


def test_sem_tempo_de_volta_vale_o_limite_de_voltas() -> None:
    """telemetria/combustivel-ate-o-fim"""
    assert compute_fuel_strategy(_race(30, 901.0, ref=None))["race_laps_remaining_est"] == 30.0
