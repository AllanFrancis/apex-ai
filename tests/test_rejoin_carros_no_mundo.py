"""telemetria/rejoin-so-carro-no-mundo: o Rejoin so conta como trafego o carro que esta no mundo do piloto."""

from __future__ import annotations

import pytest

from src.telemetry.irating_calc import compute_rejoin_status, rejoin_traffic
from tests.test_rejoin_no_grid import OFF_TRACK, _Race

NOT_IN_WORLD, ON_TRACK = -1, 3


# telemetria/rejoin-so-carro-no-mundo: na qualificacao solo nenhum carro conta, esteja onde estiver
@pytest.mark.parametrize("session_type", ["Lone Qualify", "lone qualify", "LONE QUALIFY"])
def test_qualificacao_solo_nao_conta_ninguem(session_type: str) -> None:
    cars = [(1, 0.49, False), (2, 0.40, False)]
    assert rejoin_traffic(cars, [ON_TRACK, ON_TRACK, ON_TRACK], session_type) == []


# telemetria/rejoin-so-carro-no-mundo: fora da qualificacao solo, so sai quem esta fora do mundo
@pytest.mark.parametrize("session_type", ["Race", "Practice", "Open Qualify", ""])
def test_carro_fora_do_mundo_nao_conta(session_type: str) -> None:
    cars = [(1, 0.49, False), (2, 0.40, True), (3, 0.30, False)]
    surfaces = [ON_TRACK, ON_TRACK, NOT_IN_WORLD, 0]
    assert rejoin_traffic(cars, surfaces, session_type) == [(0.49, False, 1.0), (0.30, False, 1.0)]


# telemetria/rejoin-so-carro-no-mundo: carro sem leitura de superficie nao e trafego
def test_carro_sem_superficie_nao_conta() -> None:
    assert rejoin_traffic([(5, 0.49, False), (1, 0.48, False)], [ON_TRACK, None], "Race") == []
    assert rejoin_traffic([(1, 0.49, False)], [], "Race") == []
    # indice igual ao tamanho da lista: um a mais que o ultimo lido
    assert rejoin_traffic([(2, 0.49, False), (1, 0.48, False)], [ON_TRACK, ON_TRACK], "Race") == [(0.48, False, 1.0)]


# telemetria/rejoin-so-carro-no-mundo: sem carro contado o Rejoin fica em "clear", sem distancia
def test_sem_trafego_fica_livre() -> None:
    traffic = rejoin_traffic([(1, 0.49, False)], [ON_TRACK, ON_TRACK], "Lone Qualify")
    assert compute_rejoin_status(0.50, 5.0, True, False, True, traffic, 90.0) == (True, None, 0, "clear")


# telemetria/rejoin-so-carro-no-mundo: de ponta a ponta, parado ou fora da pista na qualificacao solo nao ha aviso
@pytest.mark.parametrize(("kph", "surface"), [(0, ON_TRACK), (10, OFF_TRACK)])
def test_qualificacao_solo_nao_avisa(kph: float, surface: int) -> None:
    race = _Race("Lone Qualify")
    for _ in range(3):
        race_state, said = race.read(kph, 4, surface)
        assert (race_state.rejoin_status, race_state.rejoin_gap_sec) == ("clear", None)
        assert said == []


# telemetria/rejoin-so-carro-no-mundo: o mesmo carro, na classificacao aberta, continua avisado
def test_classificacao_aberta_continua_avisando() -> None:
    race_state, said = _Race("Open Qualify").read(0, 4)
    assert race_state.rejoin_status == "hold"
    assert said == ["rejoin_hold"]


# telemetria/rejoin-so-carro-no-mundo: carro que saiu do mundo (guincho, desconexao) deixa de ser trafego
def test_carro_que_sai_do_mundo_deixa_de_contar() -> None:
    race = _Race("Practice")
    assert race.read(0, 4)[0].rejoin_status == "hold"
    surfaces = list(race.client._ir._data["CarIdxTrackSurface"])
    player = int(race.client._ir._data["PlayerCarIdx"])
    race.client._ir._data["CarIdxTrackSurface"] = [s if i == player else NOT_IN_WORLD for i, s in enumerate(surfaces)]
    race_state, _ = race.read(0, 4)
    assert (race_state.rejoin_status, race_state.rejoin_gap_sec) == ("clear", None)
