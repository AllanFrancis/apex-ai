"""O leitor do Le Mans Ultimate diante de fotografias montadas: conexao, conversoes, calculos e dados proprios."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
import mmap
import os
import socket
from types import SimpleNamespace
from typing import Any

import pytest

from src.telemetry import game as game_mod
from src.telemetry import lmu_client, lmu_recorder
from src.telemetry import lmu_convert as conv
from src.telemetry.lmu_client import LMUMemory, PLUGINS_OFF_NOTICE, UNKNOWN_LAYOUT_NOTICE, UnknownLayout
from src.telemetry.lmu_shared_memory import LMUObjectOut
from src.telemetry.named_mapping import NamedMapping, page_rounded
from src.telemetry.state import RaceState, TrackSurface, TrackWetness, display_tire_wear
from tests.lmu_frames import LAP_M, PLAYER, FakeGame, frame, move, player, turn


def _read(change: Callable[[LMUObjectOut], None] | None = None, **kw: Any) -> RaceState:
    """Uma leitura da fotografia padrao, com uma mudanca."""
    data = frame(**kw)
    if change is not None:
        change(data)
    return FakeGame(data).client().read_state()


# --- telemetria/leitor-lmu


def _publish(monkeypatch: pytest.MonkeyPatch, size: int) -> mmap.mmap:
    """Um mapeamento de verdade, com nome so deste teste: o do jogo fica fora do alcance da suite."""
    name = f"Local\\ApexTesteLMU{os.getpid()}_{size}"
    monkeypatch.setattr(lmu_client, "MAPPING_NAME", name)
    return mmap.mmap(-1, size, tagname=name)


def test_memoria_do_jogo_e_lida_pelo_mapeamento_nativo(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/leitor-lmu: abre o que o jogo publicou, copia tudo e nunca cria o mapeamento."""
    assert lmu_client.MAPPING_NAME == "LMU_Data"
    monkeypatch.setattr(lmu_client, "MAPPING_NAME", f"Local\\ApexTesteAusente{os.getpid()}")
    assert LMUMemory.open() is None
    assert LMUMemory.open() is None, "a primeira tentativa criou o mapeamento"
    published = _publish(monkeypatch, ctypes.sizeof(LMUObjectOut))
    try:
        published.write(bytes(frame()))
        memory = LMUMemory.open()
        assert memory is not None
        assert conv.text(memory.read().scoring.scoringInfo.mTrackName) == "Autódromo de Teste"
        memory.close()
    finally:
        published.close()


@pytest.mark.parametrize("extra", [-4096, 4096])
def test_memoria_de_outro_tamanho_e_de_outra_versao(monkeypatch: pytest.MonkeyPatch, extra: int) -> None:
    """telemetria/leitor-lmu: uma pagina a mais ou a menos ja nao e o layout conhecido."""
    published = _publish(monkeypatch, page_rounded(ctypes.sizeof(LMUObjectOut)) + extra)
    try:
        with pytest.raises(UnknownLayout):
            LMUMemory.open()
    finally:
        published.close()


def test_copia_e_refeita_quando_o_jogo_escreve_no_meio() -> None:
    """telemetria/leitor-lmu: os relogios andaram durante a copia, entao ela e feita de novo."""
    old, new = frame(et=10.0), frame(et=10.2)

    class Mapping:
        size = ctypes.sizeof(LMUObjectOut)
        raw = bytes(old)
        copies = 0

        def read(self, offset: int = 0, size: int | None = None) -> bytes:
            out = self.raw[offset : offset + (size or self.size)]
            if size == self.size:
                self.copies += 1
                self.raw = bytes(new)
            return out

    mapping = Mapping()
    data = LMUMemory(mapping).read()
    assert (mapping.copies, data.scoring.scoringInfo.mCurrentET) == (2, 10.2)


@pytest.mark.parametrize(
    ("change", "connected", "notice"),
    [
        (lambda d: None, True, ""),
        (lambda d: setattr(d.generic, "gameVersion", 0), False, ""),
        (lambda d: setattr(d.scoring.scoringInfo, "mTrackName", b""), False, ""),
        (lambda d: setattr(d.scoring.scoringInfo, "mNumVehicles", 0), False, ""),
        (lambda d: setattr(d.scoring.scoringInfo, "mNumVehicles", 104), True, ""),
        (lambda d: setattr(d.scoring.scoringInfo, "mNumVehicles", 105), False, UNKNOWN_LAYOUT_NOTICE),
        (lambda d: setattr(d.scoring.scoringInfo, "mTrackName", b"\x01\x02\x03"), False, UNKNOWN_LAYOUT_NOTICE),
        (lambda d: setattr(d.scoring.scoringInfo, "mCurrentET", float("nan")), False, UNKNOWN_LAYOUT_NOTICE),
    ],
    ids=["sessao", "versao-zero", "sem-pista", "sem-carros", "104-carros", "105-carros", "pista-ilegivel", "relogio-nan"],
)
def test_quando_conta_como_conectado(change: Any, connected: bool, notice: str) -> None:
    """telemetria/leitor-lmu"""
    state = _read(change)
    assert (state.connected, state.notice, state.game) == (connected, notice, "lmu")


def test_tamanho_desconhecido_avisa_que_o_apex_precisa_atualizar() -> None:
    """telemetria/leitor-lmu"""
    game = FakeGame(frame())
    game.error = UnknownLayout("tamanho")
    state = game.client().read_state()
    assert not state.connected and "Atualize o Apex" in state.notice


# --- telemetria/lmu-parado


def test_relogio_parado_por_dois_segundos_encerra_e_so_volta_andando() -> None:
    """telemetria/lmu-parado"""
    game = FakeGame(frame())
    client = game.client()
    assert client.read_state().connected
    game.now += 1.9
    assert client.read_state().connected
    game.now += 0.1
    assert not client.read_state().connected
    for _ in range(3):
        game.now += 5.0
        assert not client.read_state().connected, "reconectou com a mesma fotografia parada"
    move(game.data, 0.1)
    game.now += 5.0
    assert client.read_state().connected


def test_pausa_continua_conectada_enquanto_o_jogo_existir() -> None:
    """telemetria/lmu-parado"""
    game = FakeGame(frame(phase=9))
    client = game.client()
    assert client.read_state().connected
    for _ in range(5):
        game.now += 10.0
        assert client.read_state().connected
    game.running = False
    game.now += 2.0
    assert not client.read_state().connected


def test_memoria_solta_ao_desconectar() -> None:
    """telemetria/lmu-parado: seguro aberto, o mapeamento sobreviveria ao jogo."""
    game = FakeGame(frame())
    client = game.client()
    client.read_state()
    client.disconnect()
    assert (game.opened, game.closed) == (1, 1)


# --- telemetria/lmu-plugins-desligados


def test_aviso_de_plugins_so_depois_de_quinze_segundos_com_o_jogo_aberto() -> None:
    """telemetria/lmu-plugins-desligados"""
    game = FakeGame(None)
    client = game.client()
    assert client.read_state().notice == ""
    game.now += 14.9
    assert client.read_state().notice == ""
    game.now += 2.0
    notice = client.read_state().notice
    assert notice == PLUGINS_OFF_NOTICE and "Enable Plugins" in notice and "reinicie" in notice
    game.running = False
    game.now += 2.0
    assert client.read_state().notice == "", "jogo fechado nao pede plugin"
    game.running = True
    game.now += 2.0
    assert client.read_state().notice == "", "a espera recomeca quando o jogo reabre"
    game.now += 20.0
    assert client.read_state().notice == PLUGINS_OFF_NOTICE
    game.data = frame()
    game.now += 2.0
    state = client.read_state()
    assert state.connected and state.notice == ""


# --- telemetria/lmu-conversoes


def test_unidades_do_carro_do_piloto() -> None:
    """telemetria/lmu-conversoes"""
    def change(d: LMUObjectOut) -> None:
        d.scoring.scoringInfo.mRaining = 0.25
        own = player(d)[1]
        own.mUnfilteredThrottle, own.mUnfilteredSteering, own.mPhysicalSteeringWheelRange = 0.8, 0.5, 540.0

    state = _read(change)
    assert state.speed_kph == pytest.approx(180.0) and state.velocity_x == pytest.approx(50.0)
    assert state.tires.fl.live_temp_c == pytest.approx(90.0)
    assert [c.live_wear_pct for c in (state.tires.fl, state.tires.fr, state.tires.rl, state.tires.rr)] == [90, 80, 70, 60]
    assert state.energy is not None and state.energy.level_pct == 75.0
    assert state.diagnostics.brake_bias_pct == 54.0
    assert state.weather.precipitation_pct == 25.0
    assert (state.weather.track_temp_c, state.weather.air_temp_c) == (33.25, 21.5)
    assert (state.session_time_remain_sec, state.session_laps_remain) == (1800.0, None)
    assert state.fuel.level_pct == pytest.approx(0.6)
    assert state.inputs.throttle == pytest.approx(0.8)
    assert state.inputs.steering_rad == pytest.approx(-2.356, abs=0.001), "para a direita e negativo, como no irsdk"
    assert (state.track_name, state.car_name, state.standings[PLAYER].car_number) == ("Autódromo de Teste", "Modelo 5", "94")


@pytest.mark.parametrize(
    ("max_laps", "left"), [(2_147_483_647, None), (0, None), (30, 20), (10, 0), (5, 0)]
)
def test_voltas_restantes(max_laps: int, left: int | None) -> None:
    """telemetria/lmu-conversoes"""
    assert _read(lambda d: setattr(d.scoring.scoringInfo, "mMaxLaps", max_laps)).session_laps_remain == left


@pytest.mark.parametrize(
    ("avg", "level"),
    [
        (0.0, TrackWetness.DRY), (0.0099, TrackWetness.DRY), (0.01, TrackWetness.MOSTLY_DRY),
        (0.05, TrackWetness.VERY_LIGHTLY_WET), (0.15, TrackWetness.LIGHTLY_WET), (0.30, TrackWetness.MODERATELY_WET),
        (0.50, TrackWetness.VERY_WET), (0.75, TrackWetness.EXTREMELY_WET), (1.0, TrackWetness.EXTREMELY_WET),
        (float("nan"), TrackWetness.UNKNOWN),
    ],
)
def test_umidade_por_faixas(avg: float, level: TrackWetness) -> None:
    """telemetria/lmu-conversoes"""
    assert conv.wetness(avg) == level


@pytest.mark.parametrize(
    ("session", "name"),
    [(0, "Offline Testing"), (1, "Practice"), (4, "Practice"), (5, "Open Qualify"), (8, "Open Qualify"),
     (9, "Warmup"), (10, "Race"), (13, "Race")],
)
def test_tipo_de_sessao(session: int, name: str) -> None:
    """telemetria/lmu-conversoes"""
    assert _read(session=session).session_type == name


@pytest.mark.parametrize(
    ("phase", "state", "flag"),
    [(0, 1, None), (1, 2, None), (3, 3, None), (5, 4, "green"), (6, 4, "caution"), (7, 4, "red"), (8, 5, "checkered")],
)
def test_fase_vira_estado_e_bandeira(phase: int, state: int, flag: str | None) -> None:
    """telemetria/lmu-conversoes"""
    read = _read(phase=phase)
    assert read.session_state == state
    assert read.active_flags == ([flag] if flag else [])


def test_bandeiras_locais_e_bandeirada_do_lider() -> None:
    """telemetria/lmu-conversoes: setor com amarela vale 1 e limpo vale 11; pausa mantem o estado."""
    def local(d: LMUObjectOut) -> None:
        d.scoring.scoringInfo.mSectorFlag[1] = 1
        player(d)[0].mFlag = 6

    assert set(_read(local).active_flags) == {"yellow", "blue"}
    won = _read(lambda d: setattr(d.scoring.vehScoringInfo[0], "mFinishStatus", 1))
    assert (won.session_state, won.active_flags, won.race_finished) == (5, ["checkered"], False)
    assert conv.session_state(conv.PHASE_PAUSED, 3, False) == 3


@pytest.mark.parametrize(
    ("offsets", "code"),
    [
        ([], 1), ([(0.0, 2.0)], 2), ([(0.0, -2.0)], 3), ([(1.0, 2.0), (-1.0, -2.0)], 4),
        ([(1.0, 2.0), (-1.0, 3.0)], 5), ([(1.0, -2.0), (-1.0, -3.0)], 6),
        ([(5.0, 2.0)], 2), ([(5.1, 2.0)], 1), ([(-5.1, 2.0)], 1),
        ([(0.0, 1.0)], 2), ([(0.0, 0.9)], 1), ([(0.0, 5.5)], 2), ([(0.0, 5.6)], 1),
    ],
)
def test_carro_ao_lado(offsets: list[tuple[float, float]], code: int) -> None:
    """telemetria/lmu-calculados e telemetria/lmu-conversoes: numeracao do irsdk, ate 5 m e de 1 a 5,5 m."""
    assert conv.cars_alongside(offsets) == code


@pytest.mark.parametrize("heading", [0.0, 90.0, 200.0])
def test_lado_do_vizinho_nao_depende_do_rumo(heading: float) -> None:
    """telemetria/lmu-calculados: a esquerda de quem dirige, qualquer que seja o lado do mundo."""
    import math

    def change(d: LMUObjectOut) -> None:
        own = player(d)[0]
        turn(own, heading)
        other = d.scoring.vehScoringInfo[0].mPos
        left = math.radians(heading + 90.0)
        other.x, other.z = own.mPos.x + 2.5 * math.cos(left), own.mPos.z + 2.5 * math.sin(left)

    assert _read(change).car_left_right == 2


# --- telemetria/lmu-calculados


def test_posicao_e_diferencas_por_classe() -> None:
    """telemetria/lmu-calculados"""
    state = _read()
    assert [(r.position, r.class_position, r.car_class_name) for r in state.standings] == [
        (1, 1, "Hypercar"), (2, 2, "Hypercar"), (3, 1, "LMP2"), (4, 1, "LMGT3"), (5, 2, "LMGT3"), (6, 3, "LMGT3"),
    ]
    assert len({r.car_class_color for r in state.standings}) == 3
    own = state.standings[PLAYER]
    assert own.is_player and own.gap_to_leader_sec == pytest.approx(2.0) and own.interval_sec == pytest.approx(2.0)
    assert state.rival_ahead is not None and state.rival_behind is not None
    assert (state.rival_ahead.position, state.rival_behind.position) == (4, 6)
    assert state.rival_ahead.gap_to_player_sec == pytest.approx(2.0)
    assert state.rival_behind.gap_to_player_sec == pytest.approx(-2.0)
    assert [r.position for r in state.relative] == [1, 2, 3, 4, 5, 6]


def test_carro_de_seguranca_fica_fora_da_conta() -> None:
    """telemetria/lmu-calculados"""
    state = _read(lambda d: setattr(d.scoring.vehScoringInfo[0], "mVehicleClass", b"SafetyCar"))
    assert state.total_cars == 5 and state.player_position == 4
    assert state.standings[0].class_position == 1


@pytest.mark.parametrize(
    ("lateral", "edge", "surface"),
    [(6.9, 6.0, TrackSurface.ON_TRACK), (7.1, 6.0, TrackSurface.OFF_TRACK), (-7.1, -6.0, TrackSurface.OFF_TRACK),
     (50.0, 0.0, TrackSurface.ON_TRACK)],
)
def test_fora_da_pista_passa_um_metro_da_borda(lateral: float, edge: float, surface: TrackSurface) -> None:
    """telemetria/lmu-calculados"""
    def change(d: LMUObjectOut) -> None:
        player(d)[0].mPathLateral, player(d)[0].mTrackEdge = lateral, edge

    assert _read(change).incidents.track_surface == surface


def test_box_e_garagem() -> None:
    """telemetria/lmu-conversoes: pit lane, parado no box e garagem na numeracao do app."""
    def lane(d: LMUObjectOut) -> None:
        player(d)[0].mInPits = True

    def stall(d: LMUObjectOut) -> None:
        lane(d)
        player(d)[0].mPitState = 3

    assert _read(lane).incidents.track_surface == TrackSurface.APPROACHING_PITS
    stopped = _read(stall)
    assert stopped.incidents.track_surface == TrackSurface.IN_PIT_STALL
    assert stopped.pit.on_pit_road and stopped.pit.in_pit_stall


@pytest.mark.parametrize(("ahead", "meters"), [(0.0, 0.0), (0.2, 10.0), (0.5, 25.0), (0.6, 25.0), (-0.1, 0.0)])
def test_posicao_avanca_entre_duas_pontuacoes(ahead: float, meters: float) -> None:
    """telemetria/lmu-calculados: a 50 m/s, por ate 0,5 s."""
    state = _read(lambda d: setattr(player(d)[1], "mElapsedTime", 1000.0 + ahead))
    assert state.timing.lap_dist_pct * LAP_M == pytest.approx(2100.0 + meters, abs=0.01)


def test_posicao_estimada_nao_cruza_a_linha_antes_do_jogo() -> None:
    """telemetria/lmu-calculados"""
    def change(d: LMUObjectOut) -> None:
        player(d)[0].mLapDist = LAP_M - 1.0
        player(d)[1].mElapsedTime = 1000.4

    timing = _read(change).timing
    assert 0.999 < timing.lap_dist_pct < 1.0 and timing.current_lap == 11


def _drive(game: FakeGame, client: Any, laps: int, *, fuel: float = 2.5, energy: float = 0.04) -> RaceState:
    """Da voltas de 100 s com o piloto, da linha ate a linha, a 4 leituras por volta."""
    assert game.data is not None
    car, own = player(game.data)
    state = client.read_state()
    for _ in range(laps):
        for quarter in range(4):
            if quarter == 0:
                car.mTotalLaps += 1
            car.mLapDist = LAP_M * (quarter * 0.25 + 0.002)
            own.mFuel -= fuel / 4
            own.mVirtualEnergy -= energy / 4
            move(game.data, 25.0)
            game.now += 1.0
            state = client.read_state()
    return state


def test_consumo_e_energia_por_volta() -> None:
    """telemetria/lmu-calculados e telemetria/lmu-dados-proprios: a volta incompleta do comeco nao entra."""
    game = FakeGame(frame())
    client = game.client()
    first = client.read_state()
    assert first.fuel.avg_per_lap_l is None and first.energy is not None and first.energy.avg_per_lap_pct is None
    state = _drive(game, client, 4)
    assert state.fuel.avg_per_lap_l == pytest.approx(2.5, abs=0.05)
    assert state.fuel.laps_remaining == pytest.approx(state.fuel.level_l / state.fuel.avg_per_lap_l)
    assert state.energy is not None
    assert state.energy.avg_per_lap_pct == pytest.approx(4.0, abs=0.05)
    assert state.energy.laps_remaining == pytest.approx(state.energy.level_pct / 4.0, abs=0.3)


def test_volta_com_amarela_geral_fica_fora_da_media_de_energia() -> None:
    """telemetria/lmu-dados-proprios"""
    game = FakeGame(frame())
    client = game.client()
    _drive(game, client, 3)
    game.data.scoring.scoringInfo.mGamePhase = 6
    state = _drive(game, client, 1, energy=0.01)
    game.data.scoring.scoringInfo.mGamePhase = 5
    state = _drive(game, client, 1)
    assert state.energy is not None and state.energy.avg_per_lap_pct == pytest.approx(4.0, abs=0.05)


def test_outra_sessao_zera_o_que_se_acumulou() -> None:
    """telemetria/lmu-calculados: relogio que volta e reinicio de sessao."""
    game = FakeGame(frame())
    client = game.client()
    assert _drive(game, client, 3).energy.avg_per_lap_pct is not None
    game.data = frame(et=5.0)
    assert client.read_state().energy.avg_per_lap_pct is None


def test_rejoin_com_o_carro_parado_fora_da_pista() -> None:
    """telemetria/lmu-calculados"""
    def change(d: LMUObjectOut) -> None:
        car, own = player(d)
        car.mPathLateral = 12.0
        own.mLocalVel.z = 0.0

    assert _read(change).rejoin_active
    assert not _read().rejoin_active


def test_classificacao_compara_melhores_voltas() -> None:
    """telemetria/lmu-calculados: fora da corrida a diferenca e de tempo de volta, na classe."""
    state = _read(session=5)
    assert state.standings[PLAYER].gap_to_leader_sec == 1.0
    assert state.standings[5].interval_sec == 1.0


# --- telemetria/lmu-dados-proprios


def test_energia_que_nunca_passou_de_zero_e_carro_que_nao_usa() -> None:
    """telemetria/lmu-dados-proprios: acabar e diferente de nao ter."""
    game = FakeGame(frame())
    own = player(game.data)[1]
    own.mVirtualEnergy = 0.0
    client = game.client()
    assert client.read_state().energy is None
    own.mVirtualEnergy = 0.5
    assert client.read_state().energy is not None
    own.mVirtualEnergy = 0.0
    state = client.read_state()
    assert state.energy is not None and state.energy.level_pct == 0.0


def test_limites_de_pista_danos_e_composto() -> None:
    """telemetria/lmu-dados-proprios"""
    def change(d: LMUObjectOut) -> None:
        car, own = player(d)
        own.mTrackLimitsSteps, car.mNumPenalties = 6, 1
        own.mDentSeverity[2] = 2
        own.mDetached = True
        own.mWheels[1].mFlat = True
        own.mWheels[2].mCompoundType = 2

    state = _read(change)
    assert state.track_limits is not None and state.damage is not None
    assert (state.track_limits.points, state.track_limits.points_per_penalty) == (1.5, 5.0)
    assert state.track_limits.pending_penalties == 1
    assert (state.damage.dents[2], state.damage.parts_detached, state.damage.flat_tires) == (2, True, 1)
    assert (state.tires.fl.compound, state.tires.rl.compound) == ("M", "H")


def test_troca_de_piloto_e_quem_esta_ao_volante() -> None:
    """telemetria/lmu-dados-proprios"""
    game = FakeGame(frame())
    client = game.client()
    state = client.read_state()
    assert state.player_at_wheel is True and state.standings[3].driver_swaps == 0
    game.data.scoring.vehScoringInfo[3].mDriverName = b"Piloto 44"
    player(game.data)[0].mDriverName = b"Piloto 55"
    move(game.data, 1.0)
    for _ in range(2):
        state = client.read_state()
    assert state.standings[3].driver_swaps == 1 and state.standings[3].driver_name == "Piloto 44"
    assert state.player_at_wheel is False


@pytest.mark.parametrize(("phase", "yellow", "fcy"), [(5, 0, "none"), (6, 2, "pits_closed"), (6, 4, "pits_open"), (6, 0, "active")])
def test_estado_da_amarela_geral(phase: int, yellow: int, fcy: str) -> None:
    """telemetria/lmu-dados-proprios"""
    assert _read(lambda d: setattr(d.scoring.scoringInfo, "mYellowFlagState", yellow), phase=phase).fcy == fcy


def test_o_que_o_lmu_nao_tem_fica_vazio() -> None:
    """telemetria/lmu-dados-proprios"""
    state = _read()
    assert (state.sof, state.player_irating, state.player_license_str) == (0, None, "")
    assert (state.incidents.my_incident_count, state.incidents.incident_limit, state.pit.pit_sv_flags) == (0, None, 0)
    assert all(r.irating is None and not r.license_str and not r.country_code for r in state.standings)


def test_iracing_nao_ganha_dado_do_lmu() -> None:
    """telemetria/lmu-dados-proprios: no iRacing os campos proprios ficam vazios."""
    from src.telemetry.mock_client import MockTelemetryClient

    for state in (RaceState(), MockTelemetryClient().read_state()):
        assert state.game == "iracing"
        assert (state.energy, state.fcy, state.track_limits, state.damage, state.player_at_wheel) == (None,) * 5
        assert all(c.live_wear_pct is None and c.live_temp_c is None for c in (state.tires.fl, state.tires.rr))


# --- telemetria/desgaste-num-campo-so


@pytest.mark.parametrize(
    ("pit", "estimated", "stint", "live", "want"),
    [(100.0, 70.0, 5, 82.4, (82, False)), (None, 70.0, 5, 0.0, (0, False)), (100.0, 70.0, 5, None, (70, True)),
     (88.0, 70.0, 5, None, (88, False))],
)
def test_desgaste_ao_vivo_vence(pit: Any, estimated: float, stint: int, live: Any, want: tuple[int, bool]) -> None:
    """telemetria/desgaste-num-campo-so: no LMU a leitura da pista; no iRacing, tudo como era."""
    assert display_tire_wear(pit, estimated, stint, live_pct=live) == want


# --- telemetria/jogo-ativo e projeto


def test_lmu_e_detectado_pelo_processo(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/jogo-ativo: sem "Enable Plugins" nao ha memoria, e o app ja esta no LMU."""
    asked: list[str] = []
    monkeypatch.setattr(game_mod, "process_is_running", lambda exe: asked.append(exe) is None)
    chosen = game_mod.GameSelector("auto", "iracing").decide()
    assert (chosen.game, asked) == ("lmu", ["Le Mans Ultimate.exe"])
    monkeypatch.setattr(game_mod, "process_is_running", lambda _exe: False)
    assert game_mod.GameSelector("auto", "iracing").decide().game == "iracing"


def test_lista_de_processos_do_windows() -> None:
    """telemetria/jogo-ativo: acha este proprio Python, sem olhar maiusculas, e nao acha o que nao existe."""
    import sys
    from pathlib import Path

    from src.telemetry.named_mapping import process_is_running

    own = Path(sys.executable).name
    assert sys.platform == "win32"
    assert process_is_running(own.upper()) and not process_is_running("apex_nao_existe.exe")


def test_jogo_aberto_na_maquina_nao_entra_na_suite() -> None:
    """projeto/teste-sem-chave-nem-rede: memoria, processo e API local dos jogos ficam bloqueados."""
    assert NamedMapping.open("LMU_Data", 0) is None
    assert NamedMapping.open("Local\\IRSDKMemMapFileName", 8) is None
    assert game_mod.lmu_is_open() is False and game_mod.iracing_is_open() is False
    with socket.socket() as sock, pytest.raises(OSError, match="API local"):
        sock.connect(("127.0.0.1", 6397))


def test_codigo_do_lmu_so_le_o_que_o_jogo_publica() -> None:
    """projeto/so-sdk-oficial: a API local so em `lmu_local_api.py`; nem memoria do processo, nem plugin de terceiros, nem envio."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src"
    sources = {p.name: p.read_text(encoding="utf-8") for p in root.rglob("*.py")}
    assert [name for name, text in sources.items() if "6397" in text or '"/rest/' in text] == ["lmu_local_api.py"]
    everything = "\n".join(p.read_text(encoding="utf-8") for p in root.rglob("*.py"))
    for forbidden in ("ReadProcessMemory", "WriteProcessMemory", "CreateRemoteThread", "$rFactor2SMMP"):
        assert forbidden not in everything
    for name in ("lmu_client.py", "named_mapping.py"):
        source = (root / "telemetry" / name).read_text(encoding="utf-8")
        assert "CreateFileMapping" not in source and "PitCommand" not in source


# --- telemetria/fotografia-do-lmu


def test_fotografia_sai_sem_dado_de_pessoa(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    """telemetria/fotografia-do-lmu"""
    data = frame()
    info = data.scoring.scoringInfo
    info.mServerName, info.mServerPublicIP, info.mServerPort = b"Liga Secreta", 0x0A0B0C0D, 54297
    info.mPlrFileName, info.mPlayerName = b"SegredoPlr", b"Segredo Silva"
    secret = b"Segredo Silva de Nome Comprido"
    for i, car in enumerate(data.scoring.vehScoringInfo[:6]):
        car.mDriverName, car.mSteamID = secret, 76_500_000_000_000_000 + i
    data.scoring.scoringStream = b"Segredo nos resultados"
    first_path = data.paths._fields_[0][0]
    setattr(data.paths, first_path, b"C:\\Users\\Segredo")
    game = FakeGame(data)
    monkeypatch.setattr(lmu_recorder, "LMUMemory", SimpleNamespace(open=game.open))
    assert lmu_recorder.main(["--out", str(tmp_path), "--count", "1", "--interval", "0"]) == 0
    (saved,) = tmp_path.glob("*.bin.gz")
    clean = lmu_recorder.load_frame(saved)
    raw = bytes(clean)
    assert b"Segredo" not in raw and b"Secreta" not in raw and b"Comprido" not in raw
    assert (76_500_000_000_000_000).to_bytes(8, "little") not in raw
    got = clean.scoring.scoringInfo
    assert (got.mServerPublicIP, got.mServerPort, got.mServerName) == (0, 0, b"Servidor")
    assert clean.scoring.vehScoringInfo[PLAYER].mDriverName == got.mPlayerName == b"Piloto 05"
    state = FakeGame(clean).client().read_state()
    assert state.connected and state.player_position == 5 and state.player_at_wheel


@pytest.mark.parametrize("data", [None, LMUObjectOut()], ids=["jogo-fechado", "no-menu"])
def test_gravador_sem_sessao_nao_grava(monkeypatch: pytest.MonkeyPatch, tmp_path: Any, data: Any) -> None:
    """telemetria/fotografia-do-lmu"""
    monkeypatch.setattr(lmu_recorder, "LMUMemory", SimpleNamespace(open=FakeGame(data).open))
    assert lmu_recorder.main(["--out", str(tmp_path), "--interval", "0"]) == 1
    assert list(tmp_path.iterdir()) == []


# --- achados da revisao: telemetria/lmu-calculados


def test_posicao_nao_recua_quando_a_pontuacao_vem_menor_que_a_estimativa() -> None:
    """telemetria/lmu-calculados: por fora da curva o carro anda mais que o eixo da pista; recuo apagaria o mapa."""
    game = FakeGame(frame())
    client = game.client()
    car, own = player(game.data)
    seen = []
    for step in range(40):
        own.mElapsedTime += 0.05
        if step % 4 == 3:
            game.data.scoring.scoringInfo.mCurrentET = own.mElapsedTime
            car.mLapDist += 50.0 * 0.2 * 0.8
        seen.append(client.read_state().timing.lap_dist_pct)
    assert seen == sorted(seen) and seen[-1] > seen[0]
    car.mLapDist -= 30.0
    assert client.read_state().timing.lap_dist_pct < seen[-1], "re de verdade aparece"


def test_rivais_avancam_junto_com_o_piloto() -> None:
    """telemetria/lmu-calculados: lado a lado, o gap nao oscila entre duas pontuacoes, nem de outra classe."""
    def change(d: LMUObjectOut) -> None:
        d.scoring.vehScoringInfo[2].mLapDist = player(d)[0].mLapDist + 5.0
        player(d)[1].mElapsedTime += 0.19

    state = _read(change)
    assert next(r for r in state.relative if r.car_idx == 22).gap_to_player_sec == pytest.approx(0.1)
    assert state.standings[2].gap_to_player_sec == pytest.approx(0.1)


def test_volta_de_apresentacao_nao_conta_no_progresso() -> None:
    """telemetria/lmu-calculados: todos cruzam a linha na apresentacao; a diferenca nao ganha nem perde uma volta."""
    data = frame(phase=3)
    cars = data.scoring.vehScoringInfo[:6]
    for car in cars:
        car.mTotalLaps = 0
    game = FakeGame(data)
    client = game.client()
    for meters in range(4500, 15000, 100):
        data.scoring.scoringInfo.mGamePhase = 5 if meters >= 9900 else 3
        for i, car in enumerate(cars):
            car.mLapDist = (meters - 140 * i) % LAP_M
            car.mTimeIntoLap = car.mLapDist / LAP_M * 100.0
        move(data, 2.0)
        game.now += 1.0
        state = client.read_state()
        if meters >= 9900:
            assert state.rival_ahead.gap_to_player_sec == pytest.approx(2.8, abs=0.01), meters
            assert {r.lap_rel for r in state.relative} == {0}


def test_carro_do_piloto_nao_muda_de_nome_sem_telemetria() -> None:
    """telemetria/lmu-calculados: fora do carro, o modelo continua o ultimo conhecido."""
    game = FakeGame(frame())
    client = game.client()
    game.data.telemetry.playerHasVehicle = False
    assert client.read_state().car_name in ("Modelo 5", "Unknown")
    game.data.telemetry.playerHasVehicle = True
    assert client.read_state().car_name == "Modelo 5"
    for tel in (game.data.telemetry,):
        tel.playerHasVehicle, tel.activeVehicles = False, 0
    assert client.read_state().car_name == "Modelo 5"
    game.data.scoring.scoringInfo.mSession = 11
    assert client.read_state().car_name == "Modelo 5"


def test_carro_na_garagem_fica_fora_do_relativo() -> None:
    """telemetria/lmu-calculados"""
    state = _read(lambda d: setattr(d.scoring.vehScoringInfo[3], "mInGarageStall", True), session=1)
    assert 23 not in [r.car_idx for r in state.relative] and 24 in [r.car_idx for r in state.relative]
    assert 23 in [r.car_idx for r in state.standings]


def test_nome_vazio_por_uma_leitura_nao_e_troca_de_piloto() -> None:
    """telemetria/lmu-dados-proprios"""
    game = FakeGame(frame())
    client = game.client()
    for name in (b"Piloto 01", b"", b"Piloto 01"):
        game.data.scoring.vehScoringInfo[0].mDriverName = name
        state = client.read_state()
    assert state.standings[0].driver_swaps == 0


def test_fotografia_parada_nao_fica_presa_pelo_app() -> None:
    """telemetria/lmu-parado: parada e reaberta a cada tentativa, e solta toda vez."""
    game = FakeGame(frame())
    client = game.client()
    client.read_state()
    for _ in range(3):
        game.now += 2.5
        client.read_state()
    assert game.opened > 1 and game.opened == game.closed
