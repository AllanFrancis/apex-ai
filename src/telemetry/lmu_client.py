"""Leitor do Le Mans Ultimate pela memoria compartilhada nativa do jogo, so leitura (telemetria/leitor-lmu)."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
import ctypes
from dataclasses import dataclass, replace
import logging
import math
import time
from typing import Any

from src.telemetry import lmu_convert as conv
from src.telemetry.base import TelemetryClient
from src.telemetry.game import LMU, lmu_is_open
from src.telemetry.iracing_client import compute_live_gap_sec, compute_live_race_progress
from src.telemetry.irating_calc import REJOIN_SLOW_KPH, compute_rejoin_status
from src.telemetry.lap_fuel import LapFuelTracker
from src.telemetry.lmu_local_api import LMULocalApi
from src.telemetry.lmu_shared_memory import MAPPING_NAME, MAX_VEHICLES, LMUObjectOut
from src.telemetry.named_mapping import NamedMapping, page_rounded
from src.telemetry.state import (
    LAP_START_MAX_PCT,
    CarDiagnosticsState,
    DamageState,
    DriverInputState,
    EnergyState,
    FuelState,
    IncidentState,
    PitState,
    RaceState,
    RivalInfo,
    TimingState,
    TireCornerState,
    TiresState,
    TrackLimitsState,
    TrackSurface,
    TrackWeatherState,
    decode_engine_warnings,
    decode_session_flags,
)

logger = logging.getLogger(__name__)

LAYOUT_SIZE = ctypes.sizeof(LMUObjectOut)
STALE_SEC = 2.0
PLUGINS_OFF_AFTER_SEC = 15.0
MAX_EXTRAPOLATION_SEC = 0.5
_COPY_ATTEMPTS = 3

PLUGINS_OFF_NOTICE = (
    'O Le Mans Ultimate está aberto, mas não está liberando a telemetria. No jogo, ligue "Enable Plugins" em '
    "Settings, Gameplay, e reinicie o jogo."
)
UNKNOWN_LAYOUT_NOTICE = (
    "O Le Mans Ultimate mudou o formato da telemetria nesta versão do jogo, e o Apex ainda não o conhece. "
    "Atualize o Apex; até lá ele não conecta ao LMU."
)


MAX_SESSION_SEC = 7 * 86400.0  # acima disso o fim informado pelo jogo nao e um fim
# Tipo da sessao -> nome dela na previsao do tempo
_FORECAST_SESSION = {"Practice": "PRACTICE", "Open Qualify": "QUALIFY", "Race": "RACE"}


class UnknownLayout(Exception):
    """O que esta na memoria nao e o que este leitor conhece."""


def _offset(*path: str) -> int:
    kind: Any = LMUObjectOut
    total = 0
    for name in path:
        total += getattr(kind, name).offset
        kind = dict(kind._fields_)[name]
    return total


_ET_AT = _offset("scoring", "scoringInfo", "mCurrentET")
_TELEMETRY_AT = _offset("telemetry")


def check_frame(data: LMUObjectOut) -> bool:
    """True com sessao carregada, False no menu; `UnknownLayout` quando o conteudo nao faz sentido."""
    info = data.scoring.scoringInfo
    if not 0 <= info.mNumVehicles <= MAX_VEHICLES or data.telemetry.activeVehicles > MAX_VEHICLES:
        raise UnknownLayout("numero de carros")
    track = conv.text(info.mTrackName)
    if any(not ch.isprintable() for ch in track) or "\ufffd" in track:
        raise UnknownLayout("nome da pista")
    if not (math.isfinite(info.mCurrentET) and math.isfinite(info.mLapDist)):
        raise UnknownLayout("relogio")
    return bool(data.generic.gameVersion and track and info.mNumVehicles > 0 and info.mLapDist > 0.0)


class LMUMemory:
    """O mapeamento aberto e a copia conferida dele. Os testes trocam esta classe por uma fotografia."""

    def __init__(self, mapping: NamedMapping) -> None:
        self._mapping = mapping

    @classmethod
    def open(cls) -> LMUMemory | None:
        """None quando o jogo nao publicou a memoria; `UnknownLayout` quando o tamanho e de outra versao."""
        mapping = NamedMapping.open(MAPPING_NAME, 0)
        if mapping is None:
            return None
        if mapping.size != page_rounded(LAYOUT_SIZE):
            mapping.close()
            raise UnknownLayout("tamanho")
        return cls(mapping)

    def _clocks(self) -> tuple[bytes, bytes]:
        """Relogio da pontuacao e comeco da telemetria (indice do piloto e relogio do primeiro carro)."""
        return self._mapping.read(_ET_AT, 8), self._mapping.read(_TELEMETRY_AT, 24)

    def read(self) -> LMUObjectOut:
        """Copia sem segurar a trava do jogo: se os relogios andaram durante a copia, copia de novo."""
        raw = b""
        for _ in range(_COPY_ATTEMPTS):
            before = self._clocks()
            raw = self._mapping.read(0, LAYOUT_SIZE)
            if self._clocks() == before:
                break
        return LMUObjectOut.from_buffer_copy(raw)

    def close(self) -> None:
        self._mapping.close()


@dataclass(slots=True)
class _CarTrack:
    """O que se acumula de um carro durante a sessao."""

    entry: str = ""
    crossed_line: bool = False  # ja passou pela linha: antes disso o fim da volta e o grid, e nao a volta 1
    progress: float | None = None
    last_lap: int = -1
    stint_laps: int = 1
    was_in_pit: bool = False
    out_lap: bool = False
    start_position: int = 0
    driver: tuple[int, str] | None = None
    driver_swaps: int = 0
    model: str = ""
    raw_dist: float = -math.inf  # ultima distancia do jogo e a publicada, em metros
    dist: float = 0.0


class _EnergyMeter:
    """Energia virtual por volta. Carro que nunca teve energia acima de zero nao usa (telemetria/lmu-dados-proprios)."""

    def __init__(self) -> None:
        self._used: deque[float] = deque(maxlen=5)
        self._seen = False
        self._lap = -1
        self._at_start: float | None = None

    def update(self, lap: int, level: float | None, lap_dist_pct: float, dirty: bool) -> EnergyState | None:
        if level is None or (level <= 0.0 and not self._seen):
            return None
        self._seen = True
        if lap != self._lap:
            # So a volta acompanhada desde a linha, sem box nem amarela geral, entra na media
            whole = lap == self._lap + 1 and self._at_start is not None and not dirty
            if whole and 0.05 < self._at_start - level < 100.0:
                self._used.append(self._at_start - level)
            self._at_start = level if 0.0 <= lap_dist_pct <= LAP_START_MAX_PCT else None
            self._lap = lap
        elif dirty:
            self._at_start = None
        avg = sum(self._used) / len(self._used) if self._used else None
        return EnergyState(level, round(avg, 2) if avg else None, round(level / avg, 2) if avg else None)


class LMUClient(LapFuelTracker, TelemetryClient):
    """Monta o mesmo `RaceState` do iRacing a partir do `LMU_Data`. Nao envia nada ao jogo."""

    game = LMU

    def __init__(
        self,
        reconnect_interval_sec: float = 2.0,
        fuel_avg_window_laps: int = 5,
        open_memory: Callable[[], LMUMemory | None] = LMUMemory.open,
        game_running: Callable[[], bool] = lmu_is_open,
        clock: Callable[[], float] = time.monotonic,
        local_api: LMULocalApi | None = None,
    ) -> None:
        self.local_api = local_api or LMULocalApi()
        self._reconnect_interval_sec = reconnect_interval_sec
        self._open_memory = open_memory
        self._game_running = game_running
        self._clock = clock
        self._memory: LMUMemory | None = None
        self._connected = False
        self._last_attempt = -math.inf
        self._waiting_plugins_since: float | None = None
        self._notice = ""
        self._stamp: tuple[float, float] | None = None  # relogios da ultima leitura
        self._stamp_at = 0.0
        self._car_name = "Unknown"  # so a telemetria do proprio carro diz o modelo; vale ate desconectar
        self._init_lap_tracking(fuel_avg_window_laps)
        self._reset_session()

    # Conexao

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self) -> bool:
        now = self._clock()
        if self._connected:
            return True
        if now - self._last_attempt < self._reconnect_interval_sec:
            return False
        self._last_attempt = now
        data = self._try_read(now)
        if data is None:
            return False
        if self._clocks(data) == self._stamp:
            self._close_memory()  # a fotografia parada que derrubou a conexao: solta, para ela sumir com o jogo
            return False
        self._connected = True
        self._stamp, self._stamp_at = self._clocks(data), now
        self._reset_session()
        logger.info("Le Mans Ultimate conectado (gameVersion %d).", data.generic.gameVersion)
        return True

    def _try_read(self, now: float) -> LMUObjectOut | None:
        """Uma leitura com sessao carregada; sem ela, deixa em `_notice` o que o piloto pode resolver."""
        try:
            if self._memory is None:
                self._memory = self._open_memory()
            if self._memory is None:
                self._notice = self._plugins_notice(now)
                return None
            self._waiting_plugins_since = None
            data = self._memory.read()
            ready = check_frame(data)
        except UnknownLayout as exc:
            if self._notice != UNKNOWN_LAYOUT_NOTICE:
                logger.warning("LMU_Data nao reconhecido (%s).", exc)
            self._notice = UNKNOWN_LAYOUT_NOTICE
            self._close_memory()
            return None
        self._notice = ""
        if not ready:
            self._close_memory()  # no menu, solta: se o jogo fechar, a memoria some junto
            return None
        return data

    def _plugins_notice(self, now: float) -> str:
        if not self._game_running():
            self._waiting_plugins_since = None
            return ""
        if self._waiting_plugins_since is None:
            self._waiting_plugins_since = now
        return PLUGINS_OFF_NOTICE if now - self._waiting_plugins_since >= PLUGINS_OFF_AFTER_SEC else ""

    def _close_memory(self) -> None:
        if self._memory is not None:
            self._memory.close()
            self._memory = None

    def disconnect(self) -> None:
        self.local_api.pause()
        self._connected = False
        self._close_memory()
        self._reset_session()
        self._car_name = "Unknown"

    @staticmethod
    def _clocks(data: LMUObjectOut) -> tuple[float, float]:
        return data.scoring.scoringInfo.mCurrentET, data.telemetry.telemInfo[0].mElapsedTime

    def _session_ended(self, data: LMUObjectOut, now: float) -> bool:
        """telemetria/lmu-parado: relogios parados, a menos que o jogo diga que esta em pausa e siga aberto."""
        stamp = self._clocks(data)
        if stamp != self._stamp:
            self._stamp, self._stamp_at = stamp, now
            return False
        if now - self._stamp_at < STALE_SEC:
            return False
        if data.scoring.scoringInfo.mGamePhase == conv.PHASE_PAUSED and self._game_running():
            self._stamp_at = now  # confere o processo de novo so daqui a STALE_SEC
            return False
        return True

    # Leitura

    def read_state(self) -> RaceState:
        now = self._clock()
        if not self._connected and not self.connect():
            return self._offline()
        data = self._try_read(now)
        if data is None or self._session_ended(data, now):
            self.disconnect()
            return self._offline()
        return self._build_state(data)

    def _offline(self) -> RaceState:
        return RaceState(timestamp_sec=time.time(), source=LMU, game=LMU, connected=False, notice=self._notice)

    def _reset_session(self) -> None:
        self._session_key: tuple[str, int] | None = None
        self._last_et = -1.0
        self._session_state = 1
        self._fcy = "none"
        self._flags = 0
        self._left_the_grid = False
        self._cars: dict[int, _CarTrack] = {}
        self._energy = _EnergyMeter()
        self._track_name = "Unknown"
        self._session_environment = "offline"
        self._reset_lap_tracking()

    def _follow_session(self, info: Any) -> None:
        """Sessao nova (outra pista, outro numero de sessao, ou o relogio voltou: reinicio) zera o acumulado."""
        key = (conv.text(info.mTrackName), int(info.mSession))
        if self._session_key is not None and (key != self._session_key or info.mCurrentET < self._last_et - 1.0):
            previous = self._compute_filtered_avg_fuel() if key[0] == self._session_key[0] else None
            self._reset_session()
            self._prior_session_avg_fuel_l = previous
        self._session_key, self._last_et = key, info.mCurrentET
        self._track_name = key[0]
        self._session_environment = conv.session_environment(info.mGameMode)

    def _build_state(self, data: LMUObjectOut) -> RaceState:
        info = data.scoring.scoringInfo
        self._follow_session(info)
        telemetry = {t.mID: t for t in data.telemetry.telemInfo[: data.telemetry.activeVehicles]}
        vehicles = [
            v for v in data.scoring.vehScoringInfo[: info.mNumVehicles] if not conv.car_class(conv.text(v.mVehicleClass)).is_pace_car
        ]
        player = next((v for v in vehicles if v.mIsPlayer), None)
        own = telemetry.get(player.mID) if player is not None and data.telemetry.playerHasVehicle else None

        leader = min((v for v in vehicles if v.mPlace > 0), key=lambda v: v.mPlace, default=None)
        race_won = info.mSession >= 10 and leader is not None and leader.mFinishStatus == 1
        before, self._session_state = self._session_state, conv.session_state(info.mGamePhase, self._session_state, race_won)
        if before < 4 <= self._session_state:
            self._forget_formation_lap()
        self._fcy = conv.fcy_state(info.mGamePhase, conv.signed_byte(info.mYellowFlagState), self._fcy)
        own_flag = player.mFlag if player is not None else 0
        flags = self._flags = conv.session_flags(
            info.mGamePhase, self._session_state, list(info.mSectorFlag), own_flag, self._flags
        )
        ahead = own.mElapsedTime - info.mCurrentET if own is not None else 0.0
        standings = self._build_standings(info, vehicles, telemetry, player, min(max(0.0, ahead), MAX_EXTRAPOLATION_SEC))

        state = RaceState(
            timestamp_sec=time.time(),
            source=LMU,
            game=LMU,
            connected=True,
            is_on_track=bool(info.mInRealtime and own is not None),
            session_type=conv.session_type(info.mSession),
            session_environment=self._session_environment,
            track_name=self._track_name,
            total_cars=len(standings),
            session_time_remain_sec=conv.time_remaining(info.mEndET, info.mCurrentET),
            session_laps_remain=conv.laps_remaining(info.mMaxLaps, leader.mTotalLaps if leader is not None else 0),
            session_state=self._session_state,
            race_finished=bool(info.mSession >= 10 and player is not None and player.mFinishStatus == 1),
            session_flags=flags,
            active_flags=decode_session_flags(flags),
            player_license_str="",
            player_country_code="",
            weather=self._weather(info),
            standings=standings,
            rivals=[r for r in standings if not r.is_player],
            fcy=self._fcy,
        )
        if standings:
            state.leader_est_lap_time_sec = standings[0].best_lap_time_sec or standings[0].last_lap_time_sec
            state.leader_lap_dist_pct = standings[0].lap_dist_pct
        if player is not None:
            self._fill_player(state, info, player, own)
            self._fill_around_player(state, vehicles, player)
        self._fill_from_local_api(state, info)
        return state

    def _fill_from_local_api(self, state: RaceState, info: Any) -> None:
        """telemetria/lmu-api-dados: o que a memoria nao traz. O consumo so entra onde ainda nao ha media medida."""
        own = next((r for r in state.standings if r.is_player), None)
        elapsed, end = float(info.mCurrentET), float(info.mEndET)
        self.local_api.follow(self._session_key, elapsed, state.is_on_track, own.driver_name if own is not None else "",
                              at_wheel=state.player_at_wheel is True)
        if not state.is_on_track:
            return
        data = self.local_api.data()
        state.pit_menu = data.plan
        state.forecast = data.forecast.get(_FORECAST_SESSION.get(state.session_type, ""))
        if 0.0 < end < MAX_SESSION_SEC:
            state.session_elapsed_pct = min(100.0, elapsed / end * 100.0)
        elif state.session_laps_remain is not None and info.mMaxLaps > 0:  # corrida por voltas
            state.session_elapsed_pct = min(100.0, max(0.0, 100.0 - state.session_laps_remain / info.mMaxLaps * 100.0))
        energy, fuel = state.energy, state.fuel
        if energy is not None and energy.avg_per_lap_pct is None and data.energy_per_lap:
            avg = data.energy_per_lap * 100.0
            state.energy = EnergyState(energy.level_pct, round(avg, 2), round(energy.level_pct / avg, 2))
        if (fuel.avg_per_lap_l is None or fuel.avg_is_historical) and data.fuel_per_lap and fuel.max_capacity_l:
            fuel.avg_per_lap_l = data.fuel_per_lap * fuel.max_capacity_l
            fuel.laps_remaining = fuel.level_l / fuel.avg_per_lap_l
            fuel.avg_is_historical = False

    def _forget_formation_lap(self) -> None:
        """Na largada, quem ainda nao completou volta recomeca a conta: a de apresentacao nao vale (suposto)."""
        for track in self._cars.values():
            if track.last_lap <= 0:
                track.crossed_line, track.progress = False, None

    @staticmethod
    def _lap_dist(track: _CarTrack, car: Any, own: Any, lap_m: float, ahead: float) -> float:
        """Fracao da volta. A pontuacao vem ~5 vezes por segundo: entre duas, todo carro avanca pela velocidade,
        sem cruzar a linha antes do jogo nem recuar quando a pontuacao seguinte vem menor que a estimativa."""
        raw = dist = float(car.mLapDist)
        if 0.0 <= raw < lap_m:
            speed = conv.body_velocity((own if own is not None else car).mLocalVel)[0]
            dist = min(raw + max(0.0, speed) * ahead, lap_m * 0.999999)
            if raw >= track.raw_dist >= 0.0:
                dist = max(dist, track.dist)
        track.raw_dist, track.dist = raw, dist
        return _lap_fraction(dist, lap_m)

    # Classificacao

    def _build_standings(
        self, info: Any, vehicles: list[Any], telemetry: dict[int, Any], player: Any, ahead: float
    ) -> list[RivalInfo]:
        ordered = sorted(vehicles, key=lambda v: (v.mPlace <= 0, v.mPlace, v.mID))
        rows: list[RivalInfo] = []
        class_count: dict[int, int] = {}
        for rank, car in enumerate(ordered, start=1):
            row = self._row(car, telemetry.get(car.mID), rank, info.mLapDist, ahead)
            class_count[row.car_class_id] = row.class_position = class_count.get(row.car_class_id, 0) + 1
            rows.append(row)
        for gone in self._cars.keys() - {v.mID for v in vehicles}:
            del self._cars[gone]
        if info.mSession >= 10:
            self._race_gaps(rows, {v.mID: v for v in vehicles}, player)
        else:
            _best_lap_gaps(rows)
        return rows

    def _row(self, car: Any, own: Any, rank: int, lap_m: float, ahead: float) -> RivalInfo:
        entry_name = conv.text(car.mVehicleName)
        track = self._cars.get(car.mID)
        if track is None or track.entry != entry_name:  # o numero e reaproveitado quando alguem sai do servidor
            track = self._cars[car.mID] = _CarTrack(entry=entry_name)
        dist = self._lap_dist(track, car, own, lap_m, ahead)
        laps = int(car.mTotalLaps)
        in_pit = bool(car.mInPits or car.mInGarageStall)
        track.crossed_line = track.crossed_line or laps > 0 or dist < 0.5
        near_line = not 0.15 <= dist < 0.85  # so ali a volta e a distancia podem chegar trocadas
        track.progress = (
            compute_live_race_progress(
                lap=laps + 1,
                laps_completed=laps,
                lap_dist_pct=dist,
                prev_progress=track.progress if near_line else None,
            )
            if track.crossed_line
            else dist - 1.0
        )
        if in_pit and not track.was_in_pit:
            track.stint_laps, track.out_lap = 0, True
        elif track.last_lap >= 0 and laps > track.last_lap:
            track.stint_laps += 1
            track.out_lap = track.out_lap and in_pit
        elif track.last_lap < 0:
            track.stint_laps = laps + 1
        track.was_in_pit, track.last_lap = in_pit, laps
        driver = (int(car.mSteamID), conv.text(car.mDriverName))
        if driver[1]:  # nome vazio por uma leitura nao e troca
            track.driver_swaps += track.driver is not None and driver != track.driver
            track.driver = driver
        track.model = (conv.text(own.mVehicleModel) if own is not None else "") or track.model
        if not track.start_position:
            track.start_position = car.mQualification if car.mQualification > 0 else rank

        klass = conv.car_class(conv.text(car.mVehicleClass))
        compound = conv.COMPOUNDS.get(own.mWheels[0].mCompoundType, "D") if own is not None else "D"
        return RivalInfo(
            car_idx=int(car.mID),
            driver_name=driver[1] or f"Carro {conv.car_number(entry_name) or rank}",
            car_number=conv.car_number(entry_name),
            position=rank,
            lap_dist_pct=dist,
            on_pit_road=in_pit,
            last_lap_time_sec=conv.positive(car.mLastLapTime),
            best_lap_time_sec=conv.positive(car.mBestLapTime),
            is_player=bool(car.mIsPlayer),
            start_position=track.start_position,
            pos_delta=track.start_position - rank,
            country_code="",
            license_letter="",
            license_str="",
            car_class_id=klass.id,
            car_class_name=klass.name,
            car_class_color=klass.color,
            car_screen_name=track.model or entry_name,
            lap=laps + 1,
            laps_completed=laps,
            stint_laps=max(1, track.stint_laps),
            tire_compound=compound,
            out_lap=track.out_lap,
            driver_swaps=track.driver_swaps,
        )

    def _race_gaps(self, rows: list[RivalInfo], cars: dict[int, Any], player: Any) -> None:
        """Diferencas em segundos pelo progresso. O tempo estimado do jogo so compara carros da mesma classe."""
        player_row = next((r for r in rows if r.is_player), None)
        reference = player if player is not None else cars[rows[0].car_idx] if rows else None
        lap_sec = reference.mEstimatedLapTime if reference is not None and reference.mEstimatedLapTime > 5.0 else 90.0

        def gap(ahead: RivalInfo, behind: RivalInfo) -> float | None:
            same_class = ahead.car_class_id == behind.car_class_id
            return compute_live_gap_sec(
                prog_a=self._cars[ahead.car_idx].progress,
                est_a=cars[ahead.car_idx].mTimeIntoLap if same_class else None,
                prog_b=self._cars[behind.car_idx].progress,
                est_b=cars[behind.car_idx].mTimeIntoLap if same_class else None,
                est_lap_sec=cars[behind.car_idx].mEstimatedLapTime if same_class else lap_sec,
            )

        leaders: dict[int, RivalInfo] = {}
        previous: dict[int, RivalInfo] = {}
        for row in rows:
            leader = leaders.setdefault(row.car_class_id, row)
            to_leader, interval = gap(leader, row), gap(previous.get(row.car_class_id, row), row)
            row.gap_to_leader_sec = max(0.0, to_leader) if to_leader is not None else None
            row.interval_sec = max(0.0, interval) if interval is not None else None
            previous[row.car_class_id] = row
            if player_row is not None:
                row.gap_to_player_sec = 0.0 if row.is_player else gap(row, player_row)

    def _relative(self, rows: list[RivalInfo], player: RivalInfo, lap_sec: float) -> list[RivalInfo]:
        """A pista em volta do piloto: quem esta a frente e atras em distancia, e em que volta."""
        own = self._cars[player.car_idx].progress or 0.0
        out: list[RivalInfo] = []
        for row in rows:
            diff = (self._cars[row.car_idx].progress or 0.0) - own
            circular = (row.lap_dist_pct - player.lap_dist_pct + 0.5) % 1.0 - 0.5
            lap_rel = 1 if diff >= 0.75 else -1 if diff <= -0.75 else 0
            out.append(replace(row, gap_to_player_sec=0.0 if row.is_player else circular * lap_sec, lap_rel=lap_rel))
        return sorted(out, key=lambda r: -(r.gap_to_player_sec or 0.0))

    # Carro do piloto

    def _fill_player(self, state: RaceState, info: Any, player: Any, own: Any) -> None:
        row = next(r for r in state.standings if r.is_player)
        dist = row.lap_dist_pct
        in_pit = bool(player.mInPits or player.mInGarageStall)
        in_stall = bool(player.mInGarageStall or (player.mInPits and player.mPitState == 3))
        last, best = conv.positive(player.mLastLapTime), conv.positive(player.mBestLapTime)
        self._car_name = self._cars[row.car_idx].model or self._car_name
        self._load_fuel_history_if_needed()

        state.car_name = self._car_name
        state.player_car_idx = row.car_idx
        state.player_position = row.position
        state.car_est_lap_time_sec = player.mEstimatedLapTime if player.mEstimatedLapTime > 5.0 else None
        state.player_at_wheel = row.driver_name == conv.text(info.mPlayerName) if conv.text(info.mPlayerName) else None
        state.incidents = IncidentState(
            track_surface=conv.track_surface(
                in_garage=bool(player.mInGarageStall),
                in_pits=bool(player.mInPits),
                stopped_in_pit=in_stall,
                path_lateral=player.mPathLateral,
                track_edge=player.mTrackEdge,
            )
        )
        state.timing = TimingState(
            current_lap=row.lap,
            laps_completed=row.laps_completed,
            lap_dist_pct=dist,
            last_lap_time_sec=last,
            best_lap_time_sec=best,
        )
        if own is not None:
            self._fill_from_telemetry(state, info, own)
        # Sem telemetria do proprio carro nao ha nivel de tanque: a volta fica fora da media
        if own is not None:
            self._update_lap_and_fuel_metrics(
                current_lap=row.lap,
                fuel_level_l=own.mFuel,
                last_lap_time=last,
                on_pit_road=in_pit,
                in_pit_stall=in_stall,
                lap_dist_pct=dist,
                session_state=state.session_state,
                raw_flags=state.session_flags,
            )
            self._fill_fuel(state, own)
            dirty = in_pit or state.session_state != 4 or bool(state.session_flags & conv.FLAG_CAUTION)
            state.energy = self._energy.update(row.lap, conv.fraction_to_pct(own.mVirtualEnergy), dist, dirty)
        state.timing.recent_lap_times_sec = list(self._recent_lap_times)
        state.pit = PitState(
            on_pit_road=in_pit,
            in_pit_stall=in_stall,
            stint_laps=self._stint_laps,
            pit_stops_count=int(player.mNumPitstops),
            pit_limiter_on=bool(own.mSpeedLimiterActive) if own is not None else False,
        )
        per_point = info.mTrackLimitsStepsPerPoint or 1
        state.track_limits = TrackLimitsState(
            points=round(own.mTrackLimitsSteps / per_point, 2) if own is not None else 0.0,
            points_per_penalty=round(info.mTrackLimitsStepsPerPenalty / per_point, 2) or None,
            pending_penalties=max(0, int(player.mNumPenalties)),
        )

    def _fill_fuel(self, state: RaceState, own: Any) -> None:
        session_avg = self._compute_filtered_avg_fuel()
        avg = session_avg or self._prior_session_avg_fuel_l
        capacity = own.mFuelCapacity if own.mFuelCapacity > 0.0 else None
        state.fuel = FuelState(
            level_l=own.mFuel,
            level_pct=own.mFuel / capacity if capacity else 0.0,
            avg_per_lap_l=avg,
            last_lap_used_l=self._last_lap_fuel_used,
            laps_remaining=own.mFuel / avg if avg else None,
            max_capacity_l=capacity,
            avg_is_historical=session_avg is None and avg is not None,
        )

    def _fill_from_telemetry(self, state: RaceState, info: Any, own: Any) -> None:
        state.velocity_x, state.velocity_y = conv.body_velocity(own.mLocalVel)
        state.speed_kph = math.hypot(own.mLocalVel.x, own.mLocalVel.y, own.mLocalVel.z) * 3.6
        state.yaw_rad = conv.heading_rad(own.mOri)
        state.gear = int(own.mGear)
        state.rpm = own.mEngineRPM
        if own.mEngineMaxRPM > 1000.0:
            state.rpm_redline, state.rpm_shift = own.mEngineMaxRPM, own.mEngineMaxRPM * 0.93
        state.timing.current_lap_time_sec = max(0.0, own.mElapsedTime - own.mLapStartET)
        if state.timing.best_lap_time_sec is not None and math.isfinite(own.mDeltaBest):
            state.timing.delta_to_best_sec = own.mDeltaBest
        state.incidents.brake_abs_active = bool(own.mABSActive)
        state.inputs = DriverInputState(
            throttle=own.mUnfilteredThrottle,
            brake=own.mUnfilteredBrake,
            clutch=own.mUnfilteredClutch,
            steering_rad=conv.steering_rad(own.mUnfilteredSteering, own.mPhysicalSteeringWheelRange),
        )
        warnings = (0x01 if own.mOverheating else 0) | (0x10 if own.mSpeedLimiterActive else 0)
        has_motor = own.mElectricBoostMotorState != 0
        state.diagnostics = CarDiagnosticsState(
            water_temp_c=conv.positive(own.mEngineWaterTemp),
            oil_temp_c=conv.positive(own.mEngineOilTemp),
            brake_bias_pct=round((1.0 - own.mRearBrakeBias) * 100.0, 1) if 0.0 < own.mRearBrakeBias < 1.0 else None,
            tc_level=float(own.mTC) if own.mTCMax else None,
            tc2_level=float(own.mTCCut) if own.mTCCutMax else None,
            abs_level=float(own.mABS) if own.mABSMax else None,
            ers_battery_pct=conv.fraction_to_pct(own.mBatteryChargeFraction) if has_motor else None,
            engine_warnings=warnings,
            engine_warning_labels=decode_engine_warnings(warnings),
        )
        corners = [_tire(w) for w in own.mWheels]
        state.tires = TiresState(*corners, compound_label=corners[0].compound or "D")
        state.damage = DamageState(
            dents=list(own.mDentSeverity),
            parts_detached=bool(own.mDetached),
            wheels_detached=sum(1 for w in own.mWheels if w.mDetached),
            flat_tires=sum(1 for w in own.mWheels if w.mFlat),
        )

    def _fill_around_player(self, state: RaceState, vehicles: list[Any], player: Any) -> None:
        row = next(r for r in state.standings if r.is_player)
        lap_sec = state.car_est_lap_time_sec or row.best_lap_time_sec or row.last_lap_time_sec or 90.0
        parked = {v.mID for v in vehicles if v.mInGarageStall and not v.mIsPlayer}
        state.relative = self._relative([r for r in state.standings if r.car_idx not in parked], row, lap_sec)
        same_class = [r for r in state.standings if r.car_class_id == row.car_class_id]
        at = row.class_position - 1
        state.rival_ahead = same_class[at - 1] if at > 0 else None
        state.rival_behind = same_class[at + 1] if at + 1 < len(same_class) else None

        others = [v for v in vehicles if not v.mIsPlayer and not v.mInGarageStall]
        if state.is_on_track and not state.pit.on_pit_road:
            state.car_left_right = conv.cars_alongside(
                [conv.offset_from(player.mPos, player.mOri, v.mPos) for v in others if not v.mInPits]
            )
        is_race = state.session_type == "Race"
        if state.session_state < 4:
            self._left_the_grid = False
        elif state.speed_kph >= REJOIN_SLOW_KPH:
            self._left_the_grid = True
        pit_by_id = {r.car_idx: r for r in state.standings}
        state.rejoin_active, state.rejoin_gap_sec, state.rejoin_cars_approaching, state.rejoin_status = compute_rejoin_status(
            player_lap_dist_pct=state.timing.lap_dist_pct,
            player_speed_kph=state.speed_kph,
            player_off_track=state.incidents.track_surface == TrackSurface.OFF_TRACK,
            player_on_pit_road=state.pit.on_pit_road,
            player_in_world=state.is_on_track and not (is_race and state.session_state <= 2),
            other_cars=[(pit_by_id[v.mID].lap_dist_pct, pit_by_id[v.mID].on_pit_road, 1.0) for v in others],
            ref_lap_time_sec=state.timing.last_lap_time_sec or state.timing.best_lap_time_sec or lap_sec,
            slow_on_track_counts=self._left_the_grid or not is_race,
        )

    @staticmethod
    def _weather(info: Any) -> TrackWeatherState:
        wind_kph, wind_deg = conv.wind(info.mWind)
        return TrackWeatherState(
            track_temp_c=info.mTrackTemp,
            air_temp_c=info.mAmbientTemp,
            track_wetness=conv.wetness(info.mAvgPathWetness),
            precipitation_pct=max(0.0, min(1.0, info.mRaining)) * 100.0,
            wind_vel_kph=wind_kph,
            wind_dir_deg=wind_deg,
            track_rubber_state=conv.rubber(info.mTrackGripLevel),
            skies_label=conv.skies(info.mCloudCoverage),
        )


def _lap_fraction(dist_m: float, lap_m: float) -> float:
    """Distancia na volta em fracao; antes da linha (grid, apresentacao) o jogo manda negativo."""
    return (dist_m / lap_m) % 1.0 if lap_m > 0.0 and math.isfinite(dist_m) else 0.0


def _best_lap_gaps(rows: list[RivalInfo]) -> None:
    """Fora de corrida a diferenca e entre melhores voltas, na classe."""
    best: dict[int, float] = {}
    for row in rows:
        if row.best_lap_time_sec is not None:
            best[row.car_class_id] = min(best.get(row.car_class_id, math.inf), row.best_lap_time_sec)
    player = next((r for r in rows if r.is_player), None)
    previous: dict[int, RivalInfo] = {}
    for row in rows:
        if row.best_lap_time_sec is not None:
            row.gap_to_leader_sec = round(row.best_lap_time_sec - best[row.car_class_id], 3)
            if player is not None and player.best_lap_time_sec is not None:
                row.gap_to_player_sec = round(player.best_lap_time_sec - row.best_lap_time_sec, 3)
        if row.is_player:
            row.gap_to_player_sec = 0.0
        before = previous.get(row.car_class_id)
        if before is None:
            row.interval_sec = 0.0
        elif row.gap_to_leader_sec is not None and before.gap_to_leader_sec is not None:
            row.interval_sec = round(max(0.0, row.gap_to_leader_sec - before.gap_to_leader_sec), 3)
        previous[row.car_class_id] = row


def _tire(wheel: Any) -> TireCornerState:
    temps = [t for t in (conv.kelvin_to_c(v) for v in wheel.mTemperature) if t is not None]
    return TireCornerState(
        live_temp_c=round(sum(temps) / len(temps), 1) if temps else None,
        live_wear_pct=conv.fraction_to_pct(wheel.mWear),
        compound=conv.COMPOUNDS.get(wheel.mCompoundType),
    )
