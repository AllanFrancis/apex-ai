"""Contas de volta, consumo e stint do piloto, iguais para todos os jogos (telemetria/consumo-volta-valida)."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
import logging
import statistics

from src.telemetry.state import LAP_START_MAX_PCT

logger = logging.getLogger(__name__)


class LapFuelTracker:
    """Parte comum dos leitores reais. Quem herda preenche carro, pista e ambiente antes de pedir o historico."""

    _car_name: str
    _track_name: str
    _session_environment: str
    fuel_history_lookup: Callable[[str, str, str], float | None] | None

    def _init_lap_tracking(self, fuel_avg_window_laps: int) -> None:
        self._fuel_avg_window_laps = max(1, fuel_avg_window_laps)
        self._left_pit_road_this_session: bool = False
        self._last_lap_seen: int = -1
        self._last_player_dist_pct: float = 0.0
        self._lap_start_fuel_l: float | None = None
        self._lap_fuel_history: deque[float] = deque(maxlen=self._fuel_avg_window_laps)
        self._prior_session_avg_fuel_l: float | None = None
        self._fuel_history_key: tuple[str, str, str] | None = None
        self._current_lap_dirty_fuel: bool = False
        self._last_lap_fuel_used: float | None = None
        self._last_recorded_lap_time: float | None = None
        self._recent_lap_times: deque[float] = deque(maxlen=10)
        self._stint_laps: int = 0
        self._pit_stops_count: int = 0
        self._was_on_pit_road: bool = False
        self._was_in_pit_stall: bool = False

    def _reset_lap_tracking(self) -> None:
        self._left_pit_road_this_session = False
        self._last_lap_seen = -1
        self._last_player_dist_pct = 0.0
        self._lap_start_fuel_l = None
        self._lap_fuel_history.clear()
        self._prior_session_avg_fuel_l = None
        self._fuel_history_key = None
        self._current_lap_dirty_fuel = False
        self._last_lap_fuel_used = None
        self._last_recorded_lap_time = None
        self._recent_lap_times.clear()
        self._stint_laps = 0
        self._pit_stops_count = 0
        self._was_on_pit_road = False
        self._was_in_pit_stall = False

    def _load_fuel_history_if_needed(self) -> None:
        """Usa o consumo salvo de sessoes anteriores ate existir uma volta valida nesta (uma leitura por carro/pista)."""
        key = (self._car_name, self._track_name, self._session_environment)
        if self.fuel_history_lookup is None or "Unknown" in key[:2] or key == self._fuel_history_key:
            return
        self._fuel_history_key = key
        if self._prior_session_avg_fuel_l is not None:
            return
        try:
            self._prior_session_avg_fuel_l = self.fuel_history_lookup(*key)
        except Exception:
            logger.warning("Falha ao ler o consumo medio salvo.", exc_info=True)

    def _compute_filtered_avg_fuel(self) -> float | None:
        if not self._lap_fuel_history:
            return None
        vals = list(self._lap_fuel_history)
        if len(vals) >= 3:
            med = float(statistics.median(vals))
            clean = [v for v in vals if v >= med * 0.72]
            return (sum(clean) / len(clean)) if clean else med
        return sum(vals) / len(vals)

    def _update_lap_and_fuel_metrics(
        self,
        current_lap: int,
        fuel_level_l: float,
        last_lap_time: float | None,
        on_pit_road: bool,
        in_pit_stall: bool,
        lap_dist_pct: float = 0.0,
        session_state: int | None = None,
        raw_flags: int = 0,
    ) -> None:
        if not on_pit_road and not in_pit_stall:
            self._left_pit_road_this_session = True
        if in_pit_stall and not self._was_in_pit_stall:
            if self._left_pit_road_this_session:
                self._pit_stops_count += 1
            self._stint_laps = 0
            self._lap_start_fuel_l = fuel_level_l
            self._current_lap_dirty_fuel = True

        dirty_tick = bool(
            session_state in (2, 3, 5, 6)
            or on_pit_road
            or in_pit_stall
            or (raw_flags & (0x00004000 | 0x00008000))
        )
        if dirty_tick:
            self._current_lap_dirty_fuel = True

        # No iRacing, LapLastLapTime pode atualizar 1-2 ticks apos o incremento de Lap
        if (
            last_lap_time is not None
            and last_lap_time > 5.0
            and (
                self._last_recorded_lap_time is None
                or abs(last_lap_time - self._last_recorded_lap_time) > 0.001
            )
        ):
            self._last_recorded_lap_time = last_lap_time
            self._recent_lap_times.append(last_lap_time)

        wrapped_finish = (
            self._last_lap_seen != -1
            and current_lap == self._last_lap_seen
            and self._last_player_dist_pct > 0.85
            and 0.0 <= lap_dist_pct < 0.15
        )

        # App aberto ou sessao trocada no meio da volta: o que falta dela nao e uma volta inteira
        partial_lap = not 0.0 <= lap_dist_pct <= LAP_START_MAX_PCT
        if self._last_lap_seen == -1:
            self._last_lap_seen = current_lap
            self._lap_start_fuel_l = fuel_level_l
            self._current_lap_dirty_fuel = dirty_tick or partial_lap
        elif current_lap > self._last_lap_seen or wrapped_finish:
            if (
                self._lap_start_fuel_l is not None
                and not self._was_on_pit_road
                and not on_pit_road
                and not self._current_lap_dirty_fuel
            ):
                used = self._lap_start_fuel_l - fuel_level_l
                if 0.05 < used < 25.0:
                    self._last_lap_fuel_used = used
                    self._lap_fuel_history.append(used)

            self._stint_laps += 1
            self._last_lap_seen = current_lap
            self._lap_start_fuel_l = fuel_level_l
            self._current_lap_dirty_fuel = dirty_tick
        elif current_lap < self._last_lap_seen:
            self._last_lap_seen = current_lap
            self._lap_start_fuel_l = fuel_level_l
            self._stint_laps = 0
            self._current_lap_dirty_fuel = dirty_tick or partial_lap

        self._last_player_dist_pct = lap_dist_pct
        self._was_on_pit_road = on_pit_road
        self._was_in_pit_stall = in_pit_stall
