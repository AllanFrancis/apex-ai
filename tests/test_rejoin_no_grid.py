"""Rejoin calado no grid: parado no tracado com outro carro logo atras so e perigo depois da largada."""

from __future__ import annotations

import pytest

from src.rules.engine import RulesConfig, RulesEngine
from src.telemetry.iracing_client import IRacingClient
from src.telemetry.irating_calc import compute_rejoin_status
from src.telemetry.state import RaceState
from tests.test_grid_antes_da_largada import _payload
from tests.test_live_positions_and_gaps import _make_client

ON_TRACK, OFF_TRACK = 3, 0


class _Race:
    """Le o cliente tick a tick e passa cada leitura pelas regras de voz."""

    def __init__(self, session_type: str = "Race", session_state: int = 1) -> None:
        self.client: IRacingClient = _make_client(
            _payload(
                IsOnTrack=True,
                SessionState=session_state,
                SessionInfo={"Sessions": [{"SessionType": session_type, "ResultsPositions": None}]},
            )
        )
        self.rules = RulesEngine(config=RulesConfig(enabled_rules={"rejoin_voice": True}))
        self.tick = 10
        self.rules.evaluate(self.client.read_state())  # a primeira avaliacao so guarda a situacao

    def read(self, kph: float, state: int, surface: int = ON_TRACK, **extra) -> tuple[RaceState, list[str]]:
        self.tick += 1
        self.client._ir._data.update(
            SessionTick=self.tick, Speed=kph / 3.6, SessionState=state, PlayerTrackSurface=surface, **extra
        )
        race_state = self.client.read_state()
        return race_state, [e.alert_id for e in self.rules.evaluate(race_state) if e.alert_id.startswith("rejoin")]


# alertas/rejoin-quando-fala: do grid a arrancada, sem um aviso sequer
def test_largada_parada_nao_avisa() -> None:
    race = _Race()
    for kph, state in ((0, 1), (0, 2), (0, 3), (0, 4), (0, 4), (12, 4), (21.9, 4), (22, 4), (90, 4)):
        race_state, said = race.read(kph, state)
        assert (race_state.rejoin_active, race_state.rejoin_status) == (False, "inactive"), (kph, state)
        assert said == []


# alertas/rejoin-quando-fala: quem parou no tracado depois de largar continua avisado
def test_parar_na_pista_depois_da_largada_avisa() -> None:
    race = _Race()
    race.read(0, 4)
    race.read(22, 4)
    race_state, said = race.read(21.9, 4)
    assert race_state.rejoin_status == "hold"
    assert said == ["rejoin_hold"]


# alertas/rejoin-quando-fala: andar na apresentacao nao vale como largada
def test_volta_de_apresentacao_e_grid_depois_dela() -> None:
    race = _Race()
    for kph, state in ((80, 3), (15, 3), (0, 3), (0, 4)):
        race_state, said = race.read(kph, state)
        assert not race_state.rejoin_active, (kph, state)
        assert said == []


# alertas/rejoin-quando-fala: sair da pista avisa mesmo antes de o carro ter andado em verde
@pytest.mark.parametrize(("state", "active"), [(1, False), (2, False), (3, True), (4, True), (5, True)])
def test_fora_da_pista(state: int, active: bool) -> None:
    race_state, said = _Race().read(10, state, OFF_TRACK)
    assert race_state.rejoin_active is active
    assert said == (["rejoin_hold"] if active else [])


# alertas/rejoin-quando-fala: a corrida seguinte recomeca do grid, na mesma conexao ou em outra
def test_nova_corrida_volta_a_calar_no_grid() -> None:
    race = _Race()
    race.read(100, 4)
    race.read(0, 1)
    assert not race.read(0, 4)[0].rejoin_active

    race = _Race()
    race.read(100, 4)
    race.client._reset_session_tracking()
    assert not race.read(0, 4)[0].rejoin_active


# alertas/rejoin-quando-fala: fora de corrida nao ha grid
@pytest.mark.parametrize("session_type", ["Practice", "Open Qualify"])
@pytest.mark.parametrize("state", [1, 4])
def test_treino_e_classificacao_avisam_parado(session_type: str, state: int) -> None:
    race_state, said = _Race(session_type).read(0, state)
    assert race_state.rejoin_status == "hold"
    assert said == ["rejoin_hold"]


# alertas/rejoin-quando-fala: no box nunca
def test_no_box_nunca() -> None:
    race = _Race()
    race.read(100, 4)
    assert not race.read(0, 4, OnPitRoad=True)[0].rejoin_active


# alertas/rejoin-quando-fala: app aberto com a corrida em verde e o carro ainda parado no grid
def test_conectar_com_o_carro_parado_em_verde_nao_avisa() -> None:
    assert not _Race(session_state=4).read(0, 4)[0].rejoin_active


# alertas/rejoin-quando-fala: sem trava de grid, o limite de lentidao e 22 km/h
@pytest.mark.parametrize(("kph", "active"), [(21.9, True), (22.0, False)])
def test_limite_de_lentidao_no_tracado(kph: float, active: bool) -> None:
    assert compute_rejoin_status(0.50, kph, False, False, True, [(0.49, False, 1.0)], 90.0)[0] is active
