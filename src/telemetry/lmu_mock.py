"""Modo simulado do Le Mans Ultimate: a mesma corrida do simulador interno, com o que so o LMU tem."""

from __future__ import annotations

from dataclasses import replace

from src.telemetry.game import LMU
from src.telemetry.lmu_convert import FLAG_CAUTION, car_class
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import (
    DamageState,
    EnergyState,
    IncidentState,
    PitState,
    RaceState,
    RivalInfo,
    TireCornerState,
    TiresState,
    TrackLimitsState,
    decode_session_flags,
)

ENERGY_PER_LAP_PCT = 8.4
_FCY_LAP = 3
_SWAP_LAP = 2
_PENALTY_LAP = 10  # os pontos de limite de pista sobem ate 4 de 5 e viram punicao
_SWAP_CAR = 3  # o rival logo a frente

# car_idx -> (classe, carro)
_FIELD = {
    1: ("Hypercar", "Ferrari 499P"),
    2: ("Hypercar", "Toyota GR010 Hybrid"),
    3: ("LMP2", "Oreca 07"),
    5: ("LMGT3", "BMW M4 GT3"),
    6: ("LMGT3", "Mercedes-AMG GT3"),
    7: ("LMGT3", "Ford Mustang GT3"),
    8: ("LMGT3", "Corvette Z06 GT3.R"),
    9: ("LMGT3", "Aston Martin Vantage GT3"),
    10: ("LMGT3", "Ferrari 296 GT3"),
    11: ("LMGT3", "Lexus RC F GT3"),
    12: ("LMGT3", "McLaren 720S GT3 Evo"),
}


class LMUMockClient(MockTelemetryClient):
    game = LMU

    def __init__(
        self,
        base_lap_time_sec: float = 238.0,
        speed_multiplier: float = 6.0,
        initial_fuel_l: float = 42.0,
        fuel_per_lap_l: float = 6.4,
        seed: int | None = 42,
    ) -> None:
        super().__init__(
            track_name="Circuit de la Sarthe",
            car_name="Porsche 911 GT3 R LMGT3",
            base_lap_time_sec=base_lap_time_sec,
            speed_multiplier=speed_multiplier,
            initial_fuel_l=initial_fuel_l,
            fuel_per_lap_l=fuel_per_lap_l,
            seed=seed,
        )

    def read_state(self) -> RaceState:
        state = super().read_state()
        state.game = LMU
        self._drop_what_lmu_lacks(state)
        self._set_field(state)
        self._set_own_data(state)
        return state

    @staticmethod
    def _drop_what_lmu_lacks(state: RaceState) -> None:
        state.sof, state.player_irating, state.player_irating_delta = 0, None, None
        state.player_license_str = state.player_country_code = ""
        state.incidents = IncidentState(
            track_surface=state.incidents.track_surface, brake_abs_active=state.incidents.brake_abs_active
        )
        state.pit = PitState(stint_laps=state.pit.stint_laps, pit_stops_count=state.pit.pit_stops_count)
        state.timing.delta_to_optimal_sec = None

    def _set_field(self, state: RaceState) -> None:
        """Poe cada carro na classe dele e refaz posicao, diferencas e vizinhos por classe."""
        count: dict[int, int] = {}
        leaders: dict[int, RivalInfo] = {}
        previous: dict[int, RivalInfo] = {}
        rows: dict[int, RivalInfo] = {}
        for old in state.standings:
            klass = car_class(_FIELD[old.car_idx][0] if old.car_idx in _FIELD else "LMGT3")
            row = replace(
                old,
                car_class_id=klass.id,
                car_class_name=klass.name,
                car_class_color=klass.color,
                car_screen_name=_FIELD[old.car_idx][1] if old.car_idx in _FIELD else self._car_name,
                irating=None,
                irating_delta=None,
                country_code="",
                license_letter="",
                license_str="",
                is_towing=False,
                has_meatball=False,
            )
            if row.car_idx == _SWAP_CAR and self._current_lap >= _SWAP_LAP:
                row.driver_name, row.driver_swaps = "Marco Bianchi", 1
            count[klass.id] = row.class_position = count.get(klass.id, 0) + 1
            leader, before = leaders.setdefault(klass.id, row), previous.get(klass.id, row)
            row.interval_sec = (before.gap_to_player_sec or 0.0) - (row.gap_to_player_sec or 0.0)
            row.gap_to_leader_sec = (leader.gap_to_player_sec or 0.0) - (row.gap_to_player_sec or 0.0)
            previous[klass.id] = rows[row.car_idx] = row
        state.standings = list(rows.values())
        state.rivals = [r for r in state.standings if not r.is_player]
        state.relative = [replace(rows[r.car_idx], lap_rel=r.lap_rel) for r in state.relative]
        own = next(r for r in state.standings if r.is_player)
        same = [r for r in state.standings if r.car_class_id == own.car_class_id]
        at = same.index(own)
        state.rival_ahead = same[at - 1] if at > 0 else None
        state.rival_behind = same[at + 1] if at + 1 < len(same) else None

    def _set_own_data(self, state: RaceState) -> None:
        stint_progress = max(0, self._stint_laps - 1) + self._lap_dist_pct
        level = max(0.0, 100.0 - stint_progress * ENERGY_PER_LAP_PCT)
        state.energy = EnergyState(round(level, 2), ENERGY_PER_LAP_PCT, round(level / ENERGY_PER_LAP_PCT, 2))
        front = "W" if state.tires.compound_label == "W" else "M"
        rear = "W" if front == "W" else "H"
        wear = max(20.0, 100.0 - stint_progress * 3.2)
        state.tires = TiresState(
            fl=TireCornerState(live_temp_c=88.0, live_wear_pct=round(wear, 1), compound=front),
            fr=TireCornerState(live_temp_c=91.0, live_wear_pct=round(wear - 1.5, 1), compound=front),
            rl=TireCornerState(live_temp_c=84.0, live_wear_pct=round(wear + 1.0 if wear < 99.0 else wear, 1), compound=rear),
            rr=TireCornerState(live_temp_c=86.0, live_wear_pct=round(wear, 1), compound=rear),
            compound_label=front,
        )
        penalized = self._current_lap >= _PENALTY_LAP
        state.track_limits = TrackLimitsState(
            points=0.0 if penalized else float(min(4, self._current_lap // 2)),
            points_per_penalty=5.0,
            pending_penalties=int(penalized),
        )
        state.damage = DamageState(dents=[0] * 8)
        state.player_at_wheel = True
        state.fcy = "none"
        if self._current_lap == _FCY_LAP and 0.2 <= self._lap_dist_pct <= 0.7:
            state.fcy = "pits_closed" if self._lap_dist_pct < 0.35 else "pits_open" if self._lap_dist_pct < 0.6 else "resume"
            state.session_flags = FLAG_CAUTION
            state.active_flags = decode_session_flags(FLAG_CAUTION)
