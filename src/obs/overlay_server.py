from __future__ import annotations

from collections.abc import Callable
import errno
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

from src.audio.voice_state import VOICE_PHASE_LABELS
from src.input.wheel_catalog import resolve_wheel_model
from src.telemetry.car_brands import resolve_car_logo_filename
from src.telemetry.irating_calc import format_irating_k
from src.actions.spoken import pit_menu_lines
from src.telemetry.game import IRACING, LMU, game_profile
from src.telemetry.lmu_convert import car_class
from src.telemetry.track_map import MAP_FLIP_Y
from src.telemetry.state import (
    RaceState,
    RivalInfo,
    display_fuel_margin_laps,
    display_range,
    display_tire_wear,
    fuel_margin_critical,
)
from src.obs import overlay_text as ovt
from src.obs.radio_caption import (
    CAPTION_LINE_HEIGHT,
    CAPTION_PILOT_MAX_LINES,
    CAPTION_PILOT_PX,
    CAPTION_REPLY_MAX_LINES,
    CAPTION_REPLY_PX,
    PHASE_RGB,
    phase_label,
)
from src.version import get_resource_path, get_user_data_dir

logger = logging.getLogger(__name__)

_FONTS_DIR = get_resource_path("assets", "fonts")
_LOGOS_DIR = get_resource_path("assets", "car_logos")
_WHEELS_DIR = get_resource_path("assets", "wheels")
OBS_LOCAL_DIR = get_user_data_dir() / "obs"

OBS_OVERLAY_SPECS: tuple[tuple[str, str, int, int], ...] = (
    ("standings", ovt.overlay_label("standings"), 650, 318),
    ("relative", ovt.overlay_label("relative"), 530, 276),
    ("inputs", ovt.overlay_label("inputs"), 540, 116),
    ("spotter", ovt.overlay_label("spotter"), 480, 78),
    ("radar", ovt.overlay_label("radar"), 260, 260),
    ("pit_lane", ovt.overlay_label("pit_lane"), 460, 88),
    ("delta_bar", ovt.overlay_label("delta_bar"), 360, 74),
    ("gap_rivals", ovt.overlay_label("gap_rivals"), 340, 96),
    ("mini_fuel", ovt.overlay_label("mini_fuel"), 300, 84),
    ("track_map", ovt.overlay_label("track_map"), 320, 260),
    ("apex_ai", ovt.overlay_label("apex_ai"), 460, 150),
)


def _js_obj(value: Any) -> str:
    """Um valor do Python como literal JavaScript, para as tabelas que a pagina copia do Python."""
    return json.dumps(value, ensure_ascii=False)


def _serialize_rival(r: RivalInfo) -> dict[str, Any]:
    return {
        "car_idx": int(r.car_idx),
        "pos": r.position,
        "pos_delta": r.pos_delta,
        "num": r.car_number or str(r.car_idx),
        "name": r.driver_name,
        "cc": (r.country_code or "IR").upper(),
        "logo": resolve_car_logo_filename(r.car_screen_name, r.car_class_name),
        "lic_letter": r.license_letter,
        "lic_str": r.license_str,
        "ir_k": format_irating_k(r.irating),
        "ir_delta": r.irating_delta,
        "gap_leader": round(r.gap_to_leader_sec, 1) if r.gap_to_leader_sec is not None else None,
        "gap_player": round(r.gap_to_player_sec, 2) if r.gap_to_player_sec is not None else None,
        "last": ovt.lap_time(r.last_lap_time_sec),
        "last_sec": round(r.last_lap_time_sec, 3) if r.last_lap_time_sec else None,
        "best": ovt.lap_time(r.best_lap_time_sec),
        "best_sec": round(r.best_lap_time_sec, 3) if r.best_lap_time_sec else None,
        "class_id": int(r.car_class_id or 0),
        "class_pos": int(r.class_position or 0),
        "tire": r.tire_compound or "D",
        "stint": r.stint_laps,
        "lap": r.lap,
        "in_pit": r.on_pit_road,
        "towing": r.is_towing,
        "meatball": r.has_meatball,
        "out_lap": bool(r.out_lap),
        "is_player": r.is_player,
        "lap_rel": r.lap_rel,
        "swaps": r.driver_swaps,
        "dist_pct": round(r.lap_dist_pct, 4),
        "class_color": r.car_class_color or "#38bdf8",
        "class_name": r.car_class_name or r.car_screen_name,
    }


def tire_wear_by_corner(state: RaceState) -> dict[str, dict[str, Any]]:
    """Desgaste por roda como as telas mostram (telemetria/desgaste-num-campo-so): `wear_pct` e `wear_estimated`."""
    from src.rules.engine import RulesEngine

    stint = RulesEngine.estimate_stint_status(state)
    out: dict[str, dict[str, Any]] = {}
    for key in ovt.TIRE_CORNERS:
        corner = getattr(state.tires, key)
        wear_pct, estimated = display_tire_wear(
            corner.last_pit_wear_pct,
            stint.estimated_wear_pct if state.connected else None,
            stint.stint_laps,
            live_pct=corner.live_wear_pct,
        )
        out[key] = {"wear_pct": wear_pct, "wear_estimated": estimated}
        if state.supports("live_tires"):
            out[key] |= {"compound": corner.compound, "temp_c": corner.live_temp_c}
    return out


def serialize_obs_state(state: RaceState) -> dict[str, Any]:
    laps_rem, range_limit = display_range(state)
    energy = state.energy
    laps_total = (
        state.timing.current_lap + state.session_laps_remain
        if state.session_laps_remain is not None
        else None
    )
    time_str = ""
    if state.session_time_remain_sec is not None:
        tot = max(0, int(state.session_time_remain_sec))
        hh, rem = divmod(tot, 3600)
        mm, ss = divmod(rem, 60)
        time_str = f"{hh}:{mm:02d}:{ss:02d}" if hh > 0 else f"{mm:02d}:{ss:02d}"

    return {
        "game": state.game,
        "caps": sorted(state.capabilities),
        "pit_menu": pit_menu_lines(state.pit_menu) if state.pit_menu is not None else None,
        "connected": state.connected,
        "is_on_track": state.is_on_track,
        "session_type": state.session_type,
        "lap": state.timing.current_lap,
        "laps_total": laps_total,
        "time_str": time_str,
        "track_temp_c": round(state.weather.track_temp_c, 0),
        "precipitation_pct": int(round(state.weather.precipitation_pct)),
        "sof_k": ovt.sof_text(format_irating_k(state.sof) if state.sof > 0 else None),
        "total_cars": state.total_cars,
        "inc": state.incidents.my_incident_count,
        "inc_limit": state.incidents.incident_limit,
        "car_left_right": state.car_left_right,
        "rejoin_active": state.rejoin_active,
        "rejoin_status": state.rejoin_status,
        "rejoin_gap_sec": round(state.rejoin_gap_sec, 1) if state.rejoin_gap_sec is not None else None,
        "gear": state.gear,
        "speed_kph": round(state.speed_kph, 1),
        "rpm": round(state.rpm, 0),
        "rpm_shift": round(state.rpm_shift or 7600.0, 0),
        "rpm_redline": round(state.rpm_redline or 8200.0, 0),
        "throttle": round(state.inputs.throttle, 4),
        "brake": round(state.inputs.brake, 4),
        "clutch": round(state.inputs.clutch, 4),
        "steering_rad": round(state.inputs.steering_rad, 4),
        "abs_active": state.incidents.brake_abs_active,
        "on_pit_road": state.pit.on_pit_road,
        "in_pit_stall": state.pit.in_pit_stall,
        "pit_speed_limit_kph": round(state.pit.pit_speed_limit_kph, 1) if state.pit.pit_speed_limit_kph is not None else None,
        "pit_limiter_on": state.pit.pit_limiter_on,
        "pit_repair_left_sec": round(state.diagnostics.pit_repair_left_sec, 1),
        "pit_opt_repair_left_sec": round(state.diagnostics.pit_opt_repair_left_sec, 1),
        "delta_best_sec": round(state.timing.delta_to_best_sec, 3) if state.timing.delta_to_best_sec is not None else None,
        "delta_opt_sec": round(state.timing.delta_to_optimal_sec, 3) if state.timing.delta_to_optimal_sec is not None else None,
        "fuel_level_l": round(state.fuel.level_l, 1),
        "fuel_laps_rem": round(laps_rem, 1) if laps_rem is not None else None,
        "range_limit": range_limit,
        "energy_pct": round(energy.level_pct, 1) if energy is not None else None,
        "energy_laps": round(energy.laps_remaining, 1) if energy is not None and energy.laps_remaining is not None else None,
        "fuel_avg_l": round(state.fuel.avg_per_lap_l, 2) if state.fuel.avg_per_lap_l is not None else None,
        "laps_remain": state.session_laps_remain,
        "fuel_margin_laps": display_fuel_margin_laps(state),
        "pit_sv_fuel_l": round(state.pit.pit_sv_fuel_l, 1) if (state.pit.pit_sv_flags & 0x10) else 0.0,
        "tires": tire_wear_by_corner(state),
        "fuel_critical": fuel_margin_critical(state),
        "stint_laps": state.pit.stint_laps,
        "tire_compound": state.tires.compound_label,
        "track_name": state.track_name,
        "player_dist_pct": round(state.timing.lap_dist_pct, 4),
        "pit_exit_projection": state.pit_exit_projection,
        "preview": False,
        "standings": [_serialize_rival(r) for r in state.standings],
        "relative": [_serialize_rival(r) for r in state.relative],
    }


# (classe, numero, piloto, logo, diferenca para o lider da classe, para o piloto, melhor, ultima, volta a mais, no box)
_LMU_PREVIEW_FIELD: tuple[tuple[str, str, str, str, float, float, float, float, int, bool], ...] = (
    ("Hypercar", "51", "Marco Bianchi", "Ferrari.png", 0.0, 31.4, 207.412, 208.019, 1, False),
    ("Hypercar", "7", "Kenji Arakawa", "Toyota.png", 2.1, 29.3, 207.690, 208.344, 1, False),
    ("LMP2", "22", "Oliver Grant", "", 0.0, 12.6, 215.204, 216.110, 0, False),
    ("LMP2", "183", "Luca Ferri", "", 4.8, 7.8, 215.871, 216.502, 0, True),
    ("LMGT3", "91", "Jonas Weber", "Porsche.png", 0.0, 1.8, 236.118, 237.240, 0, False),
    ("LMGT3", "46", "Você (Preview)", "BMW.png", 1.8, 0.0, 236.420, 237.011, 0, False),
    ("LMGT3", "87", "Pierre Lacroix", "Lexus.png", 2.7, -0.9, 236.733, 237.580, 0, False),
    ("LMGT3", "33", "Tom Hadley", "Chevrolet.png", 6.2, -4.4, 237.090, 238.006, -1, True),
)


def _lmu_preview_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    in_class: dict[str, int] = {}
    for idx, (cls, num, name, logo, to_leader, to_player, best, last, lap_rel, in_pit) in enumerate(_LMU_PREVIEW_FIELD):
        in_class[cls] = in_class.get(cls, 0) + 1
        klass = car_class(cls)
        rival = RivalInfo(
            car_idx=idx,
            driver_name=name,
            car_number=num,
            position=idx + 1,
            class_position=in_class[cls],
            car_class_id=klass.id,
            car_class_name=klass.name,
            car_class_color=klass.color,
            country_code="",
            license_letter="",
            license_str="",
            gap_to_leader_sec=to_leader,
            gap_to_player_sec=to_player,
            best_lap_time_sec=best,
            last_lap_time_sec=last,
            lap=6,
            lap_rel=lap_rel,
            stint_laps=6,
            tire_compound="M",
            on_pit_road=in_pit,
            is_player=to_player == 0.0,
            lap_dist_pct=(0.56 + to_player * 0.004) % 1.0,
        )
        rows.append(_serialize_rival(rival) | {"logo": logo})
    return rows


def _lmu_preview_overrides() -> dict[str, Any]:
    """O que a amostra do Le Mans Ultimate tem de diferente (overlays/obs-preview-nao-cobre-o-real)."""
    rows = _lmu_preview_rows()
    pilot, reply = "Apex, quanto de energia eu tenho?", "62% de energia, cerca de 7,4 voltas. Ela acaba antes do combustível."
    wheels = {"fl": ("M", 88, 82), "fr": ("M", 91, 79), "rl": ("H", 84, 88), "rr": ("H", 86, 86)}
    return {
        "track_name": "Circuit de la Sarthe",
        "laps_total": None,
        "time_str": "3:34:12",
        "sof_k": ovt.NO_DATA,
        "total_cars": len(rows),
        "inc": 0,
        "inc_limit": None,
        "pit_speed_limit_kph": None,
        "pit_opt_repair_left_sec": 0.0,
        "delta_opt_sec": None,
        "fuel_level_l": 58.0,
        "fuel_laps_rem": 7.4,
        "range_limit": "energy",
        "energy_pct": 62.0,
        "energy_laps": 7.4,
        "fuel_avg_l": 6.4,
        "laps_remain": None,
        "fuel_margin_laps": 0.6,
        "pit_sv_fuel_l": 0.0,
        "tires": {
            key: {"wear_pct": wear, "wear_estimated": False, "compound": compound, "temp_c": temp}
            for key, (compound, temp, wear) in wheels.items()
        },
        "tire_compound": "M",
        "standings": rows,
        "relative": rows,
        "caption": {"kind": "turn", "pilot": pilot, "reply": reply, "action": "", "id": None},
    }


def _build_preview_state(game: str = IRACING) -> dict[str, Any]:
    """Snapshot demonstrativo multiclasse para posicionar os overlays no OBS com o jogo fechado (?preview=1)."""
    data = _iracing_preview_state()
    data |= {"game": game, "caps": sorted(game_profile(game).capabilities)}
    if game == LMU:
        changes = _lmu_preview_overrides()
        caption = changes.pop("caption")
        data |= changes
        data["apex_live"] |= {
            "last_pilot": data["apex_live"]["last_pilot"] | {"text": caption["pilot"]},
            "last_reply": data["apex_live"]["last_reply"] | {"text": caption["reply"]},
            "last_action": None,
            "caption": caption,
        }
    return data


def _iracing_preview_state() -> dict[str, Any]:
    sample = [
        # (car_idx, pos, cpos, pdelta, num, name, cc, logo, llet, lstr, irk, ird, gl, gp, best, best_s, last, last_s, is_p, lrel, cid, cname, ccol, in_pit, out_lap)
        (0, 1, 1, 0, "3", "Seth Whitaker", "US", "Ligier.png", "A", "A 4.9", "3.8k", 48, 0.0, -24.2, "1:59.890", 119.89, "2:00.594", 120.594, False, 1, 10, "LMP3", "#f59e0b", False, False),
        (1, 2, 2, 1, "7", "Steve Reis", "US", "Ligier.png", "B", "B 3.4", "2.6k", 24, 1.4, -22.8, "2:00.860", 120.86, "2:01.152", 121.152, False, 1, 10, "LMP3", "#f59e0b", False, False),
        (2, 3, 1, 2, "54", "Diogo Moscato", "BR", "Ferrari.png", "A", "A 3.8", "2.9k", 41, 0.0, -9.8, "2:10.737", 130.737, "2:11.090", 131.09, False, 0, 20, "GT3", "#38bdf8", False, False),
        (3, 4, 2, -1, "83", "Alberto Moreno", "ES", "Mercedes.png", "A", "A 3.3", "2.8k", -10, 1.1, -8.7, "2:11.799", 131.799, "2:12.036", 132.036, False, 0, 20, "GT3", "#38bdf8", True, False),
        (4, 5, 3, 0, "10", "David LoVecchio", "US", "Ford.png", "B", "B 2.5", "2.1k", 5, 2.3, -1.35, "2:12.410", 132.41, "2:12.880", 132.88, False, 0, 20, "GT3", "#38bdf8", False, False),
        (5, 6, 1, 3, "39", "Você (Preview)", "BR", "BMW.png", "B", "B 3.4", "2.4k", 37, 0.0, 0.0, "2:23.589", 143.589, "2:24.102", 144.102, True, 0, 30, "BMW M2", "#ec4899", False, False),
        (6, 7, 2, 1, "74", "Eric Hudec", "DE", "BMW.png", "C", "C 3.1", "1.9k", 14, 0.9, 0.88, "2:24.531", 144.531, "2:24.890", 144.89, False, 0, 30, "BMW M2", "#ec4899", False, False),
        (7, 8, 3, -2, "213", "Van Veen", "NL", "BMW.png", "C", "C 2.8", "1.7k", -9, 1.8, 2.1, "2:25.144", 145.144, "2:25.490", 145.49, False, 0, 30, "BMW M2", "#ec4899", False, True),
        (8, 9, 4, -1, "51", "Joel Olofsson", "SE", "BMW.png", "R", "R 0.0", "--", None, 2.6, 4.4, "2:26.060", 146.06, "2:26.440", 146.44, False, -1, 30, "BMW M2", "#ec4899", False, False),
    ]
    rows = [
        {
            "car_idx": cidx,
            "pos": pos,
            "class_pos": cpos,
            "pos_delta": pdelta,
            "num": num,
            "name": name,
            "cc": cc,
            "logo": logo,
            "lic_letter": llet,
            "lic_str": lstr,
            "ir_k": irk,
            "ir_delta": ird,
            "gap_leader": gl,
            "gap_player": gp,
            "best": best,
            "best_sec": best_s,
            "last": last,
            "last_sec": last_s,
            "tire": "S",
            "stint": 6,
            "lap": 6,
            "in_pit": in_pit,
            "towing": False,
            "meatball": False,
            "out_lap": out_lap,
            "is_player": is_p,
            "lap_rel": lrel,
            "dist_pct": round((0.56 + (gp or 0.0) * -0.012) % 1.0, 4),
            "class_id": cid,
            "class_color": ccol,
            "class_name": cname,
        }
        for (cidx, pos, cpos, pdelta, num, name, cc, logo, llet, lstr, irk, ird, gl, gp, best, best_s, last, last_s, is_p, lrel, cid, cname, ccol, in_pit, out_lap) in sample
    ]
    return {
        "connected": True,
        "is_on_track": True,
        "session_type": "Race (Preview)",
        "track_name": "Interlagos",
        "player_dist_pct": 0.56,
        "pit_exit_projection": {
            "exit_lap_dist_pct": 0.29,
            "projected_position": 6,
            "gap_ahead_sec": 2.4,
            "gap_behind_sec": None,
            "traffic_status": "AR LIMPO",
            "pit_loss_sec": 24.0,
        },
        "lap": 6,
        "laps_total": 30,
        "time_str": "34:12",
        "track_temp_c": 32,
        "precipitation_pct": 20,
        "sof_k": "2.2k",
        "total_cars": 12,
        "inc": 2,
        "inc_limit": 17,
        "car_left_right": 4,
        "rejoin_active": True,
        "rejoin_status": "caution",
        "rejoin_gap_sec": 2.4,
        "gear": 4,
        "speed_kph": 186.0,
        "rpm": 6950,
        "rpm_shift": 7600,
        "rpm_redline": 8200,
        "throttle": 0.78,
        "brake": 0.12,
        "clutch": 0.0,
        "steering_rad": -0.26,
        "abs_active": False,
        "on_pit_road": True,
        "in_pit_stall": False,
        "pit_speed_limit_kph": 60.0,
        "pit_limiter_on": True,
        "pit_repair_left_sec": 0.0,
        "pit_opt_repair_left_sec": 12.0,
        "delta_best_sec": -0.342,
        "delta_opt_sec": -0.118,
        "fuel_level_l": 18.4,
        "fuel_laps_rem": 6.5,
        "range_limit": "fuel",
        "energy_pct": None,
        "energy_laps": None,
        "fuel_avg_l": 2.85,
        "laps_remain": 5,
        "fuel_margin_laps": 1.5,
        "pit_sv_fuel_l": 12.0,
        "tires": {
            "fl": {"wear_pct": 82, "wear_estimated": False},
            "fr": {"wear_pct": 79, "wear_estimated": False},
            "rl": {"wear_pct": 88, "wear_estimated": True},
            "rr": {"wear_pct": 86, "wear_estimated": True},
        },
        "fuel_critical": False,
        "stint_laps": 9,
        "tire_compound": "D",
        "preview": True,
        "apex_live": {
            "voice_enabled": True,
            "voice_status": "speaking",
            "voice_phase": "speaking",
            "voice_problem": None,
            "voice_rms": 0.0,
            "output_rms": 0.42,
            "is_speaking": True,
            "last_pilot": {
                "tag": "PILOTO (VOZ)",
                "text": "Apex, prepara o box só pra 45 litros",
                "time": "00:12:41",
            },
            "last_reply": {
                "tag": "ENGENHEIRO",
                "text": "Box limpo. Programado apenas 45 litros, sem troca de pneus.",
                "time": "00:12:42",
            },
            "last_action": {
                "tag": "PIT",
                "text": "Combustível ajustado para 45 L · Sem pneus",
                "time": "00:12:42",
            },
            # overlays/legenda-por-turno: a previa mostra pergunta e resposta do mesmo turno
            "caption": {
                "kind": "turn",
                "pilot": "Apex, prepara o box só pra 45 litros",
                "reply": "Box limpo. Programado apenas 45 litros, sem troca de pneus.",
                "action": "Combustível ajustado para 45 L · Sem pneus",
                "id": None,
            },
            "last_activity_ts": time.time(),
            "feed_count": 3,
        },
        "standings": rows,
        "relative": rows,
    }


def _shared_css(asset_base: str = "/assets") -> str:
    return f"""
@font-face {{ font-family: 'Google Sans'; src: url('{asset_base}/fonts/GoogleSans-400.ttf') format('truetype'); font-weight: 400; }}
@font-face {{ font-family: 'Google Sans'; src: url('{asset_base}/fonts/GoogleSans-500.ttf') format('truetype'); font-weight: 500; }}
@font-face {{ font-family: 'Google Sans'; src: url('{asset_base}/fonts/GoogleSans-600.ttf') format('truetype'); font-weight: 600; }}
@font-face {{ font-family: 'Google Sans'; src: url('{asset_base}/fonts/GoogleSans-700.ttf') format('truetype'); font-weight: 700; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 100%; height: 100%; overflow: hidden;
  background: transparent !important;
  font-family: 'Google Sans', 'Segoe UI', sans-serif;
  color: #f8fafc;
  -webkit-font-smoothing: antialiased;
}}
.hidden {{ opacity: 0; pointer-events: none; transition: opacity 0.14s ease; }}
.visible {{ opacity: 1; transition: opacity 0.14s ease; }}
"""


def _shared_js_helpers(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""
const API_BASE = '{api_base}';
const ASSET_BASE = '{asset_base}';
const LIC_PALETTE = {{
  P: ['#1b1c20','#b8bcc6','#ffffff'],
  A: ['#0a3c8c','#2d84ff','#93c8ff'],
  B: ['#175c1f','#38c242','#9ff5a1'],
  C: ['#665008','#e0b516','#ffe36e'],
  D: ['#7d340a','#eb6d1e','#ffb885'],
  R: ['#6e1111','#e03131','#ff9e9e'],
}};
const TIRE_RING = {{ S: '#ef4444', M: '#facc15', H: '#f3f4f6', W: '#38bdf8', D: '#ef4444' }};
function flagSvg(cc) {{
  const c = (cc || 'IR').toUpperCase();
  if (c === 'BR') return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#009c3b"/><polygon points="12,2 21,8 12,14 3,8" fill="#ffdf00"/><circle cx="12" cy="8" r="3.8" fill="#002776"/><line x1="8.8" y1="7.7" x2="15.2" y2="8.5" stroke="#fff" stroke-width="1"/></svg>`;
  if (c === 'US') return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#fff"/><g fill="#b22234"><rect y="0" width="24" height="2.3"/><rect y="4.6" width="24" height="2.3"/><rect y="9.2" width="24" height="2.3"/><rect y="13.8" width="24" height="2.3"/></g><rect width="10.5" height="9" fill="#0a3161"/></svg>`;
  if (c === 'DE') return `<svg viewBox="0 0 24 16"><rect width="24" height="5.3" fill="#111"/><rect y="5.3" width="24" height="5.4" fill="#d00"/><rect y="10.7" width="24" height="5.3" fill="#ffce00"/></svg>`;
  if (c === 'ES') return `<svg viewBox="0 0 24 16"><rect width="24" height="4" fill="#aa151b"/><rect y="4" width="24" height="8" fill="#f1bf00"/><rect y="12" width="24" height="4" fill="#aa151b"/></svg>`;
  if (c === 'CA') return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#fff"/><rect width="6.5" height="16" fill="#d80621"/><rect x="17.5" width="6.5" height="16" fill="#d80621"/><circle cx="12" cy="8" r="3.2" fill="#d80621"/></svg>`;
  if (c === 'GB') return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#012169"/><path d="M0,0 L24,16 M24,0 L0,16" stroke="#fff" stroke-width="3"/><path d="M0,0 L24,16 M24,0 L0,16" stroke="#c8102e" stroke-width="1.3"/><path d="M12,0 V16 M0,8 H24" stroke="#fff" stroke-width="4.5"/><path d="M12,0 V16 M0,8 H24" stroke="#c8102e" stroke-width="2.5"/></svg>`;
  if (c === 'IT') return `<svg viewBox="0 0 24 16"><rect width="8" height="16" fill="#009246"/><rect x="8" width="8" height="16" fill="#fff"/><rect x="16" width="8" height="16" fill="#ce2b37"/></svg>`;
  if (c === 'FR') return `<svg viewBox="0 0 24 16"><rect width="8" height="16" fill="#002395"/><rect x="8" width="8" height="16" fill="#fff"/><rect x="16" width="8" height="16" fill="#ed2939"/></svg>`;
  if (c === 'JP') return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#fff"/><circle cx="12" cy="8" r="4.5" fill="#bc002d"/></svg>`;
  if (c === 'AR') return `<svg viewBox="0 0 24 16"><rect width="24" height="5.3" fill="#74acdf"/><rect y="5.3" width="24" height="5.4" fill="#fff"/><rect y="10.7" width="24" height="5.3" fill="#74acdf"/><circle cx="12" cy="8" r="1.8" fill="#f6b40e"/></svg>`;
  if (c === 'PT') return `<svg viewBox="0 0 24 16"><rect width="9.5" height="16" fill="#006600"/><rect x="9.5" width="14.5" height="16" fill="#ff0000"/><circle cx="9.5" cy="8" r="2.8" fill="#ff0"/></svg>`;
  if (c === 'NL') return `<svg viewBox="0 0 24 16"><rect width="24" height="5.3" fill="#ae1c28"/><rect y="5.3" width="24" height="5.4" fill="#fff"/><rect y="10.7" width="24" height="5.3" fill="#21468b"/></svg>`;
  if (c === 'AU' || c === 'NZ') return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#00247d"/><rect width="10" height="8" fill="#012169"/><path d="M5,0 V8 M0,4 H10" stroke="#fff" stroke-width="2"/><path d="M5,0 V8 M0,4 H10" stroke="#c8102e" stroke-width="1"/></svg>`;
  return `<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#1e293b"/><text x="12" y="11" fill="#cbd5e1" font-size="8" font-weight="700" text-anchor="middle">${{c.slice(0,2)}}</text></svg>`;
}}
function contrastFg(hex) {{
  const c = String(hex || '#38bdf8').replace('#','');
  if (c.length !== 6) return '#090b0f';
  const r = parseInt(c.slice(0,2),16), g = parseInt(c.slice(2,4),16), b = parseInt(c.slice(4,6),16);
  return (0.299*r + 0.587*g + 0.114*b) > 135 ? '#090b0f' : '#f8fafc';
}}
function licPillHtml(r) {{
  const [bg, brd, fg] = LIC_PALETTE[r.lic_letter] || LIC_PALETTE.R;
  const noIr = !r.ir_k || String(r.ir_k).startsWith('-');
  if (noIr) {{
    const shortLic = (!r.lic_str || String(r.lic_str).endsWith('0.0')) ? `${{r.lic_letter || 'R'}} ${{OV.no_data}}` : r.lic_str;
    return `<div class="pill" style="background:${{bg}};border-color:${{brd}};color:${{fg}}"><span>${{shortLic}}</span></div>`;
  }}
  let dTxt = '', dCol = fg;
  if (r.ir_delta !== null && r.ir_delta !== undefined) {{
    dTxt = r.ir_delta >= 0 ? `+${{r.ir_delta}}` : `${{r.ir_delta}}`;
    dCol = r.ir_delta > 0 ? '#86efac' : (r.ir_delta < 0 ? '#fca5a5' : fg);
  }}
  return `<div class="pill" style="background:${{bg}};border-color:${{brd}};color:${{fg}}"><span>${{r.lic_letter || r.lic_str}}</span><span>${{ovSof(r.ir_k)}}</span>${{dTxt ? `<span style="color:${{dCol}}">${{dTxt}}</span>` : ''}}</div>`;
}}
// overlays/so-mostra-o-que-o-jogo-tem: sem o conceito no jogo, o elemento nao existe e o espaco vai para o nome
function flagCell(st, r) {{ return ovHas(st, 'country') ? `<span class="c-flg">${{flagSvg(r.cc)}}</span>` : ''; }}
function sofPart(st) {{ return ovHas(st, 'rating') ? `${{ovDim('SOF ' + ovSof(st.sof_k))}} · ` : ''; }}
function tireBadgeHtml(tire) {{
  const col = TIRE_RING[tire] || TIRE_RING.D;
  const ch = ovTire(tire);
  return `<span class="tire" style="border-color:${{col}};color:${{col}};${{ch.length > 1 ? 'font-size:6.5px' : ''}}">${{ch}}</span>`;
}}
function logoHtml(r) {{
  return r.logo ? `<img class="logo" src="${{ASSET_BASE}}/car_logos/${{r.logo}}" alt=""/>` : `<span class="logo"></span>`;
}}
const PREVIEW = new URLSearchParams(location.search).get('preview') === '1';
const STATE_URL = `${{API_BASE}}/api/state${{PREVIEW ? '?preview=1' : ''}}`;

async function fetchState(timeoutMs) {{
  const ac = new AbortController();
  const tid = setTimeout(() => ac.abort(), timeoutMs);
  try {{
    const resp = await fetch(STATE_URL, {{cache: 'no-store', signal: ac.signal}});
    if (!resp.ok) return null;
    return await resp.json();
  }} catch (_e) {{
    return null;
  }} finally {{
    clearTimeout(tid);
  }}
}}

function startLoop(onState, onDisconnect, liveMs, retryMs = 350) {{
  let alive = false;
  async function step() {{
    const st = await fetchState(alive ? 450 : 500);
    // Erro ao desenhar nao pode impedir o proximo pedido de estado
    if (st) {{
      alive = true;
      try {{ onState(st); }} catch (e) {{ console.error(e); }}
      setTimeout(step, liveMs);
    }} else {{
      alive = false;
      try {{ onDisconnect(); }} catch (e) {{ console.error(e); }}
      setTimeout(step, retryMs);
    }}
  }}
  step();
}}
{ovt.shared_js()}
"""


def _html_standings(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
#root {{ width: 100%; border-radius: 5px; overflow: hidden; background: rgba(8,10,14,0.94); border: 1px solid rgba(255,255,255,0.08); }}
.top {{ display:flex; align-items:center; justify-content:space-between; background:rgba(8,10,14,0.98); padding:4px 10px; font-size:13px; font-weight:600; border-bottom:1px solid rgba(255,255,255,0.09); }}
.cls {{ display:flex; align-items:center; background:rgba(11,13,18,0.98); border-bottom:1.5px solid #38bdf8; font-size:11px; height:21px; }}
.cls-tag {{ font-weight:700; padding:0 9px; min-width:118px; height:100%; display:flex; align-items:center; letter-spacing:0.03em; text-transform:uppercase; }}
.cls-meta {{ display:flex; align-items:center; gap:7px; padding:0 9px; flex:1; color:#e2e8f0; font-weight:600; font-size:10px; }}
.hdr-cols {{ display:flex; align-items:center; color:#cbd5e1; font-size:9.5px; font-weight:700; letter-spacing:0.04em; padding-right:4px; }}
.hdr-cols span {{ text-align:center; }}
.row {{ display:flex; align-items:center; height:24px; border-bottom:1px solid rgba(255,255,255,0.07); font-size:12.5px; position:relative; }}
.row.even {{ background:rgba(14,17,22,0.96); }}
.row.odd {{ background:rgba(19,23,30,0.96); }}
.row.player {{ background:rgba(176,122,16,0.96); font-weight:700; }}
.c-bar {{ width:3px; height:100%; flex-shrink:0; }}
.c-pos {{ width:24px; text-align:center; font-weight:600; }}
.c-chg {{ width:26px; height:22px; display:flex; align-items:center; justify-content:center; font-size:10px; font-weight:700; gap:1px; }}
.chg-up {{ background:rgba(22,120,62,0.95); }}
.chg-dn {{ background:rgba(160,48,48,0.95); }}
.c-num {{ width:36px; height:22px; font-weight:700; display:flex; align-items:center; justify-content:center; font-size:11.5px; flex-shrink:0; }}
.c-flg {{ width:24px; display:flex; justify-content:center; }}
.c-flg svg {{ width:18px; height:12px; border-radius:1.5px; display:block; }}
.c-name {{ flex:1; min-width:74px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; padding:0 5px; font-weight:500; }}
.logo {{ width:20px; height:15px; object-fit:contain; margin-right:4px; flex-shrink:0; }}
.pill {{ width:78px; height:17px; border:1.1px solid; border-radius:3.5px; display:flex; align-items:center; justify-content:space-around; font-size:9.5px; font-weight:600; margin-right:4px; flex-shrink:0; }}
.c-best {{ width:60px; text-align:center; font-size:11px; color:#e2e8f0; }}
.c-last {{ width:58px; text-align:center; font-size:11px; color:#cbd5e1; }}
.c-gap {{ width:42px; text-align:center; font-size:11px; font-weight:600; }}
.c-stint {{ width:46px; display:flex; align-items:center; justify-content:center; gap:3px; font-size:11px; font-weight:600; color:#facc15; padding-right:4px; }}
.tire {{ width:14px; height:14px; border:1.4px solid; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:8px; font-weight:700; }}
</style></head><body><div id="root" class="hidden"></div><script>
{_shared_js_helpers(api_base, asset_base)}
// Top 3 e a janela em volta do piloto, como o overlay nativo
function aroundPlayer(all, maxRows) {{
  const me = all.findIndex(r => r.is_player);
  if (all.length <= maxRows || me < 3) return all.slice(0, maxRows);
  const slots = Math.max(1, maxRows - 3);
  const start = Math.max(3, Math.min(me - Math.floor(slots / 2), all.length - slots));
  return [...all.slice(0, 3), ...all.slice(start, start + slots)];
}}
function buildItems(all, maxRows) {{
  const groups = new Map();
  for (const r of all) {{
    const cid = r.class_id || r.class_name || 0;
    if (!groups.has(cid)) groups.set(cid, []);
    groups.get(cid).push(r);
  }}
  if (groups.size <= 1) return {{ mc: false, items: aroundPlayer(all, maxRows) }};
  const order = [...groups.keys()].sort((a, b) => Math.min(...groups.get(a).map(x => x.pos || 999)) - Math.min(...groups.get(b).map(x => x.pos || 999)));
  const player = all.find(r => r.is_player);
  const pCid = player ? (player.class_id || player.class_name || 0) : null;
  const pick = new Set();
  if (player) pick.add(player.car_idx ?? `${{player.pos}}-${{player.num}}`);
  for (const cid of order) {{
    if (pick.size < maxRows) {{
      const g = groups.get(cid);
      pick.add(g[0].car_idx ?? `${{g[0].pos}}-${{g[0].num}}`);
    }}
  }}
  for (const cid of order) {{
    if (cid === pCid) continue;
    for (const r of groups.get(cid).slice(1, 3)) {{
      if (pick.size < maxRows) pick.add(r.car_idx ?? `${{r.pos}}-${{r.num}}`);
    }}
  }}
  if (pCid !== null && groups.has(pCid)) {{
    for (const r of groups.get(pCid)) {{
      if (pick.size < maxRows) pick.add(r.car_idx ?? `${{r.pos}}-${{r.num}}`);
    }}
  }}
  for (const cid of order) {{
    for (const r of groups.get(cid)) {{
      if (pick.size < maxRows) pick.add(r.car_idx ?? `${{r.pos}}-${{r.num}}`);
    }}
  }}
  const items = [];
  for (const cid of order) {{
    const g = groups.get(cid);
    const sel = g.filter(r => pick.has(r.car_idx ?? `${{r.pos}}-${{r.num}}`));
    if (!sel.length) continue;
    items.push({{ hdr: true, name: g[0].class_name || 'Classe', color: g[0].class_color || '#38bdf8', count: g.length }});
    for (const r of sel) items.push(r);
  }}
  return {{ mc: true, items }};
}}
const root = document.getElementById('root');
function hideOverlay() {{ root.className = 'hidden'; }}
function renderState(st) {{
  if ((!st.connected && !PREVIEW) || !st.standings.length) {{ hideOverlay(); return; }}
  root.className = 'visible';
  const lapTxt = ovLapProgress(st.lap, st.laps_total);
  const {{ mc, items }} = buildItems(st.standings, 12);
  const bestOverall = Math.min(...st.standings.map(r => r.best_sec || 99999));
  const hdrCols = `<div class="hdr-cols"><span style="width:60px">${{ovT('best')}}</span><span style="width:58px">${{ovT('last')}}</span><span style="width:42px">${{ovT('gap')}}</span><span style="width:46px">${{ovT('stint')}}</span></div>`;
  let html = `<div class="top"><span>${{ovSessionLabel(st.session_type)}}</span><span>${{lapTxt}}</span><span>${{ovDim(st.time_str || OV.no_data)}}</span></div>`;
  if (!mc) {{
    const cName = st.standings[0]?.class_name || ovT('class');
    const cCol = st.standings[0]?.class_color || '#38bdf8';
    html += `<div class="cls" style="border-bottom-color:${{cCol}}"><span class="cls-tag" style="background:${{cCol}};color:${{contrastFg(cCol)}}">${{cName}}</span><span class="cls-meta">${{sofPart(st)}}${{st.total_cars}} ${{ovT('cars')}}</span>${{hdrCols}}</div>`;
  }}
  let ri = 0, firstHdr = true;
  for (const r of items) {{
    if (r.hdr) {{
      html += `<div class="cls" style="border-bottom-color:${{r.color}}"><span class="cls-tag" style="background:${{r.color}};color:${{contrastFg(r.color)}}">${{r.name}}</span><span class="cls-meta">${{r.count}} ${{ovT('cars')}}</span>${{firstHdr ? hdrCols : ''}}</div>`;
      firstHdr = false;
      continue;
    }}
    const cls = r.is_player ? 'player' : (ri % 2 === 0 ? 'even' : 'odd');
    ri++;
    const cCol = r.class_color || '#38bdf8';
    const dispPos = mc ? (r.class_pos || r.pos) : r.pos;
    const chg = r.pos_delta > 0 ? `<span class="c-chg chg-up">▲${{r.pos_delta}}</span>` : (r.pos_delta < 0 ? `<span class="c-chg chg-dn">▼${{Math.abs(r.pos_delta)}}</span>` : `<span class="c-chg"></span>`);
    const gap = ovStandingsGap(dispPos, r.lap || st.lap, r.gap_leader);
    const gapCol = gap === OV.no_data ? ovColor('neutral') : '';
    const bCol = (r.best_sec && Math.abs(r.best_sec - bestOverall) < 0.005) ? '#d8b4fe' : '#e2e8f0';
    const stint = (r.towing && ovHas(st, 'towing')) ? `<span style="background:#dc2626;color:#fff;padding:0 3px;border-radius:2px;font-size:9px">${{ovT('tow')}}</span>` : (r.in_pit ? `<span style="background:#ea580c;color:#fff;padding:0 3px;border-radius:2px;font-size:9px">${{ovT('pit')}}</span>` : (r.out_lap ? `<span style="background:#2563eb;color:#fff;padding:0 3px;border-radius:2px;font-size:9px">${{ovT('out')}}</span>` : `${{tireBadgeHtml(r.tire)}}<span>${{ovStint(r.stint)}}</span>`));
    html += `<div class="row ${{cls}}"><span class="c-bar" style="background:${{r.is_player ? '#fde047' : cCol}}"></span><span class="c-pos">${{dispPos}}</span>${{chg}}<span class="c-num" style="background:${{cCol}};color:${{contrastFg(cCol)}}">#${{r.num}}</span>${{flagCell(st, r)}}<span class="c-name">${{r.name}}</span>${{logoHtml(r)}}${{ovHas(st, 'rating') ? licPillHtml(r) : ''}}<span class="c-best" style="color:${{bCol}}">${{ovDim(r.best || OV.no_data)}}</span><span class="c-last">${{ovDim(r.last || OV.no_data)}}</span><span class="c-gap" style="color:${{gapCol}}">${{gap}}</span><span class="c-stint">${{stint}}</span></div>`;
  }}
  root.innerHTML = html;
}}
startLoop(renderState, hideOverlay, 250);
</script></body></html>"""


def _html_relative(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
#root {{ width: 100%; border-radius: 5px; overflow: hidden; background: rgba(8,10,14,0.94); border: 1px solid rgba(255,255,255,0.08); }}
.hdr, .ftr {{ display:flex; align-items:center; justify-content:space-between; background:rgba(8,10,14,0.98); padding:4px 10px; font-size:11.5px; font-weight:600; }}
.row {{ display:flex; align-items:center; height:24px; border-bottom:1px solid rgba(255,255,255,0.07); font-size:12.5px; }}
.row.even {{ background:rgba(14,17,22,0.96); }}
.row.odd {{ background:rgba(19,23,30,0.96); }}
.row.player {{ background:rgba(176,122,16,0.96); font-weight:700; }}
.c-bar {{ width:4px; height:100%; flex-shrink:0; }}
.c-pos {{ width:24px; text-align:center; font-weight:600; }}
.c-num {{ width:36px; height:22px; font-weight:700; display:flex; align-items:center; justify-content:center; font-size:11.5px; flex-shrink:0; }}
.c-flg {{ width:24px; display:flex; justify-content:center; }}
.c-flg svg {{ width:18px; height:12px; border-radius:1.5px; display:block; }}
.c-name {{ flex:1; min-width:68px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; padding:0 5px; display:flex; align-items:center; gap:4px; }}
.badge {{ padding:0 4px; border-radius:2px; font-size:8.5px; font-weight:700; color:#fff; flex-shrink:0; }}
.logo {{ width:20px; height:15px; object-fit:contain; margin-right:4px; flex-shrink:0; }}
.pill {{ width:78px; height:17px; border:1.1px solid; border-radius:3.5px; display:flex; align-items:center; justify-content:space-around; font-size:9.5px; font-weight:600; margin-right:4px; flex-shrink:0; }}
.c-last {{ width:58px; text-align:center; font-size:11px; color:#cbd5e1; }}
.c-tire {{ width:20px; display:flex; justify-content:center; }}
.c-gap {{ width:42px; text-align:right; padding-right:8px; font-size:11.5px; font-weight:700; }}
.tire {{ width:14px; height:14px; border:1.4px solid; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:8px; font-weight:700; }}
</style></head><body><div id="root" class="hidden"></div><script>
{_shared_js_helpers(api_base, asset_base)}
const root = document.getElementById('root');
function hideOverlay() {{ root.className = 'hidden'; }}
function renderState(st) {{
  if ((!st.connected && !PREVIEW) || !st.relative.length) {{ hideOverlay(); return; }}
  root.className = 'visible';
  const now = new Date();
  const hhmm = `${{String(now.getHours()).padStart(2,'0')}}:${{String(now.getMinutes()).padStart(2,'0')}}`;
  const mc = new Set(st.relative.map(r => r.class_id || r.class_name || 0)).size > 1;
  const pIdx = st.relative.findIndex(r => r.is_player);
  const center = pIdx >= 0 ? pIdx : Math.floor(st.relative.length / 2);
  const win = st.relative.slice(Math.max(0, center - 4), Math.min(st.relative.length, center + 5));
  let html = `<div class="hdr"><span>${{ovT('track')}} ${{ovNum(st.track_temp_c, 0)}}°C</span>${{ovHas(st, 'rating') ? `<span>${{ovDim('SOF ' + ovSof(st.sof_k))}}</span>` : ''}}${{ovHas(st, 'incidents') ? `<span>${{ovIncidents(st.inc, st.inc_limit)}}</span>` : ''}}<span>${{hhmm}}</span></div>`;
  win.forEach((r, idx) => {{
    const cls = r.is_player ? 'player' : (idx % 2 === 0 ? 'even' : 'odd');
    const cCol = r.class_color || '#38bdf8';
    const dispPos = mc ? (r.class_pos || r.pos) : r.pos;
    const txtCol = r.is_player ? '#ffffff' : (r.in_pit ? '#9ca3af' : (r.lap_rel > 0 ? '#fb7185' : (r.lap_rel < 0 ? '#60a5fa' : '#f8fafc')));
    const gap = r.is_player ? '' : ovRelativeGap(r.gap_player);
    // overlays/cor-com-sinal: volta a mais ou a menos vai escrita, alem da cor
    const relMark = r.is_player ? '' : ovLapRelMark(r.lap_rel);
    const relBadge = relMark ? `<span class="badge" style="background:transparent;border:1px solid ${{txtCol}};color:${{txtCol}}">${{relMark}}</span>` : '';
    const stBadge = r.in_pit ? `<span class="badge" style="background:#ea580c">${{ovT('pit')}}</span>` : (r.out_lap ? `<span class="badge" style="background:#2563eb">${{ovT('out')}}</span>` : '');
    html += `<div class="row ${{cls}}" style="color:${{txtCol}}"><span class="c-bar" style="background:${{r.is_player ? '#fde047' : cCol}}"></span><span class="c-pos">${{dispPos}}</span><span class="c-num" style="background:${{cCol}};color:${{contrastFg(cCol)}}">#${{r.num}}</span>${{flagCell(st, r)}}<span class="c-name"><span style="overflow:hidden;text-overflow:ellipsis">${{r.name}}</span>${{relBadge}}${{stBadge}}</span>${{logoHtml(r)}}${{ovHas(st, 'rating') ? licPillHtml(r) : ''}}<span class="c-last">${{ovDim(r.last || OV.no_data)}}</span><span class="c-tire">${{tireBadgeHtml(r.tire)}}</span><span class="c-gap" style="color:${{r.is_player ? '' : ovColor(ovGapTone(r.gap_player))}}">${{gap}}</span></div>`;
  }});
  const lapTxt = ovLapProgress(st.lap, st.laps_total);
  html += `<div class="ftr"><span>${{ovSessionLabel(st.session_type)}}</span><span>${{sofPart(st)}}${{st.total_cars}} ${{ovT('cars')}}</span><span>${{lapTxt}}</span><span>${{ovDim(st.time_str || OV.no_data)}}</span></div>`;
  root.innerHTML = html;
}}
startLoop(renderState, hideOverlay, 200);
</script></body></html>"""


def _html_inputs(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
canvas {{ width: 100%; height: 100%; display: block; }}
</style></head><body><canvas id="cv"></canvas><script>
{_shared_js_helpers(api_base, asset_base)}
const cv = document.getElementById('cv');
const ctx = cv.getContext('2d');
const samples = [];
const MAX_S = 180;
let cur = null;

function roundRect(x, y, w, h, r) {{
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}}

function draw() {{
  const dpr = window.devicePixelRatio || 1;
  const w = Math.max(200, Math.round(window.innerWidth || cv.clientWidth || 540));
  const h = Math.max(70, Math.round(window.innerHeight || cv.clientHeight || 116));
  const bwPx = Math.round(w * dpr), bhPx = Math.round(h * dpr);
  if (cv.width !== bwPx || cv.height !== bhPx) {{
    cv.width = bwPx; cv.height = bhPx;
  }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
  if (!cur || (!PREVIEW && (!cur.connected || !cur.is_on_track))) return;

  const s = Math.max(0.82, Math.min(1.45, h / 108));
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, 'rgba(20,27,38,0.94)');
  grad.addColorStop(1, 'rgba(11,15,22,0.95)');
  roundRect(1, 1, w - 2, h - 2, 11);
  ctx.fillStyle = grad; ctx.fill();
  ctx.strokeStyle = 'rgba(255,255,255,0.12)'; ctx.lineWidth = 1.1; ctx.stroke();

  const pad = 10 * s;
  const tx = pad, ty = pad + 8 * s, tw = w * 0.49, th = h - pad * 2 - 8 * s;
  // Trace box
  roundRect(tx, ty, tw, th, 7);
  ctx.fillStyle = 'rgba(7,10,16,0.9)'; ctx.fill();
  ctx.strokeStyle = 'rgba(255,255,255,0.08)'; ctx.stroke();

  // Legend
  ctx.textAlign = 'left';
  ctx.font = `700 ${{Math.round(9*s)}}px "Google Sans", sans-serif`;
  [['#22c55e',ovT('throttle'),0],['#f43f5e',ovT('brake'),52*s],['#38bdf8',ovT('clutch'),104*s]].forEach(([c,l,ox]) => {{
    ctx.fillStyle = c; ctx.beginPath(); ctx.arc(tx + 8*s + ox, ty - 6*s, 3*s, 0, Math.PI*2); ctx.fill();
    ctx.fillText(l, tx + 14*s + ox, ty - 3*s);
  }});
  if (cur.abs_active) {{
    roundRect(tx + tw - 34*s, ty - 12*s, 30*s, 12*s, 3);
    ctx.fillStyle = '#f59e0b'; ctx.fill();
    ctx.fillStyle = '#090b10'; ctx.textAlign = 'center';
    ctx.fillText('ABS', tx + tw - 19*s, ty - 3*s);
    ctx.textAlign = 'left';
  }}

  if (samples.length >= 2) {{
    const pY = (v) => ty + th - 4 - Math.max(0, Math.min(1, v)) * (th - 8);
    const pX = (i) => tx + 3 + (i / (MAX_S - 1)) * (tw - 6);
    const off = MAX_S - samples.length;
    // Throttle fill + line
    ctx.beginPath();
    samples.forEach((sp, i) => {{ const x = pX(off+i), y = pY(sp.t); i ? ctx.lineTo(x,y) : ctx.moveTo(x,y); }});
    ctx.strokeStyle = '#22c55e'; ctx.lineWidth = 2.1; ctx.stroke();
    // Brake line (amarelo quando ABS ativo)
    for (let i = 1; i < samples.length; i++) {{
      const a = samples[i-1], b = samples[i];
      ctx.beginPath(); ctx.moveTo(pX(off+i-1), pY(a.b)); ctx.lineTo(pX(off+i), pY(b.b));
      ctx.strokeStyle = b.abs ? '#facc15' : '#f43f5e'; ctx.lineWidth = 2.1; ctx.stroke();
    }}
  }}

  // Pedal bars C/B/T
  const bx = tx + tw + 12*s, bw = w * 0.145;
  const colW = bw / 3, barW = Math.max(10, colW - 6*s);
  const topY = pad + 12*s, barH = h - pad*2 - 24*s;
  [[ovT('clutch_letter'), cur.clutch, '#38bdf8', 'rgba(56,189,248,0.14)'],
   [ovT('brake_letter'), cur.brake, cur.abs_active ? '#facc15' : '#f43f5e', 'rgba(244,63,94,0.14)'],
   [ovT('throttle_letter'), cur.throttle, '#22c55e', 'rgba(34,197,94,0.14)']].forEach(([lbl, val, col, bg], idx) => {{
    const cx = bx + idx * colW + (colW - barW) / 2;
    roundRect(cx, topY, barW, barH, barW / 2);
    ctx.fillStyle = bg; ctx.fill();
    const fh = Math.max(0, Math.min(1, val)) * barH;
    if (fh > 2) {{
      roundRect(cx, topY + barH - fh, barW, fh, barW / 2);
      ctx.fillStyle = col; ctx.fill();
    }}
    ctx.fillStyle = val > 0.04 ? '#f8fafc' : '#64748b';
    ctx.font = `700 ${{Math.round(9*s)}}px "Google Sans", sans-serif`;
    ctx.textAlign = 'center';
    ctx.fillText(String(Math.round(val*100)), cx + barW/2, topY - 3*s);
    ctx.fillStyle = '#94a3b8';
    ctx.fillText(lbl, cx + barW/2, topY + barH + 11*s);
  }});

  // RPM Arc + Gear
  const rx = bx + bw + 10*s, rw = w * 0.175;
  const rcx = rx + rw/2, rcy = h/2 + 2*s, rad = Math.min(rw, h - 18*s) * 0.44;
  const startA = (150) * Math.PI / 180, spanA = (240) * Math.PI / 180;
  ctx.lineCap = 'round';
  ctx.beginPath(); ctx.arc(rcx, rcy, rad, startA, startA + spanA);
  ctx.strokeStyle = 'rgba(255,255,255,0.12)'; ctx.lineWidth = 5*s; ctx.stroke();
  const rpmRatio = Math.max(0, Math.min(1, cur.rpm / Math.max(1000, cur.rpm_redline)));
  const rpmCol = cur.rpm >= cur.rpm_redline * 0.96 ? '#ef4444' : (cur.rpm >= cur.rpm_shift ? '#f59e0b' : '#38bdf8');
  if (rpmRatio > 0.01) {{
    ctx.beginPath(); ctx.arc(rcx, rcy, rad, startA, startA + spanA * rpmRatio);
    ctx.strokeStyle = rpmCol; ctx.lineWidth = 5*s; ctx.stroke();
  }}
  const gTxt = cur.gear > 0 ? String(cur.gear) : (cur.gear === -1 ? 'R' : 'N');
  ctx.fillStyle = '#ffffff'; ctx.font = `700 ${{Math.round(24*s)}}px "Google Sans", sans-serif`;
  ctx.textAlign = 'center'; ctx.fillText(gTxt, rcx, rcy + 4*s);
  ctx.fillStyle = '#cbd5e1'; ctx.font = `700 ${{Math.round(11*s)}}px "Google Sans", sans-serif`;
  ctx.fillText(String(Math.round(cur.speed_kph)), rcx, rcy + 18*s);
  ctx.fillStyle = '#64748b'; ctx.font = `600 ${{Math.round(8*s)}}px "Google Sans", sans-serif`;
  ctx.fillText(ovT('speed_unit'), rcx, rcy + 27*s);

  // Steering wheel (real wheel SVG with vector fallback)
  const sx = rx + rw + 6*s, sw = Math.max(46, w - sx - pad);
  const scx = sx + sw/2, scy = h/2 - 4*s, srad = Math.min(sw, h - 22*s) * 0.45;
  const ang = -cur.steering_rad;
  const clampedAng = Math.max(-2.79, Math.min(2.79, ang));
  if (Math.abs(clampedAng) > 0.025) {{
    ctx.beginPath();
    ctx.arc(scx, scy, srad + 2.5*s, -Math.PI/2, -Math.PI/2 + clampedAng, clampedAng < 0);
    ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 2.6*s; ctx.stroke();
  }}
  const wModel = cur.wheel_model || 'generic_gt';
  if (!window._apexWheelCache) window._apexWheelCache = {{}};
  let wImg = window._apexWheelCache[wModel];
  if (!wImg) {{
    wImg = new Image();
    wImg.src = `${{ASSET_BASE}}/wheels/${{encodeURIComponent(wModel)}}.png`;
    window._apexWheelCache[wModel] = wImg;
  }}
  ctx.save(); ctx.translate(scx, scy); ctx.rotate(ang);
  if (wImg.complete && wImg.naturalWidth > 0) {{
    ctx.drawImage(wImg, -srad, -srad, srad * 2, srad * 2);
  }} else {{
    ctx.beginPath(); ctx.arc(0, 0, srad, 0, Math.PI*2);
    ctx.fillStyle = 'rgba(13,18,27,0.92)'; ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.18)'; ctx.lineWidth = 3.5*s; ctx.stroke();
    ctx.strokeStyle = '#cbd5e1'; ctx.lineWidth = 2.6*s;
    ctx.beginPath(); ctx.moveTo(-srad*0.75, 0); ctx.lineTo(srad*0.75, 0); ctx.moveTo(0, 0); ctx.lineTo(0, srad*0.72); ctx.stroke();
    ctx.fillStyle = '#f59e0b'; roundRect(-3*s, -srad - 2*s, 6*s, 5*s, 2); ctx.fill();
    ctx.fillStyle = '#38bdf8'; ctx.beginPath(); ctx.arc(0, 0, 3.8*s, 0, Math.PI*2); ctx.fill();
  }}
  ctx.restore();
  const deg = Math.round(ang * 180 / Math.PI);
  ctx.fillStyle = '#94a3b8'; ctx.font = `600 ${{Math.round(9*s)}}px "Google Sans", sans-serif`;
  ctx.textAlign = 'center'; ctx.fillText(`${{deg >= 0 ? '+' : ''}}${{deg}}°`, scx, scy + srad + 12*s);
}}

function seedPreviewSamples() {{
  if (samples.length > 0) return;
  for (let i = 0; i < MAX_S; i++) {{
    const p = i / MAX_S;
    let t = 0.0, b = 0.0, abs = false;
    if (p < 0.25) {{ t = 1.0; }}
    else if (p < 0.35) {{ t = Math.max(0, 1 - (p - 0.25) * 12); b = Math.min(0.92, (p - 0.25) * 11); abs = b > 0.8; }}
    else if (p < 0.62) {{ b = Math.max(0, 0.92 * (1 - (p - 0.35) / 0.27)); }}
    else {{ t = Math.min(1.0, (p - 0.62) / 0.22); }}
    samples.push({{t, b, c: 0, abs}});
  }}
}}

function onState(st) {{
  cur = st;
  if (cur && (cur.connected || PREVIEW)) {{
    if ((PREVIEW || cur.preview) && samples.length === 0) seedPreviewSamples();
    samples.push({{t: cur.throttle, b: cur.brake, c: cur.clutch, abs: cur.abs_active}});
    if (samples.length > MAX_S) samples.shift();
  }} else {{
    samples.length = 0;
  }}
  draw();
}}
function onDisconnect() {{
  cur = null;
  samples.length = 0;
  draw();
}}
window.addEventListener('resize', draw);
new ResizeObserver(draw).observe(cv);
startLoop(onState, onDisconnect, 33);
</script></body></html>"""


def _html_spotter(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
.wrap {{ width:100%; height:100%; display:flex; align-items:center; justify-content:space-between; padding:4px 8px; }}
.side {{ display:flex; gap:4px; align-items:center; height:100%; min-width:34px; }}
.bar {{ width:11px; height:92%; border-radius:6px; border:2px solid #0b0e14; }}
.bar.sm {{ width:9px; height:76%; }}
.bar.amber {{ background:#f59e0b; }}
.bar.red {{ background:#ef4444; }}
.pill {{ min-width:170px; height:36px; border-radius:7px; border:2px solid #0b0e14; display:flex; align-items:center; justify-content:space-between; padding:0 14px; font-size:15px; font-weight:700; }}
.pill.hold {{ background:#ef4444; color:#fff; }}
.pill.caution {{ background:#facc15; color:#111; }}
.pill.clear {{ background:#4ade80; color:#111; }}
</style></head><body><div id="wrap" class="wrap hidden"></div><script>
{_shared_js_helpers(api_base, asset_base)}
const el = document.getElementById('wrap');
function hideOverlay() {{
  el.className = 'wrap hidden';
}}
function renderState(st) {{
  const lr = st.car_left_right || 0;
  const showL = [2,4,5].includes(lr), showR = [3,4,6].includes(lr);
  const twoL = lr === 5 || lr === 4, twoR = lr === 6 || lr === 4;
  const active = (st.connected && st.is_on_track && (showL || showR || st.rejoin_active)) || PREVIEW;
  if (!active) {{ hideOverlay(); return; }}
  el.className = 'wrap visible';
  const col = (lr === 4 || lr === 5 || lr === 6) ? 'red' : 'amber';
  const leftHtml = showL ? `<div class="bar ${{col}}"></div>${{twoL ? `<div class="bar sm ${{col}}"></div>` : ''}}` : '';
  const rightHtml = showR ? `${{twoR ? `<div class="bar sm ${{col}}"></div>` : ''}}<div class="bar ${{col}}"></div>` : '';
  let mid = '';
  if (st.rejoin_active || PREVIEW) {{
    const rs = st.rejoin_active ? st.rejoin_status : 'caution';
    const lbl = ovRejoinLabel(rs);
    const gap = ovRejoinGap(st.rejoin_gap_sec !== null ? st.rejoin_gap_sec : (PREVIEW ? 2.4 : null));
    mid = `<div class="pill ${{rs}}"><span>${{lbl}}</span><span>${{gap}}</span></div>`;
  }}
  el.innerHTML = `<div class="side">${{leftHtml}}</div><div>${{mid}}</div><div class="side" style="justify-content:flex-end">${{rightHtml}}</div>`;
}}
startLoop(renderState, hideOverlay, 60);
</script></body></html>"""


def _html_index(port: int) -> str:
    rows = "".join(
        f"<li><b>{label}</b> — <code>http://127.0.0.1:{port}/overlay/{oid}</code> ({w}×{h})</li>"
        for oid, label, w, h in OBS_OVERLAY_SPECS
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Apex AI — OBS Overlays</title>"
        "<style>body{background:#0e1217;color:#eef3f8;font-family:Segoe UI,sans-serif;padding:24px;} "
        "code{background:#18202a;color:#56c8ff;padding:3px 7px;border-radius:4px;} li{margin:10px 0;}</style>"
        f"</head><body><h2>Apex AI — OBS Studio Browser Sources</h2><ul>{rows}</ul>"
        "<p style='color:#94a3b8'>Dica: adicione <code>?preview=1</code> na URL para testar no OBS com o jogo fechado.</p>"
        "</body></html>"
    )


def _html_radar(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
canvas {{ width:100%; height:100%; display:block; }}
</style></head><body><canvas id="c"></canvas><script>
{_shared_js_helpers(api_base, asset_base)}
const cv = document.getElementById('c');
const ctx = cv.getContext('2d');
function drawCar(cx, cy, cw, ch, cTop, cBot, brd, isPlayer) {{
  const x = cx - cw/2, y = cy - ch/2, r = cw * 0.28;
  ctx.save();
  ctx.fillStyle = 'rgba(0,0,0,0.45)';
  ctx.beginPath(); ctx.roundRect(x, y+1.8, cw, ch, r); ctx.fill();
  const g = ctx.createLinearGradient(x, y, x+cw, y+ch);
  g.addColorStop(0, cTop); g.addColorStop(1, cBot);
  ctx.fillStyle = g; ctx.strokeStyle = brd; ctx.lineWidth = isPlayer ? 2.2 : 1.9;
  ctx.beginPath(); ctx.roundRect(x, y, cw, ch, r); ctx.fill(); ctx.stroke();
  ctx.fillStyle = isPlayer ? 'rgba(224,242,254,0.58)' : 'rgba(12,22,36,0.52)';
  ctx.beginPath(); ctx.roundRect(cx-cw*0.32, cy-ch*0.26, cw*0.64, ch*0.22, cw*0.10); ctx.fill();
  ctx.restore();
}}
function drawCone(cx, cy, inner, reach, hh, side, danger) {{
  const s = side === 'left' ? -1 : 1;
  const bx = cx + s*inner, mx = bx + s*reach*0.56, tx = bx + s*reach;
  const g = ctx.createLinearGradient(bx, cy, tx, cy);
  if (danger) {{
    g.addColorStop(0, 'rgba(239,68,68,0.68)'); g.addColorStop(0.55, 'rgba(244,63,94,0.46)'); g.addColorStop(1, 'rgba(239,68,68,0.06)');
  }} else {{
    g.addColorStop(0, 'rgba(245,158,11,0.60)'); g.addColorStop(0.55, 'rgba(239,68,68,0.34)'); g.addColorStop(1, 'rgba(245,158,11,0.05)');
  }}
  ctx.fillStyle = g; ctx.beginPath();
  ctx.moveTo(bx, cy-hh*0.28); ctx.lineTo(mx, cy-hh); ctx.lineTo(tx, cy); ctx.lineTo(mx, cy+hh); ctx.lineTo(bx, cy+hh*0.28);
  ctx.closePath(); ctx.fill();
}}
function renderState(st) {{
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth || 260, h = cv.clientHeight || 260;
  const rw = Math.round(w * dpr), rh = Math.round(h * dpr);
  if (cv.width !== rw || cv.height !== rh) {{ cv.width = rw; cv.height = rh; }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const lr = st.car_left_right || 0;
  let wl = [2,4,5].includes(lr), wr = [3,4,6].includes(lr);
  let dl = [4,5].includes(lr), dr = [4,6].includes(lr);
  const blips = [];
  if (PREVIEW && (!st.connected || !st.is_on_track)) {{
    wl = true; wr = true; dl = true; dr = false;
    blips.push({{side:'left', lane:1, gap:0.06, sev:'danger'}});
    blips.push({{side:'right', lane:1, gap:0.14, sev:'near'}});
  }} else {{
    if (!st.connected || !st.is_on_track) return;
    if (lr === 2) blips.push({{side:'left', lane:1, gap:0, sev:'danger'}});
    else if (lr === 3) blips.push({{side:'right', lane:1, gap:0, sev:'danger'}});
    else if (lr === 4) {{ blips.push({{side:'left', lane:1, gap:0, sev:'danger'}}); blips.push({{side:'right', lane:1, gap:0, sev:'danger'}}); }}
    else if (lr === 5) {{ blips.push({{side:'left', lane:1, gap:0, sev:'danger'}}); blips.push({{side:'left', lane:2, gap:-0.06, sev:'danger'}}); }}
    else if (lr === 6) {{ blips.push({{side:'right', lane:1, gap:0, sev:'danger'}}); blips.push({{side:'right', lane:2, gap:-0.06, sev:'danger'}}); }}
    const near = (st.relative||[]).filter(r => !r.is_player && !r.in_pit && !r.towing && r.gap_player !== null && Math.abs(r.gap_player) <= 1.2)
      .sort((a,b) => Math.abs(a.gap_player) - Math.abs(b.gap_player));
    let skip = lr === 2 || lr === 3 ? 1 : ([4,5,6].includes(lr) ? 2 : 0);
    near.slice(0,4).forEach((r, idx) => {{
      const g = r.gap_player, ag = Math.abs(g);
      if (skip > 0 && ag < 0.35) {{ skip--; return; }}
      const sev = ag < 0.2 ? 'danger' : (ag <= 0.5 ? 'near' : 'far');
      let side = ag < 0.22 || ag >= 0.45 ? 'center' : ((wl && !wr) ? 'right' : ((wr && !wl) ? 'left' : (idx%2===0 ? 'left' : 'right')));
      blips.push({{side, lane:1, gap:g, sev}});
    }});
  }}
  if (!blips.length && !wl && !wr) return;
  ctx.globalAlpha = 0.85;
  const cx = w/2, cy = h/2, sc = Math.min(w, h)/260, cw = 34*sc, ch = 66*sc;
  if (wl) drawCone(cx, cy, cw*0.56, 88*sc, 92*sc, 'left', dl);
  if (wr) drawCone(cx, cy, cw*0.56, 88*sc, 92*sc, 'right', dr);
  blips.forEach(b => {{
    let by = cy - Math.max(-1, Math.min(1, b.gap/1.2)) * (h*0.34);
    let bx = cx;
    if (b.side === 'left') bx = cx - (cw*1.18 + (b.lane-1)*cw*1.12);
    else if (b.side === 'right') bx = cx + (cw*1.18 + (b.lane-1)*cw*1.12);
    else if (Math.abs(by-cy) < ch*1.05) by = b.gap >= 0 ? cy - ch*1.12 : cy + ch*1.12;
    const cols = b.sev==='danger' ? ['#f87171','#dc2626','#450a0a'] : (b.sev==='near' ? ['#fbbf24','#d97706','#451a03'] : ['#ffffff','#cbd5e1','#1e293b']);
    drawCar(bx, by, cw*0.96, ch*0.96, cols[0], cols[1], cols[2], false);
    // overlays/cor-com-sinal: a distancia tambem vai escrita sobre o carro
    const mark = OV.radar_marks[b.sev] || '';
    if (mark) {{
      ctx.fillStyle = b.sev === 'danger' ? '#ffffff' : '#111827';
      ctx.font = `700 ${{Math.max(9, Math.round(cw*0.62))}}px "Google Sans", sans-serif`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(mark, bx, by);
    }}
  }});
  drawCar(cx, cy, cw, ch, '#38bdf8', '#0284c7', '#082f49', true);
}}
startLoop(renderState, () => ctx.clearRect(0, 0, cv.width, cv.height), 33);
</script></body></html>"""


def _html_pit_lane(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
.card {{
  width:100%; height:100%; padding:8px 12px; border-radius:9px;
  background:rgba(12,16,22,0.92); border:1.5px solid #2b3849;
  display:flex; flex-direction:column; justify-content:space-between;
}}
.card.over {{ background:rgba(127,29,29,0.94); border-color:#ef4444; }}
.top {{ display:flex; align-items:center; justify-content:space-between; }}
.spd {{ font-size:20px; font-weight:700; color:#f8fafc; }}
.spd span {{ font-size:11px; color:#94a3b8; font-weight:500; margin-left:4px; }}
.badge {{ padding:3px 10px; border-radius:5px; font-size:10px; font-weight:700; border:1px solid #22c55e; background:#14532d; color:#86efac; }}
.badge.off {{ border-color:#f59e0b; background:#451a03; color:#fde68a; }}
.badge.over {{ border-color:#ef4444; background:#7f1d1d; color:#fecaca; }}
.rep {{ font-size:11px; font-weight:700; color:#94a3b8; min-width:96px; text-align:right; }}
.bar {{ position:relative; height:12px; background:rgba(30,41,59,0.9); border-radius:6px; overflow:hidden; }}
.fill {{ height:100%; background:linear-gradient(90deg,#0ea5e9,#22c55e); border-radius:6px; }}
.fill.over {{ background:linear-gradient(90deg,#f59e0b,#ef4444); }}
.lim {{ position:absolute; top:0; bottom:0; width:2px; background:#f8fafc; left:86.95%; }}
.ftr {{ display:flex; justify-content:space-between; font-size:9px; color:#94a3b8; }}
</style></head><body><div id="box" class="card hidden">
  <div class="top">
    <div class="spd" id="spd">0<span>{ovt.pit_limit_text(60)}</span></div>
    <div class="badge" id="bdg">{ovt.LABELS["limiter_on"]}</div>
    <div class="rep" id="rep">{ovt.LABELS["no_repairs"]}</div>
  </div>
  <div class="bar" id="bar"><div class="fill" id="fill" style="width:0%"></div><div class="lim"></div></div>
  <div class="ftr"><span id="fl">{ovt.LABELS["pit_road"]}</span><span id="fr">{ovt.pit_limit_footer(60)}</span></div>
</div><script>
{_shared_js_helpers(api_base, asset_base)}
const box=document.getElementById('box'), spd=document.getElementById('spd'), bdg=document.getElementById('bdg'),
      rep=document.getElementById('rep'), fill=document.getElementById('fill'), fl=document.getElementById('fl'), fr=document.getElementById('fr'), bar=document.getElementById('bar');
let stallSince = null, stopSec = 0;
function stopSeconds(st) {{
  if (st.connected && st.in_pit_stall) {{
    if (stallSince === null) stallSince = Date.now();
    stopSec = (Date.now() - stallSince) / 1000;
  }} else {{
    stallSince = null;
    if (!st.on_pit_road) stopSec = 0;
  }}
  return stopSec;
}}
function renderState(st) {{
  const stop = stopSeconds(st);
  const inPit = st.connected && (st.on_pit_road || st.in_pit_stall);
  if (!inPit && !PREVIEW) {{ box.className='card hidden'; return; }}
  const s = inPit ? (st.speed_kph || 0) : 58;
  // overlays/pit-lane-excesso: sem limite da pista, 60 km/h suposto e escrito como suposto
  const limRaw = inPit ? st.pit_speed_limit_kph : 60;
  const lim = ovPitLimit(limRaw)[0];
  const limOn = inPit ? !!st.pit_limiter_on : true;
  const repReq = inPit ? (st.pit_repair_left_sec || 0) : 0;
  const repOpt = inPit ? (st.pit_opt_repair_left_sec || 0) : 12;
  // overlays/pit-lane-excesso: no jogo que nao informa limite nenhum, nao ha limite, excesso nem barra dele
  const hasLim = ovHas(st, 'pit.speed_limit');
  const over = hasLim && s > lim + 2;
  box.className = over ? 'card visible over' : 'card visible';
  spd.innerHTML = `${{ovNum(s, 0)}}<span>${{hasLim ? ovPitLimitText(limRaw) : ovT('speed_unit')}}</span>`;
  bdg.textContent = limOn ? ovT('limiter_on') : ovT('limiter_off');
  bdg.className = limOn ? 'badge' : (over ? 'badge off over' : 'badge off');
  if (!ovHas(st, 'pit.repair_time')) {{ rep.textContent = stop > 0.05 ? ovRepair('stop', stop) : ''; rep.style.color='#38bdf8'; }}
  else if (repReq > 0) {{ rep.textContent=ovRepair('required', repReq); rep.style.color='#f87171'; }}
  else if (repOpt > 0) {{ rep.textContent=ovRepair('optional', repOpt); rep.style.color='#fbbf24'; }}
  else {{ rep.textContent=ovT('no_repairs'); rep.style.color='#94a3b8'; }}
  bar.style.visibility = hasLim ? 'visible' : 'hidden';
  fill.style.width = `${{Math.max(0,Math.min(100,(s/(lim*1.15))*100))}}%`;
  fill.className = over ? 'fill over' : 'fill';
  fl.textContent = (inPit && st.in_pit_stall) ? ovT('in_stall') : ovT('pit_road');
  fr.textContent = hasLim ? ovPitLimitFooter(limRaw) : '';
}}
startLoop(renderState, () => box.className='card hidden', 50);
</script></body></html>"""


def _html_delta_bar(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
.card {{
  width:100%; height:100%; padding:6px 12px; border-radius:9px;
  background:rgba(12,16,22,0.92); border:1.5px solid #2c394b;
  display:flex; flex-direction:column; justify-content:space-between;
}}
.val {{ font-size:21px; font-weight:700; text-align:center; line-height:1.1; }}
.bar {{ position:relative; height:11px; background:rgba(30,41,59,0.9); border-radius:6px; overflow:hidden; }}
.fill {{ position:absolute; top:0; bottom:0; border-radius:4px; }}
.mid {{ position:absolute; left:50%; top:0; bottom:0; width:2px; background:#f8fafc; transform:translateX(-1px); }}
.ftr {{ display:flex; justify-content:space-between; font-size:10px; color:#cbd5e1; }}
</style></head><body><div id="box" class="card hidden">
  <div class="val" id="val">{ovt.NO_DATA}</div>
  <div class="bar"><div class="fill" id="fill"></div><div class="mid"></div></div>
  <div class="ftr"><span id="best">{ovt.LABELS["no_delta"]}</span><span id="opt"></span></div>
</div><script>
{_shared_js_helpers(api_base, asset_base)}
const box=document.getElementById('box'), val=document.getElementById('val'), fill=document.getElementById('fill'),
      best=document.getElementById('best'), opt=document.getElementById('opt');
function renderState(st) {{
  const live = st.connected && st.is_on_track;
  if (!live && !PREVIEW) {{ box.className='card hidden'; return; }}
  const d = live ? st.delta_best_sec : -0.342;
  const hasOpt = ovHas(st, 'delta_optimal');
  const o = !hasOpt ? null : (live ? st.delta_opt_sec : -0.118);
  const fast = d !== null && d !== undefined && d <= 0;
  const slow = d !== null && d !== undefined && d > 0;
  box.className = 'card visible';
  box.style.borderColor = fast ? '#22c55e' : (slow ? '#ef4444' : '#2c394b');
  val.textContent = ovDelta(d);
  val.style.color = fast ? '#4ade80' : (slow ? '#f87171' : '#94a3b8');
  if (d !== null && d !== undefined) {{
    const mag = Math.min(50, Math.abs(d)/1.5*50);
    fill.style.background = fast ? '#22c55e' : '#ef4444';
    fill.style.width = `${{mag}}%`;
    fill.style.left = fast ? `${{50-mag}}%` : '50%';
  }} else {{ fill.style.width='0%'; }}
  // overlays/vazio-unico: sem nenhum delta, o rodape diz o motivo
  const noDelta = !ovIsNum(d) && !ovIsNum(o);
  best.textContent = noDelta ? ovT('no_delta') : ovDeltaFooter('best', d);
  opt.textContent = (noDelta || !hasOpt) ? '' : ovDeltaFooter('optimal', o);
}}
startLoop(renderState, () => box.className='card hidden', 50);
</script></body></html>"""


def _html_mini_fuel(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
.card {{
  width:100%; height:100%; padding:8px 12px; border-radius:9px;
  background:rgba(12,16,22,0.92); border:1.5px solid #2b3849;
  display:flex; flex-direction:column; justify-content:space-between;
}}
.row {{ display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; }}
.k {{ font-size:9px; font-weight:700; color:#8ba0b8; }}
.v {{ font-size:17px; font-weight:700; color:#f8fafc; }}
.c {{ text-align:center; }} .r {{ text-align:right; }}
.ftr {{ border-top:1px solid rgba(45,58,76,0.8); padding-top:4px; display:flex; justify-content:space-between; font-size:10px; }}
</style></head><body><div id="box" class="card hidden">
  <div class="row">
    <div><div class="k">{ovt.LABELS["tank"]}</div><div class="v" id="tank">{ovt.NO_DATA}</div></div>
    <div class="c"><div class="k" id="autoK">{ovt.LABELS["range"]}</div><div class="v" id="auto" style="color:{ovt.NEUTRAL_COLOR}">{ovt.NO_DATA}</div></div>
    <div class="r"><div class="k">{ovt.LABELS["margin"]}</div><div class="v" id="marg" style="color:{ovt.NEUTRAL_COLOR}">{ovt.NO_DATA}</div></div>
  </div>
  <div class="ftr"><span id="pit" style="font-weight:700;color:#64748b">{ovt.box_fuel_text(None)}</span><span id="avg" style="color:#94a3b8">{ovt.fuel_avg_text(None)}</span></div>
</div><script>
{_shared_js_helpers(api_base, asset_base)}
const box=document.getElementById('box'), tank=document.getElementById('tank'), auto=document.getElementById('auto'),
      marg=document.getElementById('marg'), pit=document.getElementById('pit'), avg=document.getElementById('avg'),
      autoK=document.getElementById('autoK');
function renderState(st) {{
  const live = st.connected && st.is_on_track;
  if (!live && !PREVIEW) {{ box.className='card hidden'; return; }}
  const lvl = live ? (st.fuel_level_l||0) : 18.4;
  const lapsRem = live ? st.fuel_laps_rem : 6.5;
  const m = live ? st.fuel_margin_laps : 1.5;
  const pitFuel = live ? (st.pit_sv_fuel_l||0) : 12.0;
  const avgL = live ? st.fuel_avg_l : 2.85;
  box.className = 'card visible';
  tank.textContent = ovTank(lvl);
  auto.textContent = ovRange(lapsRem);
  autoK.textContent = ovRangeLabel(st.range_limit);
  auto.style.color = ovIsNum(lapsRem) ? '#38bdf8' : ovColor('neutral');
  // overlays/gap-margem-tendencia: uma faixa de cor so para a margem, igual no cartao e no nativo
  const critical = live && !ovIsNum(m) && st.fuel_critical;
  const tone = critical ? 'bad' : ovMarginTone(m);
  marg.textContent = critical ? ovT('critical') : ovMargin(m);
  marg.style.color = ovColor(tone);
  box.style.borderColor = {{ ok: '#22c55e', warn: '#f59e0b', bad: '#ef4444' }}[tone] || '#2b3849';
  // overlays/energia-virtual: sem plano de box no jogo, o lugar e da energia (ou de ninguem)
  const hasPlan = ovHas(st, 'pit.commands');
  pit.textContent = hasPlan ? ovBoxFuel(pitFuel) : ovEnergy(st.energy_pct, st.energy_laps);
  pit.style.color = hasPlan ? (pitFuel > 0.05 ? '#fbbf24' : '#64748b') : '#7dd3fc';
  avg.textContent = ovFuelAvg(avgL);
}}
startLoop(renderState, () => box.className='card hidden', 200);
</script></body></html>"""


def _html_track_map(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
canvas {{ width:100%; height:100%; display:block; }}
</style></head><body><canvas id="c"></canvas><script>
{_shared_js_helpers(api_base, asset_base)}
const cv = document.getElementById('c'), ctx = cv.getContext('2d');
// overlays/mapa-mesma-orientacao: valor de MAP_FLIP_Y em src/telemetry/track_map.py; nao mude aqui
const MAP_FLIP_Y = {json.dumps(MAP_FLIP_Y)};
const mapY = y => MAP_FLIP_Y ? 1 - y : y;
let trackPts = [], lastTrack = '', isPreset = false, lastFetchTs = 0;
async function ensureMap(trackName) {{
  const now = Date.now();
  // O mapa gravado na 1a volta substitui o desenho provisorio: confere de novo a cada 30 s
  const need = trackName !== lastTrack || trackPts.length < 20 || isPreset || (now - lastFetchTs) > 30000;
  if (!need || (now - lastFetchTs) < 1500) return;
  lastFetchTs = now;
  lastTrack = trackName || '';
  try {{
    const r = await fetch(`${{API_BASE}}/api/track_map${{PREVIEW ? '?preview=1' : ''}}`, {{cache:'no-store'}});
    if (r.ok) {{
      const d = await r.json();
      if (Array.isArray(d.points) && d.points.length > 20) {{ trackPts = d.points; isPreset = !!d.is_preset; }}
      else {{ trackPts = []; isPreset = false; }}
    }}
  }} catch (_e) {{}}
}}
function samplePt(pts, pct) {{
  const n = pts.length; if (!n) return [0.5, 0.5];
  const f = (((pct % 1) + 1) % 1) * n, i0 = Math.floor(f) % n, i1 = (i0 + 1) % n, t = f - Math.floor(f);
  return [pts[i0][0] + t*(pts[i1][0]-pts[i0][0]), pts[i0][1] + t*(pts[i1][1]-pts[i0][1])];
}}
async function renderState(st) {{
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth || 320, h = cv.clientHeight || 260;
  const rw = Math.round(w*dpr), rh = Math.round(h*dpr);
  if (cv.width !== rw || cv.height !== rh) {{ cv.width = rw; cv.height = rh; }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const live = st.connected && st.is_on_track;
  if (!live && !PREVIEW) return;
  await ensureMap(live ? st.track_name : 'Interlagos');
  if (trackPts.length < 20) return;
  const sc = Math.max(0.75, Math.min(1.5, Math.min(w/320, h/250)));
  ctx.fillStyle = 'rgba(14,19,27,0.90)'; ctx.strokeStyle = '#243142'; ctx.lineWidth = 1.2;
  ctx.beginPath(); ctx.roundRect(1, 1, w-2, h-2, 8*sc); ctx.fill(); ctx.stroke();
  const pillH = 24*sc, pad = 14*sc;
  const ms = Math.max(60, Math.min(w-pad*2, h-pad*1.5-pillH-6*sc));
  const ox = (w-ms)/2, oy = pad*0.7 + ((h-pillH-pad*1.6)-ms)/2;
  const mp = pt => [ox + pt[0]*ms, oy + mapY(pt[1])*ms];
  ctx.lineCap='round'; ctx.lineJoin='round';
  ctx.beginPath(); trackPts.forEach((pt,i) => {{ const [x,y]=mp(pt); i?ctx.lineTo(x,y):ctx.moveTo(x,y); }}); ctx.closePath();
  ctx.strokeStyle='#0f172a'; ctx.lineWidth=9*sc; ctx.stroke();
  ctx.strokeStyle='#475569'; ctx.lineWidth=5.5*sc; ctx.stroke();
  ctx.strokeStyle='#94a3b8'; ctx.lineWidth=1.6*sc; ctx.stroke();
  const s0=mp(trackPts[0]), s1=mp(trackPts[1]);
  const dx=s1[0]-s0[0], dy=s1[1]-s0[1], dl=Math.hypot(dx,dy)||1, nx=-dy/dl, ny=dx/dl;
  ctx.strokeStyle='#f8fafc'; ctx.lineWidth=2.4*sc;
  ctx.beginPath(); ctx.moveTo(s0[0]-nx*7*sc, s0[1]-ny*7*sc); ctx.lineTo(s0[0]+nx*7*sc, s0[1]+ny*7*sc); ctx.stroke();
  const proj = st.pit_exit_projection || (PREVIEW ? {{exit_lap_dist_pct:0.29, projected_position:6, gap_ahead_sec:2.4, traffic_status:'AR LIMPO'}} : null);
  if (proj && proj.exit_lap_dist_pct !== undefined) {{
    const [gx,gy] = mp(samplePt(trackPts, proj.exit_lap_dist_pct));
    const clean = proj.traffic_status === 'AR LIMPO';
    ctx.save(); ctx.setLineDash([4*sc,3*sc]);
    ctx.strokeStyle = clean ? '#22c55e' : '#f59e0b'; ctx.lineWidth = 1.8*sc;
    ctx.beginPath(); ctx.arc(gx, gy, 8*sc, 0, Math.PI*2); ctx.stroke();
    ctx.restore();
  }}
  (st.relative || []).forEach(r => {{
    if (r.is_player || r.towing || r.dist_pct === undefined || r.dist_pct < 0) return;
    const [rx,ry] = mp(samplePt(trackPts, r.dist_pct));
    ctx.globalAlpha = r.in_pit ? 0.42 : 0.92;
    ctx.fillStyle = r.class_color || '#e2e8f0';
    ctx.beginPath(); ctx.arc(rx, ry, 4.3*sc, 0, Math.PI*2); ctx.fill();
  }});
  ctx.globalAlpha = 1;
  const [px,py] = mp(samplePt(trackPts, live ? (st.player_dist_pct||0) : 0.56));
  ctx.fillStyle = 'rgba(56,189,248,0.32)'; ctx.beginPath(); ctx.arc(px, py, 9.5*sc, 0, Math.PI*2); ctx.fill();
  ctx.fillStyle = '#38bdf8'; ctx.strokeStyle='#fff'; ctx.lineWidth=1.8;
  ctx.beginPath(); ctx.arc(px, py, 5.5*sc, 0, Math.PI*2); ctx.fill(); ctx.stroke();
  const pr = [10*sc, h-pillH-6*sc, w-20*sc, pillH];
  const clean = proj ? proj.traffic_status === 'AR LIMPO' : true;
  ctx.fillStyle = proj ? (clean ? 'rgba(16,40,28,0.92)' : 'rgba(56,36,12,0.92)') : 'rgba(22,30,42,0.9)';
  ctx.strokeStyle = proj ? (clean ? '#22c55e' : '#f59e0b') : '#334155'; ctx.lineWidth = 1.2;
  ctx.beginPath(); ctx.roundRect(pr[0], pr[1], pr[2], pr[3], 6*sc); ctx.fill(); ctx.stroke();
  ctx.fillStyle = proj ? (clean ? '#86efac' : '#fde68a') : '#cbd5e1';
  ctx.font = `700 ${{Math.round(10*sc)}}px 'Google Sans', sans-serif`; ctx.textAlign='center'; ctx.textBaseline='middle';
  let gTxt = '';
  if (proj) {{
    if (proj.traffic_status === 'TRÁFEGO') {{
      const cands = [];
      if (proj.gap_ahead_sec !== null && proj.gap_ahead_sec !== undefined) cands.push([proj.gap_ahead_sec, ' ' + ovGapSeconds(proj.gap_ahead_sec)]);
      if (proj.gap_behind_sec !== null && proj.gap_behind_sec !== undefined) cands.push([proj.gap_behind_sec, ' ' + ovGapSeconds(-proj.gap_behind_sec)]);
      cands.sort((a,b) => a[0]-b[0]);
      if (cands.length && cands[0][0] < 50) gTxt = cands[0][1];
    }} else if (proj.gap_ahead_sec !== null && proj.gap_ahead_sec !== undefined && proj.gap_ahead_sec < 50) {{
      gTxt = ' ' + ovGapSeconds(proj.gap_ahead_sec);
    }}
  }}
  const txt = proj ? `BOX → P${{proj.projected_position}} · ${{proj.traffic_status}}${{gTxt}}` : (st.track_name || 'INTERLAGOS').toUpperCase();
  ctx.fillText(txt, w/2, pr[1]+pr[3]/2);
}}
startLoop(renderState, () => ctx.clearRect(0, 0, cv.width, cv.height), 200);
</script></body></html>"""


def _html_apex_ai(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Apex AI — Legenda do Rádio</title><style>
{_shared_css(asset_base)}
.wrap {{
  width: 100%; height: 100%;
  display: flex; align-items: center; gap: 12px;
  padding: 6px 8px;
}}
.orb-box {{
  position: relative;
  width: 92px; height: 92px;
  flex: 0 0 92px;
  display: flex; align-items: center; justify-content: center;
}}
#orb {{
  width: 92px; height: 92px; display: block;
}}
.card {{
  flex: 1 1 auto; min-width: 0;
  max-width: 560px;
  background: rgba(10, 14, 22, 0.88);
  border: 1px solid rgba(56, 189, 248, 0.34);
  border-radius: 16px;
  padding: 9px 13px;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.48), inset 0 1px 0 rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(10px);
  display: flex; flex-direction: column; gap: 5px;
  transition: opacity 0.28s ease, transform 0.28s ease, border-color 0.22s ease, max-width 0.32s ease, padding 0.28s ease;
}}
.wrap.compact .card {{
  flex: 0 0 auto;
  max-width: 300px;
  padding: 7px 12px;
  border-radius: 999px;
}}
.wrap.compact .body,
.wrap.nocap .body,
.wrap.compact .action-chip {{
  display: none;
}}
.head {{
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
}}
.brand {{
  display: flex; align-items: center; gap: 7px; min-width: 0;
}}
.title {{
  font-size: 11px; font-weight: 700; letter-spacing: 0.1em; color: #f8fafc;
  white-space: nowrap;
}}
.pill {{
  font-size: 9.5px; font-weight: 700; letter-spacing: 0.08em;
  padding: 2px 7px; border-radius: 999px;
  background: rgba(56, 189, 248, 0.16);
  color: #7dd3fc;
  border: 1px solid rgba(56, 189, 248, 0.36);
  white-space: nowrap;
  transition: background 0.2s ease, color 0.2s ease, border-color 0.2s ease;
}}
.eq {{
  display: flex; align-items: center; gap: 2.5px; height: 14px; flex: 0 0 auto;
}}
.eq i {{
  display: block; width: 2.5px; height: 4px; border-radius: 99px;
  background: #38bdf8;
  transition: height 0.08s linear, background 0.2s ease;
}}
.body {{
  display: flex; flex-direction: column; gap: 2px; min-width: 0;
  transition: opacity 0.2s ease;
}}
.pilot {{
  font-size: {CAPTION_PILOT_PX:g}px; font-style: italic; color: #94a3b8; line-height: {CAPTION_LINE_HEIGHT:g};
  display: -webkit-box; -webkit-line-clamp: {CAPTION_PILOT_MAX_LINES}; -webkit-box-orient: vertical;
  overflow: hidden; overflow-wrap: anywhere;
}}
.reply {{
  font-size: {CAPTION_REPLY_PX:g}px; font-weight: 600; color: #f8fafc; line-height: {CAPTION_LINE_HEIGHT:g};
  display: -webkit-box; -webkit-line-clamp: {CAPTION_REPLY_MAX_LINES}; -webkit-box-orient: vertical;
  overflow: hidden; overflow-wrap: anywhere;
}}
.action-chip {{
  flex: 0 1 auto; min-width: 0;
  font-size: 10.5px; font-weight: 700;
  color: #86efac;
  background: rgba(47, 214, 117, 0.14);
  border: 1px solid rgba(47, 214, 117, 0.34);
  border-radius: 8px;
  padding: 2px 8px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}
.ctx-card {{
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: 10px;
  background: rgba(11, 15, 22, 0.88);
  border: 1px solid rgba(148, 163, 184, 0.25);
  display: none;
  flex-direction: column;
  gap: 5px;
}}
.ctx-card.show {{ display: flex; }}
.ctx-head {{
  display: flex; align-items: center; justify-content: space-between;
  font-size: 9.5px; font-weight: 800; letter-spacing: 0.06em; color: #38bdf8;
}}
.ctx-grid-row {{
  display: grid; grid-template-columns: 28px 34px 1fr 48px; gap: 4px;
  padding: 2px 6px; border-radius: 5px; font-size: 10.5px; color: #e2e8f0;
  background: rgba(30, 41, 59, 0.48);
}}
.ctx-grid-row.me {{ background: rgba(56, 189, 248, 0.2); color: #f8fafc; font-weight: 700; }}
.ctx-kpis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }}
.ctx-kpi {{
  padding: 5px 6px; border-radius: 6px; background: rgba(22, 30, 44, 0.72);
  border: 1px solid rgba(71, 85, 105, 0.35); text-align: center;
}}
.ctx-kpi small {{ display: block; font-size: 8.5px; color: #94a3b8; font-weight: 700; }}
.ctx-kpi strong {{ font-size: 13px; color: #f8fafc; }}
</style></head><body>
<div id="root" class="wrap hidden">
  <div class="orb-box"><canvas id="orb" width="184" height="184"></canvas></div>
  <div id="card" class="card">
    <div class="head">
      <div class="brand">
        <span class="title">APEX AI</span>
        <span id="status" class="pill">{phase_label("off")}</span>
        <span id="action" class="action-chip" style="display:none"></span>
      </div>
      <div id="eq" class="eq"><i></i><i></i><i></i><i></i><i></i></div>
    </div>
    <div class="body">
      <div id="pilot" class="pilot"></div>
      <div id="reply" class="reply"></div>
    </div>
    <div id="ctxCard" class="ctx-card">
      <div class="ctx-head"><span id="ctxTitle"></span><span id="ctxSub" style="color:#94a3b8"></span></div>
      <div id="ctxBody"></div>
    </div>
  </div>
</div>
<script>
{_shared_js_helpers(api_base, asset_base)}
const root = document.getElementById('root');
const card = document.getElementById('card');
const statusEl = document.getElementById('status');
const pilotEl = document.getElementById('pilot');
const replyEl = document.getElementById('reply');
const actionEl = document.getElementById('action');
const ctxCardEl = document.getElementById('ctxCard');
const ctxTitleEl = document.getElementById('ctxTitle');
const ctxSubEl = document.getElementById('ctxSub');
const ctxBodyEl = document.getElementById('ctxBody');
const eqBars = Array.from(document.querySelectorAll('#eq i'));
const cv = document.getElementById('orb');
const ctx = cv.getContext('2d');
const qsCards = new URLSearchParams(window.location.search).get('cards');

function detectCtxCard(text) {{
  const s = String(text || '').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g, '');
  if (/\\b(grid|posicao|posicoes|classificacao|lider|rival|rivais|frente|atras|tras|gap|diferenca|sof|irating|standings|relative)\\b/.test(s)) return 'grid';
  if (/(combust|tanque|litro|autonomia|fuel|abastec|reserva)/.test(s)) return 'fuel';
  if (/(pneu|desgaste|pressao|stint|composto|borracha)/.test(s)) return 'tires';
  if (/(chuva|clima|vento|molhad|temperatura|nuvem)/.test(s)) return 'weather';
  if (/(box|pit|parada|reparo|fast repair|para-brisa|parabrisa|limpar)/.test(s)) return 'pit';
  return null;
}}

function renderCtxCard(st, kind) {{
  if (!kind) {{
    ctxCardEl.className = 'ctx-card';
    return;
  }}
  ctxCardEl.className = 'ctx-card show';
  if (kind === 'grid') {{
    ctxTitleEl.textContent = ovT('grid_card');
    ctxSubEl.textContent = `${{ovHas(st, 'rating') ? `SOF ${{ovSof(st.sof_k)}} · ` : ''}}${{st.total_cars || 0}} ${{ovT('cars')}}`;
    const list = (st.relative && st.relative.length ? st.relative : st.standings) || [];
    const pIdx = Math.max(0, list.findIndex((r) => r.is_player));
    const start = Math.max(0, Math.min(Math.max(0, list.length - 5), pIdx - 2));
    const slice = list.slice(start, start + 5);
    ctxBodyEl.innerHTML = slice.map((r) => {{
      // overlays/gap-margem-tendencia: sinal de mais e carro a frente, a cor nao diz o lado
      const g = r.is_player ? ovT('you') : ovGapSeconds(r.gap_player);
      const gCol = r.is_player ? '#38bdf8' : ovColor(ovGapTone(r.gap_player));
      return `<div class="ctx-grid-row ${{r.is_player ? 'me' : ''}}"><span>P${{r.pos}}</span><span>#${{r.num}}</span><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${{escText(r.name)}}</span><span style="text-align:right;color:${{gCol}}">${{g}}</span></div>`;
    }}).join('') || `<div style="font-size:10px;color:#94a3b8">${{ovT('no_grid')}}</div>`;
    return;
  }}
  if (kind === 'fuel') {{
    ctxTitleEl.textContent = ovT('fuel');
    ctxSubEl.textContent = ovEnergy(st.energy_pct, st.energy_laps) || `${{ovT('average')}}: ${{ovFuelAvg(st.fuel_avg_l ?? null)}}`;
    const margin = st.fuel_margin_laps ?? null;
    const range = st.fuel_laps_rem ?? null;
    ctxBodyEl.innerHTML = `<div class="ctx-kpis">
      <div class="ctx-kpi"><small>${{ovT('tank')}}</small><strong>${{ovTank(Number(st.fuel_level_l || 0))}}</strong></div>
      <div class="ctx-kpi"><small>${{ovRangeLabel(st.range_limit)}}</small><strong style="color:${{ovIsNum(range) ? '#38bdf8' : ovColor('neutral')}}">${{ovRange(range)}}</strong></div>
      <div class="ctx-kpi"><small>${{ovT('margin')}}</small><strong style="color:${{ovColor(ovMarginTone(margin))}}">${{ovMargin(margin)}}</strong></div>
    </div>`;
    return;
  }}
  if (kind === 'weather') {{
    const trackC = ovUnit(ovNum(st.track_temp_c ?? null, 0), '°C', '');
    ctxTitleEl.textContent = ovT('weather_short');
    ctxSubEl.textContent = `${{trackC}} ${{ovT('track_word')}}`;
    ctxBodyEl.innerHTML = `<div class="ctx-kpis">
      <div class="ctx-kpi"><small>${{ovT('track')}}</small><strong>${{trackC}}</strong></div>
      <div class="ctx-kpi"><small>${{ovT('rain')}}</small><strong style="color:#38bdf8">${{ovUnit(ovNum(st.precipitation_pct ?? 0, 0), '%', '')}}</strong></div>
      <div class="ctx-kpi"><small>${{ovT('lap').toUpperCase()}}</small><strong>${{OV.units.lap_number}}${{st.lap ?? 0}}</strong></div>
    </div>`;
    return;
  }}
  if (kind === 'tires') {{
    // overlays/cartao-pneus-mostra-pneu: desgaste das quatro rodas, como o cartao nativo
    const tires = st.tires || {{}};
    ctxTitleEl.textContent = ovT('tires');
    ctxSubEl.textContent = `Stint ${{ovUnit(ovNum(st.stint_laps ?? null, 0), OV.units.laps)}} · ${{st.tire_compound === 'W' ? ovT('tires_rain') : ovT('tires_dry')}}`;
    ctxBodyEl.innerHTML = `<div class="ctx-kpis" style="grid-template-columns:repeat(4,1fr)">` + ['fl', 'fr', 'rl', 'rr'].map((key) => {{
      const t = tires[key] || {{}};
      const pct = ovIsNum(t.wear_pct) ? t.wear_pct : null;
      return `<div class="ctx-kpi"><small>${{OV.corners[key]}}</small><strong style="color:${{ovColor(ovWearTone(pct))}}">${{ovWear(pct, Boolean(t.wear_estimated))}}</strong>${{ovHas(st, 'live_tires') ? `<small>${{ovLiveTire(t.compound, t.temp_c)}}</small>` : ''}}</div>`;
    }}).join('') + `</div>`;
    return;
  }}
  ctxTitleEl.textContent = ovT('pit_plan');
  ctxSubEl.textContent = st.on_pit_road ? ovT('in_pit') : ovT('on_track');
  if (Array.isArray(st.pit_menu)) {{
    // box/lmu-plano-lido: o texto vem do jogo; entra como texto, nunca como HTML
    ctxBodyEl.innerHTML = '<div class="ctx-kpis" style="grid-template-columns:repeat(2,1fr)"></div>';
    (st.pit_menu.length ? st.pit_menu : [ovT('no')]).forEach((line) => {{
      const cell = document.createElement('div');
      cell.className = 'ctx-kpi';
      cell.appendChild(document.createElement('strong')).textContent = line;
      ctxBodyEl.firstChild.appendChild(cell);
    }});
    return;
  }}
  const fuelBox = Number(st.pit_sv_fuel_l || 0) > 0.05 ? ovUnit(ovSigned(Number(st.pit_sv_fuel_l), OV.digits.liters), OV.units.liters) : ovT('no');
  const rep = Number(st.pit_repair_left_sec || 0) > 0 ? ovUnit(ovNum(Number(st.pit_repair_left_sec), 0), OV.units.seconds) : ovT('no_repair');
  const pitLim = ovIsNum(st.pit_speed_limit_kph) && st.pit_speed_limit_kph > 0 ? `${{ovNum(st.pit_speed_limit_kph, 0)}} ${{ovT('speed_unit')}}` : OV.no_data;
  ctxBodyEl.innerHTML = `<div class="ctx-kpis">
    <div class="ctx-kpi"><small>${{ovT('refuel')}}</small><strong>${{fuelBox}}</strong></div>
    <div class="ctx-kpi"><small>${{ovT('pit_limit')}}</small><strong style="color:${{pitLim === OV.no_data ? ovColor('neutral') : ''}}">${{pitLim}}</strong></div>
    <div class="ctx-kpi"><small>${{ovT('repair')}}</small><strong>${{rep}}</strong></div>
  </div>`;
}}

// overlays/legenda-estado-da-voz: rotulo e cor de cada fase vem do Python (VOICE_PHASE_LABELS e PHASE_RGB)
const PHASE_LABELS = {_js_obj(VOICE_PHASE_LABELS)};
const PHASE_RGB = {_js_obj(PHASE_RGB)};
const PHASE_FALLBACK = 'off';

let live = {{
  mode: PHASE_FALLBACK,
  level: 0.0,
  targetRgb: PHASE_RGB[PHASE_FALLBACK].slice(),
  curRgb: PHASE_RGB[PHASE_FALLBACK].slice(),
  smoothLevel: 0.0,
  phase: 0.0,
  lastChangeAt: Date.now(),
  lastFeedKey: '',
}};

function escText(v) {{
  return String(v || '').replace(/[\\r\\n]+/g, ' ').trim();
}}

function renderState(st) {{
  if (!st || !st.connected) {{
    root.className = 'wrap hidden';
    return;
  }}
  const ax = st.apex_live || {{}};
  const isPrev = Boolean(st.preview);
  const now = Date.now();
  const inRms = Number(ax.voice_rms || 0);
  const outRms = Number(ax.output_rms || 0);
  const speaking = Boolean(ax.is_speaking);
  const voicePhase = Object.prototype.hasOwnProperty.call(PHASE_LABELS, ax.voice_phase) ? ax.voice_phase : PHASE_FALLBACK;
  // overlays/legenda-por-turno e overlays/legenda-some-depois-da-fala: o Python decide o que mostrar e ate quando
  const cap = (ax.caption && typeof ax.caption === 'object') ? ax.caption : null;

  const act = ax.last_action || null;
  const pText = ax.last_pilot ? escText(ax.last_pilot.text) : '';
  const rText = ax.last_reply ? escText(ax.last_reply.text) : '';
  const aText = act ? escText(act.text) : '';
  const feedKey = `${{ax.feed_count || 0}}|${{pText}}|${{rText}}|${{aText}}`;
  if (feedKey !== live.lastFeedKey) {{
    live.lastFeedKey = feedKey;
    live.lastChangeAt = now;
  }}
  const actAgeSec = ax.last_activity_ts ? Math.max(0, (now / 1000) - Number(ax.last_activity_ts)) : 999;
  const busy = voicePhase === 'thinking' || voicePhase === 'transcribing' || voicePhase === 'hearing';
  if (speaking || busy) {{
    live.lastChangeAt = now;
  }}

  live.mode = voicePhase;
  live.level = voicePhase === 'speaking'
    ? Math.min(1, outRms * 2.1 + 0.18)
    : ((voicePhase === 'thinking' || voicePhase === 'transcribing') ? 0.36 : Math.min(1, inRms * 5.0));
  const pal = PHASE_RGB[voicePhase];
  live.targetRgb = [pal[0], pal[1], pal[2]];

  statusEl.textContent = PHASE_LABELS[voicePhase];
  statusEl.style.color = `rgb(${{pal[0]}},${{pal[1]}},${{pal[2]}})`;
  statusEl.style.borderColor = `rgba(${{pal[0]}},${{pal[1]}},${{pal[2]}},0.48)`;
  statusEl.style.background = `rgba(${{pal[0]}},${{pal[1]}},${{pal[2]}},0.16)`;
  card.style.borderColor = `rgba(${{pal[0]}},${{pal[1]}},${{pal[2]}},0.40)`;

  const capPilot = cap ? escText(cap.pilot) : '';
  const capReply = cap ? escText(cap.reply) : '';
  const capAction = cap ? escText(cap.action) : '';
  pilotEl.textContent = capPilot ? `“${{capPilot}}”` : '';
  pilotEl.style.display = capPilot ? '-webkit-box' : 'none';
  replyEl.textContent = capReply;
  replyEl.style.display = capReply ? '-webkit-box' : 'none';
  actionEl.textContent = capAction;
  actionEl.style.display = capAction ? 'block' : 'none';

  // overlays/cartoes-de-contexto: os cartoes seguem fechando 14 s depois da ultima fala
  const idleMs = now - live.lastChangeAt;
  const cardsIdle = !isPrev && !speaking && (idleMs > 14000 && actAgeSec > 14);
  const cardsAllowed = qsCards === '1' ? true : (qsCards === '0' ? false : Boolean(ax.show_context_cards));
  const noCaption = !capPilot && !capReply;
  const shouldCompact = !cap && (!cardsAllowed || cardsIdle);
  root.className = 'wrap visible' + (noCaption ? ' nocap' : '') + (shouldCompact ? ' compact' : '');

  if (cardsAllowed && !cardsIdle) {{
    const wanted = detectCtxCard(`${{pText}} ${{rText}} ${{aText}}`);
    // overlays/cartoes-de-contexto: sem plano de box no jogo, a conversa sobre box nao abre o cartao
    const cardKind = (wanted === 'pit' && !ovHas(st, 'pit.plan') ? null : wanted) || (isPrev ? 'grid' : null);
    renderCtxCard(st, cardKind);
  }} else {{
    renderCtxCard(st, null);
  }}
}}

function drawOrb() {{
  const dpr = Math.max(2, Math.min(3, window.devicePixelRatio || 1));
  const sz = 92;
  if (cv.width !== sz * dpr || cv.height !== sz * dpr) {{
    cv.width = sz * dpr;
    cv.height = sz * dpr;
  }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, sz, sz);

  live.smoothLevel += (live.level - live.smoothLevel) * 0.16;
  for (let i = 0; i < 3; i++) {{
    live.curRgb[i] += (live.targetRgb[i] - live.curRgb[i]) * 0.12;
  }}
  const rgb = `${{Math.round(live.curRgb[0])}},${{Math.round(live.curRgb[1])}},${{Math.round(live.curRgb[2])}}`;
  const lvl = live.smoothLevel;
  live.phase += live.mode === 'speaking' ? 0.085 : ((live.mode === 'thinking' || live.mode === 'transcribing') ? 0.10 : (live.mode === 'hearing' ? 0.065 : 0.025));

  const cx = sz / 2, cy = sz / 2;
  const haloR = 29 + lvl * 11;
  const halo = ctx.createRadialGradient(cx, cy, 6, cx, cy, haloR);
  halo.addColorStop(0, `rgba(${{rgb}}, ${{0.42 + lvl * 0.24}})`);
  halo.addColorStop(0.55, `rgba(${{rgb}}, ${{0.14 + lvl * 0.10}})`);
  halo.addColorStop(1, `rgba(${{rgb}}, 0)`);
  ctx.fillStyle = halo;
  ctx.beginPath();
  ctx.arc(cx, cy, haloR, 0, Math.PI * 2);
  ctx.fill();

  for (let ring = 0; ring < 3; ring++) {{
    const baseR = 19 + ring * 4.5 + lvl * (3.0 + ring * 1.3);
    ctx.beginPath();
    for (let a = 0; a <= 60; a++) {{
      const ang = (a / 60) * Math.PI * 2;
      const amp = 0.8 + lvl * (2.2 + ring * 0.6);
      const wave = Math.sin(ang * (3 + ring) + live.phase * (1.2 + ring * 0.45)) * amp;
      const rr = baseR + wave;
      const x = cx + Math.cos(ang) * rr;
      const y = cy + Math.sin(ang) * rr;
      if (a === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }}
    ctx.closePath();
    ctx.strokeStyle = `rgba(${{rgb}}, ${{0.44 - ring * 0.10}})`;
    ctx.lineWidth = ring === 0 ? 1.8 : 1.15;
    ctx.stroke();
  }}

  const coreBase = 16 + lvl * 4.2 + Math.sin(live.phase * 0.85) * 0.8;
  const coreAmp = 0.55 + lvl * 2.5;
  ctx.beginPath();
  const cPts = 48;
  for (let i = 0; i <= cPts; i++) {{
    const ang = (i / cPts) * Math.PI * 2;
    const wave =
      Math.sin(ang * 3 + live.phase * 1.9) * coreAmp +
      Math.cos(ang * 5 - live.phase * 1.3) * (coreAmp * 0.45);
    const rr = coreBase + wave;
    const x = cx + Math.cos(ang) * rr;
    const y = cy + Math.sin(ang) * rr;
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }}
  ctx.closePath();
  const core = ctx.createRadialGradient(cx - 5, cy - 5, 2, cx, cy, coreBase + 3);
  core.addColorStop(0, 'rgba(255,255,255,0.92)');
  core.addColorStop(0.42, `rgba(${{rgb}}, 0.96)`);
  core.addColorStop(1, `rgba(${{rgb}}, 0.35)`);
  ctx.fillStyle = core;
  ctx.fill();

  const barActive = live.mode === 'speaking' || live.mode === 'hearing' || live.mode === 'thinking' || live.mode === 'transcribing';
  eqBars.forEach((b, idx) => {{
    const wobble = Math.abs(Math.sin(live.phase * (1.4 + idx * 0.37) + idx * 0.9));
    const h = barActive ? (4 + wobble * (9 * Math.max(0.35, lvl))) : (3 + wobble * 2.0);
    b.style.height = `${{h.toFixed(1)}}px`;
    b.style.background = `rgb(${{rgb}})`;
  }});

  requestAnimationFrame(drawOrb);
}}
requestAnimationFrame(drawOrb);
startLoop(renderState, () => {{ root.className = 'wrap hidden'; }}, 66);
</script></body></html>"""


def _html_gap_rivals(api_base: str = "", asset_base: str = "/assets") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{_shared_css(asset_base)}
#root {{ width:100%; height:100%; display:flex; flex-direction:column; padding:5px 7px; border-radius:8px; background:rgba(10,13,18,0.96); border:1.5px solid #243142; gap:4px; }}
#root.close {{ border-color:#f59e0b; }}
.ttl {{ text-align:center; font-size:9px; font-weight:700; letter-spacing:0.08em; color:#94a3b8; }}
.grid {{ flex:1; display:grid; grid-template-columns:1fr 1fr; gap:6px; min-height:0; }}
.card {{ background:rgba(18,23,31,0.96); border:1px solid #2d3b4f; border-radius:6px; padding:4px 7px; display:flex; flex-direction:column; justify-content:space-between; min-width:0; }}
.card.close {{ border-color:#f59e0b; }}
.row-top {{ display:flex; align-items:center; justify-content:space-between; gap:4px; font-size:8.5px; font-weight:700; color:#94a3b8; }}
.badge {{ padding:1px 4px; border-radius:3px; font-size:8.5px; font-weight:700; white-space:nowrap; }}
.gap {{ font-size:19px; font-weight:800; line-height:1.05; font-variant-numeric:tabular-nums; }}
.name {{ font-size:10.5px; font-weight:600; color:#f1f5f9; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.meta {{ font-size:9px; color:#94a3b8; font-variant-numeric:tabular-nums; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
</style></head><body><div id="root" class="hidden"></div><script>
{_shared_js_helpers(api_base, asset_base)}
const root = document.getElementById('root');
function hideOverlay() {{ root.className = 'hidden'; }}
function pickCars(st) {{
  const rel = (st.relative || []).filter(r => !r.is_player && r.gap_player !== null && r.gap_player !== undefined);
  const aheadList = rel.filter(r => r.gap_player > 0).sort((a, b) => a.gap_player - b.gap_player);
  const behindList = rel.filter(r => r.gap_player < 0).sort((a, b) => b.gap_player - a.gap_player);
  return {{ ahead: aheadList[0] || null, behind: behindList[0] || null }};
}}
function cardHtml(side, r) {{
  // overlays/gap-margem-tendencia: sinal de mais a frente e de menos atras; a cor so diz se esta perto, e o rotulo repete PERTO
  if (!r) return `<div class="card"><div class="row-top"><span>${{ovRivalSideLabel(side, null)}}</span></div><div class="gap" style="color:${{ovColor('neutral')}}">${{OV.no_data}}</div><div class="name">${{ovT('no_traffic')}}</div><div class="meta"></div></div>`;
  const gap = side === 'ahead' ? Math.abs(r.gap_player) : -Math.abs(r.gap_player);
  const isClose = ovGapTone(gap) === 'warn';
  const cCol = r.class_color || '#38bdf8';
  const posN = r.class_pos || r.pos;
  return `<div class="card ${{isClose ? 'close' : ''}}"><div class="row-top"><span style="color:${{isClose ? ovColor('warn') : ''}}">${{ovRivalSideLabel(side, gap)}}</span><span class="badge" style="background:${{cCol}};color:${{contrastFg(cCol)}}">P${{posN}} #${{r.num}}</span></div><div class="gap" style="color:${{ovColor(ovGapTone(gap))}}">${{ovGapSeconds(gap)}}</div><div class="name">${{r.name}}</div><div class="meta">${{ovT('last_short')}} ${{r.last || OV.no_data}}</div></div>`;
}}
function renderState(st) {{
  if (!st.connected && !PREVIEW) {{ hideOverlay(); return; }}
  const {{ ahead, behind }} = pickCars(st);
  const anyClose = Boolean((ahead && ovGapTone(ahead.gap_player) === 'warn') || (behind && ovGapTone(behind.gap_player) === 'warn'));
  root.className = anyClose ? 'visible close' : 'visible';
  root.innerHTML = `<div class="ttl">${{ovT('rivals_header')}}</div><div class="grid">${{cardHtml('ahead', ahead)}}${{cardHtml('behind', behind)}}</div>`;
}}
startLoop(renderState, hideOverlay, 120);
</script></body></html>"""


_OVERLAY_RENDERERS: dict[str, Callable[[str, str], str]] = {
    "standings": _html_standings,
    "relative": _html_relative,
    "inputs": _html_inputs,
    "spotter": _html_spotter,
    "radar": _html_radar,
    "pit_lane": _html_pit_lane,
    "delta_bar": _html_delta_bar,
    "gap_rivals": _html_gap_rivals,
    "mini_fuel": _html_mini_fuel,
    "track_map": _html_track_map,
    "apex_ai": _html_apex_ai,
}


def sync_local_obs_files(
    host: str = "127.0.0.1",
    port: int = 4747,
    target_dir: Path | None = None,
) -> dict[str, Path]:
    """Gera arquivos HTML locais (obs/*.html) que auto-conectam no servidor sem precisar atualizar cache no OBS."""
    out_dir = target_dir or OBS_LOCAL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    api_base = f"http://{host}:{int(port)}"
    paths: dict[str, Path] = {}
    for oid, renderer in _OVERLAY_RENDERERS.items():
        html = renderer(api_base, f"{api_base}/assets")
        fpath = out_dir / f"{oid}.html"
        if not fpath.exists() or fpath.read_text(encoding="utf-8") != html:
            fpath.write_text(html, encoding="utf-8")
        paths[oid] = fpath
    return paths


def is_valid_obs_port(port: Any) -> bool:
    return isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535


OBS_RETRY_HINT = (
    "Troque a porta do OBS nas Configurações, ou feche o outro programa e desligue e ligue o servidor do OBS."
)
# WSAEADDRINUSE e WSAEACCES: no Windows a porta presa por outro programa, ou reservada pelo sistema, chega assim
_WIN_PORT_IN_USE = 10048
_WIN_PORT_DENIED = 10013


def describe_obs_start_error(port: Any, exc: BaseException | None = None) -> str:
    """Frase unica do erro do servidor do OBS, com a causa e o que fazer (overlays/obs-erro-guardado)."""
    if exc is None or isinstance(exc, OverflowError):
        return f"A porta {port} do OBS não é válida: use de 1 a 65535 nas Configurações."
    winerror = getattr(exc, "winerror", None)
    code = getattr(exc, "errno", None)
    if winerror == _WIN_PORT_IN_USE or code == errno.EADDRINUSE:
        cause = f"A porta {port} já está em uso por outro programa"
        return f"{cause}, e as fontes do OBS ficam em branco. {OBS_RETRY_HINT}"
    if winerror == _WIN_PORT_DENIED or code == errno.EACCES:
        return f"O Windows não deixou abrir a porta {port}, e as fontes do OBS ficam em branco. {OBS_RETRY_HINT}"
    return f"O servidor do OBS não abriu na porta {port} ({exc}), e as fontes do OBS ficam em branco. {OBS_RETRY_HINT}"


class OBSOverlayServer:
    """Micro-servidor HTTP local leve (127.0.0.1) para OBS Studio Browser Source."""

    def __init__(
        self,
        get_state: Callable[[], RaceState],
        host: str = "127.0.0.1",
        port: int = 4747,
        local_dir: Path | None = OBS_LOCAL_DIR,
        get_track_points: Callable[[str], list[tuple[float, float]] | None] | None = None,
        get_apex_live: Callable[[], dict[str, Any]] | None = None,
        get_wheel_model: Callable[[], str] | None = None,
    ) -> None:
        self._get_state = get_state
        self._get_track_points = get_track_points
        self._get_apex_live = get_apex_live
        self._get_wheel_model = get_wheel_model
        self.host = host
        self.port = int(port)
        self.local_dir = local_dir
        self.preview_mode = False
        self._stopping = False
        self._last_client_ts = 0.0
        # overlays/obs-erro-guardado: por que a ultima tentativa de abrir falhou; None sem erro
        self.last_error: str | None = None
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    def set_preview_mode(self, enabled: bool) -> None:
        self.preview_mode = bool(enabled)

    def get_overlay_url(self, overlay_id: str) -> str:
        return f"http://{self.host}:{self.port}/overlay/{overlay_id}"

    def get_local_overlay_path(self, overlay_id: str) -> Path:
        base = self.local_dir or OBS_LOCAL_DIR
        return base / f"{overlay_id}.html"

    def start(self, sync_files: bool = True) -> bool:
        if self.is_running:
            return True
        if not is_valid_obs_port(self.port):
            logger.warning("Porta do servidor OBS invalida (%r): use de 1 a 65535", self.port)
            self.last_error = describe_obs_start_error(self.port)
            return False
        self._stopping = False
        owner = self
        get_state = self._get_state
        port = self.port

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: Any) -> None:
                return

            def _write_cors_headers(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Access-Control-Allow-Private-Network", "true")

            def _send_bytes(self, body: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self._write_cors_headers()
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return

            def do_OPTIONS(self) -> None:
                try:
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self._write_cors_headers()
                    self.end_headers()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                path = parsed.path
                if path == "/api/state":
                    owner._last_client_ts = time.monotonic()
                    if owner._stopping:
                        payload = json.dumps(serialize_obs_state(RaceState(connected=False)), ensure_ascii=False).encode("utf-8")
                        self._send_bytes(payload, "application/json; charset=utf-8")
                        return
                    qs = parse_qs(parsed.query)
                    want_preview = owner.preview_mode or qs.get("preview", ["0"])[0] == "1"
                    cur_state = get_state()
                    data = (
                        _build_preview_state(cur_state.game)
                        if (want_preview and not cur_state.connected)
                        else serialize_obs_state(cur_state)
                    )
                    if owner._get_wheel_model is not None:
                        try:
                            data["wheel_model"] = owner._get_wheel_model()
                        except Exception:
                            data["wheel_model"] = resolve_wheel_model("auto")
                    else:
                        data.setdefault("wheel_model", resolve_wheel_model("auto"))
                    if "apex_live" not in data:
                        if owner._get_apex_live is not None:
                            try:
                                data["apex_live"] = owner._get_apex_live()
                            except Exception:
                                data["apex_live"] = {}
                        else:
                            data["apex_live"] = {
                                "voice_enabled": False,
                                "voice_status": "disabled",
                                "voice_phase": "off",
                                "voice_problem": None,
                                "voice_rms": 0.0,
                                "output_rms": 0.0,
                                "is_speaking": False,
                                "last_pilot": None,
                                "last_reply": None,
                                "last_action": None,
                                "caption": None,
                                "last_activity_ts": 0.0,
                                "feed_count": 0,
                            }
                    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if path == "/api/track_map":
                    qs = parse_qs(parsed.query)
                    want_preview = owner.preview_mode or qs.get("preview", ["0"])[0] == "1"
                    cur_state = get_state()
                    pts = None
                    is_preset = False
                    if owner._get_track_points is not None and cur_state.connected:
                        pts = owner._get_track_points(cur_state.track_name)
                    if not pts and (want_preview or not cur_state.connected):
                        from src.telemetry.track_map import build_interlagos_preset, build_le_mans_preset
                        pts = build_le_mans_preset() if cur_state.game == LMU else build_interlagos_preset()
                        is_preset = True
                    body = json.dumps(
                        {"track": cur_state.track_name, "points": pts or [], "is_preset": is_preset},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    self._send_bytes(body, "application/json; charset=utf-8")
                    return
                if path == "/" or path == "/index.html":
                    self._send_bytes(_html_index(port).encode("utf-8"), "text/html; charset=utf-8")
                    return
                if path.startswith("/overlay/"):
                    oid = path[len("/overlay/"):]
                    renderer = _OVERLAY_RENDERERS.get(oid)
                    if renderer is not None:
                        self._send_bytes(renderer("", "/assets").encode("utf-8"), "text/html; charset=utf-8")
                        return
                if path.startswith("/assets/car_logos/"):
                    fname = Path(path).name
                    fpath = (_LOGOS_DIR / fname).resolve()
                    if fpath.parent == _LOGOS_DIR.resolve() and fpath.is_file():
                        self._send_bytes(fpath.read_bytes(), "image/png")
                        return
                if path.startswith("/assets/fonts/"):
                    fname = Path(path).name
                    fpath = (_FONTS_DIR / fname).resolve()
                    if fpath.parent == _FONTS_DIR.resolve() and fpath.is_file():
                        self._send_bytes(fpath.read_bytes(), "font/ttf")
                        return
                if path.startswith("/assets/wheels/"):
                    fname = Path(path).name
                    fpath = (_WHEELS_DIR / fname).resolve()
                    if fpath.parent == _WHEELS_DIR.resolve() and fpath.is_file():
                        ctype = "image/png" if fpath.suffix.lower() == ".png" else "image/svg+xml"
                        self._send_bytes(fpath.read_bytes(), ctype)
                        return
                self._send_bytes(b"Not Found", "text/plain; charset=utf-8", status=HTTPStatus.NOT_FOUND)

        class _ReusableHTTPServer(ThreadingHTTPServer):
            # No Windows, SO_REUSEADDR abre a porta que outro programa ja usa e os dois a dividem sem erro
            allow_reuse_address = os.name != "nt"

        try:
            self._server = _ReusableHTTPServer((self.host, self.port), _Handler)
            self._server.daemon_threads = True
            self._thread = threading.Thread(target=self._server.serve_forever, name="OBSOverlayServer", daemon=True)
            self._thread.start()
        except (OSError, OverflowError) as exc:
            logger.warning("Nao foi possivel iniciar servidor OBS na porta %s: %s", self.port, exc)
            if self._server is not None:
                self._server.server_close()
            self._server = None
            self._thread = None
            self.last_error = describe_obs_start_error(self.port, exc)
            return False
        self.last_error = None
        # So depois de a porta abrir: pagina local regravada com uma porta que nao subiu deixaria o OBS sem nada
        if sync_files and self.local_dir is not None:
            try:
                sync_local_obs_files(host=self.host, port=self.port, target_dir=self.local_dir)
            except Exception as exc:
                logger.warning("Nao foi possivel gerar arquivos locais OBS: %s", exc)
        return True

    def stop(self, grace_sec: float = 0.28) -> None:
        self._stopping = True
        self.last_error = None  # desligado nao e erro: a tela volta a dizer "desativado"
        if self._server is not None and grace_sec > 0 and (time.monotonic() - self._last_client_ts) < 2.0:
            time.sleep(min(0.4, grace_sec))
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
