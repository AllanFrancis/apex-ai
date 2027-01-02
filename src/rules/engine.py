from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
import time

from src.audio.alerts import AlertPriority, FIXED_ALERTS, PHRASE_BOOK
from src.audio.player import AudioPlayer
from src.rules.alert_catalog import DEFAULT_CHATTER, chatter_speaks, normalize_chatter, rule_exists
from src.telemetry.game import IRACING
from src.telemetry.state import (
    RaceState,
    TrackLimitsState,
    TrackSurface,
    TrackWetness,
    display_range,
    fuel_lasts_to_finish,
    range_lasts_to_finish,
)


DEFAULT_ENABLED_RULES: dict[str, bool] = {
    "fuel_low": True,
    "fuel_critical": True,
    "energy_low": True,
    "energy_critical": True,
    "best_lap": False,
    "incident_warning": True,
    "incident_near_limit": True,
    "rain_starting": True,
    "track_wet": True,
    "track_drying": True,
    "rival_ahead_pit": True,
    "rival_behind_pit": False,
    "abs_heavy": True,
    "yellow_flag": True,
    "blue_flag": True,
    "white_flag": False,
    "black_flag": True,
    "full_course_yellow": True,
    "penalty_pending": True,
    "track_limits": True,
    "pit_limiter_off": True,
    "corner_coaching": True,
    "rejoin_voice": True,
}


_YELLOW_FLAGS = {"yellow", "yellow_waving", "caution", "caution_waving"}
_CAUTION_FLAGS = {"caution", "caution_waving"}
_REFUEL_MIN_L = 0.5
_RECHARGE_MIN_PCT = 2.0
_LIMITER_MIN_KPH = 10.0  # no jogo que nao informa o limite do box
_TRACK_LIMITS_MARGIN = 1.0  # pontos que faltam para a punicao
# Etapa da amarela geral -> (fala, texto da Direcao de Prova). Etapa fora daqui nao tem fala propria
_FCY_STAGES = {
    "pits_closed": ("fcy_pits_closed", "Amarela geral: box fechado"),
    "pits_open": ("fcy_pits_open", "Amarela geral: box aberto"),
    "last_lap": ("fcy_last_lap", "Amarela geral: última volta"),
    "resume": ("fcy_resume", "Fim da amarela geral"),
}
_LAP_WORDS = ("zero", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez")


def _arrival(gap_sec: float | None) -> str:
    """Lacuna {chegada} das frases do Rejoin: "em 2.3 segundos" ou, sem a medida, "perto"."""
    return f"em {gap_sec:.1f} segundos" if gap_sec is not None else "perto"


def low_fuel_laps(laps_remaining: float) -> str:
    """Autonomia arredondada para cima, por extenso: a lacuna {voltas} das versoes de combustivel baixo."""
    laps = max(1, math.ceil(laps_remaining))
    amount = _LAP_WORDS[laps] if laps < len(_LAP_WORDS) else str(laps)
    return f"{amount} {'volta' if laps == 1 else 'voltas'}"


@dataclass(slots=True)
class RulesConfig:
    low_fuel_laps_warning: float = 3.0
    low_fuel_laps_critical: float = 1.5
    low_energy_laps_warning: float = 3.0
    low_energy_laps_critical: float = 1.5
    incident_warning_delta: int = 1
    incident_near_limit_margin: int = 3
    abs_window_ticks: int = 20
    abs_trigger_ratio: float = 0.35
    enabled_rules: dict[str, bool] = field(default_factory=lambda: dict(DEFAULT_ENABLED_RULES))


@dataclass(frozen=True, slots=True)
class RuleEvent:
    alert_id: str
    priority: AlertPriority
    reason: str
    timestamp_sec: float


@dataclass(frozen=True, slots=True)
class StintEstimate:
    """Desgaste dos pneus: estimativa indireta ou, no jogo que o informa na pista, a medida da roda mais gasta."""

    stint_laps: int
    pace_drop_sec: float | None
    track_temp_c: float
    wear_level: str  # "baixo" | "moderado" | "alto"
    estimated_wear_pct: int = 100
    measured: bool = False


class RulesEngine:
    """Motor deterministico local latencia zero e custo zero de API."""

    def __init__(
        self,
        config: RulesConfig | None = None,
        audio_player: AudioPlayer | None = None,
    ) -> None:
        self.config = config or RulesConfig()
        self._audio = audio_player
        self.chatter = DEFAULT_CHATTER  # alertas/nivel-de-falacao

        self._initialized = False
        self._last_best_lap: float | None = None
        self._last_incidents: int = 0
        self._last_wetness: TrackWetness = TrackWetness.UNKNOWN
        self._was_wet: bool = False
        self._rain_starting_fired: bool = False
        self._last_precip_pct: float = 0.0
        self._last_rival_ahead_in_pit: bool = False
        self._last_rival_behind_in_pit: bool = False
        self._cars_in_pit: set[int] = set()
        self._fuel_low_fired: bool = False
        self._fuel_critical_fired: bool = False
        self._lowest_fuel_l: float | None = None
        self._yellow_unspoken: bool = False
        self._last_flags: set[str] = set()
        self._abs_samples: deque[bool] = deque(maxlen=self.config.abs_window_ticks)
        self._last_rejoin_status: str = "inactive"
        self._rejoin_active_since: float | None = None
        self._pit_limiter_warned: bool = False
        self._game = IRACING
        self._lowest_energy_pct: float | None = None
        self._last_fcy: str = "none"
        self._last_limit_points: float | None = None  # None: a proxima leitura no carro so serve de base
        self._last_penalties: int = 0
        self._range_fired_by: str = "fuel"  # quem disparou o aviso de autonomia: e a autonomia dele que o rearma

    def set_rule_enabled(self, rule_id: str, enabled: bool) -> None:
        self.config.enabled_rules[rule_id] = bool(enabled)

    def is_rule_enabled(self, rule_id: str) -> bool:
        """Ligada nas configuracoes e existente no jogo da ultima leitura (alertas/cada-aviso-no-seu-jogo)."""
        return rule_exists(rule_id, self._game) and bool(self.config.enabled_rules.get(rule_id, True))

    def set_chatter(self, level: object) -> str:
        self.chatter = normalize_chatter(level)
        return self.chatter

    def speaks(self, priority: AlertPriority) -> bool:
        """alertas/nivel-de-falacao: o nivel escolhido deixa falar um aviso desta prioridade?"""
        return chatter_speaks(self.chatter, priority)

    def reset(self) -> None:
        self._initialized = False
        self._last_best_lap = None
        self._last_incidents = 0
        self._last_wetness = TrackWetness.UNKNOWN
        self._was_wet = False
        self._rain_starting_fired = False
        self._last_precip_pct = 0.0
        self._last_rival_ahead_in_pit = False
        self._last_rival_behind_in_pit = False
        self._cars_in_pit.clear()
        self._fuel_low_fired = False
        self._fuel_critical_fired = False
        self._lowest_fuel_l = None
        self._yellow_unspoken = False
        self._last_flags.clear()
        self._abs_samples.clear()
        self._last_rejoin_status = "inactive"
        self._rejoin_active_since = None
        self._pit_limiter_warned = False
        self._lowest_energy_pct = None
        self._last_fcy = "none"
        self._last_limit_points = None
        self._last_penalties = 0
        self._range_fired_by = "fuel"

    def _emit(
        self,
        events: list[RuleEvent],
        alert_id: str,
        reason: str,
        fields: dict[str, str] | None = None,
        rule_id: str | None = None,
    ) -> None:
        """`rule_id`: a chave de liga/desliga, quando varias falas dividem a mesma."""
        if not self.is_rule_enabled(rule_id or alert_id):
            return
        alert = FIXED_ALERTS[alert_id]
        ev = RuleEvent(
            alert_id=alert_id,
            priority=alert.priority,
            reason=reason,
            timestamp_sec=time.time(),
        )
        events.append(ev)
        # O nivel de falacao so cala a voz: o evento segue para a Direcao de Prova. O estado ja foi
        # acompanhado por quem chamou, e subir o nivel depois nao traz a fala de volta
        # (armadilha regra-desligada-gasta-o-disparo).
        if self._audio is not None and self.speaks(alert.priority):
            self._audio.enqueue_alert(alert_id, fields=fields)

    def _say_rejoin(self, key: str, priority: AlertPriority, cooldown_sec: float, **fields: str) -> None:
        if self._audio is None:
            return
        audio = self._audio
        PHRASE_BOOK.say(
            key,
            lambda text: audio.enqueue_tts(text, key=key, priority=priority, cooldown_sec=cooldown_sec, category="rejoin"),
            **fields,
        )

    def evaluate(self, state: RaceState) -> list[RuleEvent]:
        """Avalia um RaceState e dispara alertas deterministicos aplicaveis."""
        if not state.connected:
            return []

        self._game = state.game
        events: list[RuleEvent] = []
        limits = state.track_limits or TrackLimitsState()

        if not self._initialized:
            self._initialized = True
            self._last_best_lap = state.timing.best_lap_time_sec
            self._last_incidents = state.incidents.my_incident_count
            self._last_wetness = state.weather.track_wetness
            self._was_wet = state.weather.track_wetness >= TrackWetness.LIGHTLY_WET
            self._last_precip_pct = state.weather.precipitation_pct
            self._last_rival_ahead_in_pit = bool(state.rival_ahead and state.rival_ahead.on_pit_road)
            self._last_rival_behind_in_pit = bool(state.rival_behind and state.rival_behind.on_pit_road)
            self._cars_in_pit = {r.car_idx for r in state.rivals if r.on_pit_road}
            if state.rival_ahead and state.rival_ahead.on_pit_road:
                self._cars_in_pit.add(state.rival_ahead.car_idx)
            if state.rival_behind and state.rival_behind.on_pit_road:
                self._cars_in_pit.add(state.rival_behind.car_idx)
            self._last_flags = set(state.active_flags)
            self._last_fcy = state.fcy or "none"
            self._last_limit_points = limits.points if state.is_on_track else None
            self._last_penalties = limits.pending_penalties
            return events

        cur_flags = set(state.active_flags)
        if state.race_finished or state.session_state == 6 or "checkered" in cur_flags:
            self._last_flags = cur_flags
            self._last_incidents = state.incidents.my_incident_count
            self._last_fcy = state.fcy or "none"
            self._last_limit_points, self._last_penalties = limits.points, limits.pending_penalties
            self._rejoin_active_since = None
            self._last_rejoin_status = "inactive"
            return []

        on_track = state.is_on_track and state.incidents.track_surface == TrackSurface.ON_TRACK and not state.pit.on_pit_road
        is_driving = state.is_on_track and not state.pit.on_pit_road and state.speed_kph >= 25.0
        is_race_session = state.session_type.strip().lower() == "race"

        if on_track:
            self._check_fuel(state, events)

        best = state.timing.best_lap_time_sec
        if best is not None and best > 0:
            if self._last_best_lap is not None and best < (self._last_best_lap - 0.005):
                self._emit(events, "best_lap", f"Nova melhor volta: {best:.3f}s")
            self._last_best_lap = best

        inc = state.incidents.my_incident_count
        if state.is_on_track and inc >= self._last_incidents + self.config.incident_warning_delta:
            limit = state.incidents.incident_limit
            near_limit = limit is not None and (limit - inc) <= self.config.incident_near_limit_margin
            if near_limit and self.is_rule_enabled("incident_near_limit"):
                self._emit(events, "incident_near_limit", f"Incidentes: {inc}/{limit}x")
            else:
                self._emit(events, "incident_warning", f"Incidentes subiram para {inc}x")
        self._last_incidents = inc

        stage = state.fcy or "none"
        if state.is_on_track:
            if stage == "none" and state.session_state < 4:
                self._last_fcy = stage  # corrida reiniciada no meio da amarela: nao e a retomada
            self._check_full_course_yellow(stage, events)
            self._check_track_limits(limits, events)
        else:
            self._last_limit_points = None
            if stage == "none":
                self._last_fcy = stage  # a verde veio sem o piloto no carro: na volta, ja e passado

        wetness = state.weather.track_wetness
        precip = state.weather.precipitation_pct
        if not self._rain_starting_fired and (
            (
                self._last_wetness in (TrackWetness.DRY, TrackWetness.MOSTLY_DRY, TrackWetness.UNKNOWN)
                and wetness == TrackWetness.VERY_LIGHTLY_WET
            )
            or (self._last_precip_pct < 5.0 <= precip)
        ):
            self._rain_starting_fired = True
            self._emit(events, "rain_starting", f"Chuva iniciando ({precip:.0f}%, {wetness.label_pt})")

        if not self._was_wet and wetness >= TrackWetness.LIGHTLY_WET:
            self._was_wet = True
            self._emit(events, "track_wet", f"Pista molhada ({wetness.label_pt})")
        elif self._was_wet and wetness in (TrackWetness.DRY, TrackWetness.MOSTLY_DRY):
            self._was_wet = False
            self._rain_starting_fired = False
            self._emit(events, "track_drying", f"Pista secando ({wetness.label_pt})")

        self._last_wetness = wetness
        self._last_precip_pct = precip

        cur_cars_in_pit = {r.car_idx for r in state.rivals if r.on_pit_road}
        if state.rival_ahead and state.rival_ahead.on_pit_road:
            cur_cars_in_pit.add(state.rival_ahead.car_idx)
        if state.rival_behind and state.rival_behind.on_pit_road:
            cur_cars_in_pit.add(state.rival_behind.car_idx)
        newly_in_pit = cur_cars_in_pit - self._cars_in_pit

        ahead_in_pit = bool(state.rival_ahead and state.rival_ahead.on_pit_road)
        if (
            is_driving
            and is_race_session
            and state.rival_ahead is not None
            and ahead_in_pit
            and state.rival_ahead.car_idx in newly_in_pit
        ):
            self._emit(events, "rival_ahead_pit", f"Rival P{state.rival_ahead.position} entrou nos boxes")
        self._last_rival_ahead_in_pit = ahead_in_pit

        behind_in_pit = bool(state.rival_behind and state.rival_behind.on_pit_road)
        if (
            is_driving
            and is_race_session
            and state.rival_behind is not None
            and behind_in_pit
            and state.rival_behind.car_idx in newly_in_pit
        ):
            self._emit(events, "rival_behind_pit", f"Rival P{state.rival_behind.position} entrou nos boxes")
        self._last_rival_behind_in_pit = behind_in_pit
        self._cars_in_pit = cur_cars_in_pit

        new_flags = cur_flags - self._last_flags
        blue_gate_open = not is_race_session or state.timing.laps_completed >= 1
        # A geral tem aviso proprio no jogo que a informa; com ele desligado, ela conta como amarela comum
        yellows = _YELLOW_FLAGS - _CAUTION_FLAGS if self.is_rule_enabled("full_course_yellow") else _YELLOW_FLAGS
        new_yellow = bool(new_flags & yellows)
        if not cur_flags & yellows:
            self._yellow_unspoken = False
        elif new_yellow and (state.pit.on_pit_road or not state.is_on_track):
            self._yellow_unspoken = True
        if is_driving:
            if new_yellow or self._yellow_unspoken:
                self._yellow_unspoken = False
                self._emit(events, "yellow_flag", "Bandeira amarela na pista")
            if "blue" in new_flags and blue_gate_open:
                self._emit(events, "blue_flag", "Bandeira azul ativa")
            if "white" in new_flags:
                self._emit(events, "white_flag", "Bandeira branca (ultima volta)")
        if state.is_on_track and "black" in new_flags:
            self._emit(events, "black_flag", "Bandeira preta recebida")
        committed_flags = set(cur_flags)
        if not blue_gate_open:
            committed_flags.discard("blue")
        self._last_flags = committed_flags

        self._check_pit_limiter(state, events)

        if on_track:
            self._abs_samples.append(state.incidents.brake_abs_active)
            if len(self._abs_samples) == self.config.abs_window_ticks:
                ratio = sum(self._abs_samples) / len(self._abs_samples)
                if ratio >= self.config.abs_trigger_ratio:
                    self._emit(events, "abs_heavy", f"ABS ativo em {ratio * 100:.0f}% dos ultimos ticks")
                    self._abs_samples.clear()

        # Silencia Rejoin por voz apos bandeira quadriculada e exige off-track sustentado (>=0.7s) ou baixa velocidade (<65 km/h)
        is_post_finish = "checkered" in cur_flags
        now_mono = time.monotonic()
        if state.is_on_track and state.rejoin_active and not is_post_finish:
            if self._rejoin_active_since is None:
                self._rejoin_active_since = now_mono
            sustained = (
                self._last_rejoin_status != "inactive"
                or (now_mono - self._rejoin_active_since) >= 0.7
                or state.speed_kph < 65.0
            )
            cur_rejoin = state.rejoin_status if sustained else "inactive"
        else:
            self._rejoin_active_since = None
            cur_rejoin = "inactive"

        if cur_rejoin != self._last_rejoin_status:
            if self.is_rule_enabled("rejoin_voice") and cur_rejoin != "inactive":
                if cur_rejoin == "hold":
                    arrival = _arrival(state.rejoin_gap_sec)
                    events.append(RuleEvent("rejoin_hold", AlertPriority.CRITICAL, f"REJOIN HOLD · tráfego {arrival}", time.time()))
                    self._say_rejoin("rejoin_hold", AlertPriority.CRITICAL, 5.0, chegada=arrival)
                elif cur_rejoin == "caution" and self._last_rejoin_status == "inactive":
                    arrival = _arrival(state.rejoin_gap_sec)
                    events.append(RuleEvent("rejoin_caution", AlertPriority.HIGH, f"REJOIN CAUTION · carro {arrival}", time.time()))
                    self._say_rejoin("rejoin_caution", AlertPriority.HIGH, 6.0, chegada=arrival)
                elif cur_rejoin == "clear" and self._last_rejoin_status in ("hold", "caution"):
                    events.append(RuleEvent("rejoin_clear", AlertPriority.HIGH, "REJOIN CLEAR · pista livre para retorno", time.time()))
                    self._say_rejoin("rejoin_clear", AlertPriority.HIGH, 5.0)
            self._last_rejoin_status = cur_rejoin

        return events

    def _check_full_course_yellow(self, stage: str, events: list[RuleEvent]) -> None:
        """alertas/amarela-geral: uma fala por etapa; quem some sem passar por `resume` tambem anuncia a verde."""
        before = self._last_fcy
        # Corrida parada nao e etapa da amarela; e a fase do jogo pode sair da amarela depois da etapa de retomada
        if stage == before or stage == "race_halt" or (before == "resume" and stage == "active"):
            return
        self._last_fcy = stage
        was_green = before in ("none", "resume")
        if was_green and stage in ("none", "resume"):
            return
        if was_green:
            self._emit(events, "full_course_yellow", "Amarela geral na pista")
        known = _FCY_STAGES.get("resume" if stage == "none" else stage)
        if known is not None and known[0] != "full_course_yellow":
            self._emit(events, known[0], known[1], rule_id="full_course_yellow")

    def _check_track_limits(self, limits: TrackLimitsState, events: list[RuleEvent]) -> None:
        """alertas/limites-de-pista-e-punicao"""
        before, self._last_limit_points = self._last_limit_points, limits.points
        total = limits.points_per_penalty
        new_penalty, self._last_penalties = limits.pending_penalties > self._last_penalties, limits.pending_penalties
        rose = before is not None and limits.points > before
        if rose and not new_penalty and total is not None and total - limits.points <= _TRACK_LIMITS_MARGIN:
            self._emit(events, "track_limits", f"Limites de pista: {limits.points:g} de {total:g} pontos")
        if new_penalty:
            self._emit(events, "penalty_pending", f"Punição a cumprir ({limits.pending_penalties})")

    def _check_pit_limiter(self, state: RaceState, events: list[RuleEvent]) -> None:
        """Alerta critico se andar no pit road acima do limite sem limitador ligado."""
        if not state.supports("pit.speed_limit"):
            self._check_limiter_without_limit(state, events)
            return
        pit_limit = state.pit.pit_speed_limit_kph
        if (
            state.is_on_track
            and state.pit.on_pit_road
            and not state.pit.in_pit_stall
            and pit_limit is not None
            and pit_limit > 0
            and not state.pit.pit_limiter_on
            and state.speed_kph > (pit_limit + 2.0)
        ):
            if not self._pit_limiter_warned:
                self._pit_limiter_warned = True
                self._emit(
                    events,
                    "pit_limiter_off",
                    f"Acima do limite no pit ({state.speed_kph:.0f}/{pit_limit:.0f} km/h) sem limitador",
                )
        elif not state.pit.on_pit_road or state.pit.pit_limiter_on or state.pit.in_pit_stall:
            self._pit_limiter_warned = False

    def _check_limiter_without_limit(self, state: RaceState, events: list[RuleEvent]) -> None:
        """O jogo nao diz o limite: avisa o limitador desligado. Quem ja o ligou nesta passagem o desliga na saida."""
        pit = state.pit
        if not pit.on_pit_road or pit.in_pit_stall:
            self._pit_limiter_warned = False
        elif pit.pit_limiter_on:
            self._pit_limiter_warned = True
        elif state.is_on_track and not self._pit_limiter_warned and state.speed_kph >= _LIMITER_MIN_KPH:
            self._pit_limiter_warned = True
            self._emit(events, "pit_limiter_off", "No pit lane sem o limitador ligado")

    def _check_fuel(self, state: RaceState, events: list[RuleEvent]) -> None:
        """Autonomia do que acaba primeiro: combustivel ou, no carro que a usa, energia virtual."""
        cfg = self.config
        fired_laps, fired_warning = state.fuel.laps_remaining, cfg.low_fuel_laps_warning
        if self._range_fired_by == "energy" and state.energy is not None:
            fired_laps, fired_warning = state.energy.laps_remaining, cfg.low_energy_laps_warning
        if self._refilled(state) or (fired_laps is not None and fired_laps > fired_warning + 1.0):
            self._fuel_low_fired = self._fuel_critical_fired = False

        laps_rem, limit = display_range(state)
        if limit == "energy" and (self.is_rule_enabled("energy_low") or self.is_rule_enabled("energy_critical")):
            low_id, critical_id, name = "energy_low", "energy_critical", "Energia virtual"
            warning, critical = cfg.low_energy_laps_warning, cfg.low_energy_laps_critical
            lasts = range_lasts_to_finish
        else:
            laps_rem = state.fuel.laps_remaining
            low_id, critical_id, name = "fuel_low", "fuel_critical", "Autonomia"
            warning, critical = cfg.low_fuel_laps_warning, cfg.low_fuel_laps_critical
            lasts = fuel_lasts_to_finish
        if laps_rem is None or laps_rem > warning:
            return
        if lasts(state):
            return  # Chega a bandeirada: nao arma o alerta, que ainda dispara se a conta mudar

        if laps_rem <= critical and self.is_rule_enabled(critical_id):
            if not self._fuel_critical_fired:
                self._fuel_critical_fired = self._fuel_low_fired = True
                self._range_fired_by = low_id.removesuffix("_low")
                self._emit(events, critical_id, f"{name} critica: {laps_rem:.2f} voltas")
        elif not self._fuel_low_fired:
            self._fuel_low_fired = True
            self._range_fired_by = low_id.removesuffix("_low")
            self._emit(events, low_id, f"{name} baixa: {laps_rem:.2f} voltas", {"voltas": low_fuel_laps(laps_rem)})

    def _refilled(self, state: RaceState) -> bool:
        """O tanque ou a energia subiu desde o ponto mais baixo? Guarda o novo ponto mais baixo de cada um."""
        level, lowest = state.fuel.level_l, self._lowest_fuel_l
        refueled = lowest is not None and level > lowest + _REFUEL_MIN_L
        self._lowest_fuel_l = level if lowest is None or refueled else min(lowest, level)
        if state.energy is None:
            self._lowest_energy_pct = None
            return refueled
        pct, lowest = state.energy.level_pct, self._lowest_energy_pct
        recharged = lowest is not None and pct > lowest + _RECHARGE_MIN_PCT
        self._lowest_energy_pct = pct if lowest is None or recharged else min(lowest, pct)
        return refueled or recharged

    @staticmethod
    def estimate_stint_status(state: RaceState) -> StintEstimate:
        """Desgaste medido na pista ou, sem ele, estimado por voltas no stint, queda de ritmo e temperatura."""
        pace_drop: float | None = None
        best = state.timing.best_lap_time_sec
        recent = state.timing.recent_lap_times_sec
        if best and best > 0 and recent:
            clean_recent = [t for t in recent if best * 0.98 <= t <= best * 1.07]
            if len(clean_recent) >= 2:
                tail = clean_recent[-3:]
                pace_drop = round(max(0.0, (sum(tail) / len(tail)) - best), 3)

        stint_laps = state.pit.stint_laps
        temp = state.weather.track_temp_c

        corners = (state.tires.fl, state.tires.fr, state.tires.rl, state.tires.rr)
        live = [float(t.live_wear_pct) for t in corners if t.live_wear_pct is not None]
        if state.supports("live_tires") and live:
            worst = min(live)
            return StintEstimate(
                stint_laps=stint_laps,
                pace_drop_sec=pace_drop,
                track_temp_c=temp,
                wear_level="alto" if worst < 40.0 else "moderado" if worst < 70.0 else "baixo",
                estimated_wear_pct=int(round(worst)),
                measured=True,
            )

        score = stint_laps
        if temp >= 38.0:
            score += 4
        if pace_drop is not None and pace_drop >= 0.8:
            score += 6

        if score >= 18:
            wear = "alto"
        elif score >= 10:
            wear = "moderado"
        else:
            wear = "baixo"

        is_wet_tire = (state.tires.compound_label or "D").upper() == "W"
        if is_wet_tire and state.weather.track_wetness <= TrackWetness.MOSTLY_DRY:
            rate = 4.2
        elif is_wet_tire:
            rate = 1.9
        elif temp >= 38.0:
            rate = 3.4
        elif temp >= 28.0:
            rate = 2.6
        else:
            rate = 2.1

        pace_pen = min(22.0, max(0.0, (pace_drop - 0.25) * 14.0)) if pace_drop is not None else 0.0
        pit_wears = [
            float(t.last_pit_wear_pct)
            for t in corners
            if t.last_pit_wear_pct is not None
        ]
        if stint_laps <= 0:
            est_pct = int(round(min(pit_wears))) if pit_wears else 100
        else:
            est_pct = max(15, min(100, int(round(100.0 - stint_laps * rate - pace_pen))))
            if pit_wears and min(pit_wears) < est_pct and stint_laps <= 1:
                est_pct = min(est_pct, int(round(min(pit_wears))))

        return StintEstimate(
            stint_laps=stint_laps,
            pace_drop_sec=pace_drop,
            track_temp_c=temp,
            wear_level=wear,
            estimated_wear_pct=est_pct,
        )
