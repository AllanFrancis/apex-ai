from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import threading
import time
from typing import Any

import aiohttp

from src.audio.voice_state import VOICE_PHASES
from src.diagnostics.gc_guard import QtMainThreadGCGuard
from src.telemetry.game import IRACING
from src.telemetry.state import DamageState, EnergyState, PitMenuPlan, RaceState, RivalInfo, TrackLimitsState, TrackWetness
from src.obs.radio_caption import CaptionTracker

logger = logging.getLogger(__name__)


def _parse_ir_k(raw: Any) -> int | None:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if not s or "-" in s:
        return None
    try:
        if s.endswith("k"):
            return int(round(float(s[:-1]) * 1000.0))
        return int(round(float(s)))
    except ValueError:
        return None


def _deserialize_rival(d: dict[str, Any]) -> RivalInfo:
    logo = str(d.get("logo") or "").strip()
    car_screen = os.path.splitext(os.path.basename(logo.replace("\\", "/")))[0] if logo else str(d.get("class_name") or "")
    pos = int(d.get("pos") or 0)
    num = str(d.get("num") or "")
    try:
        fallback_idx = int(num) if num.isdigit() else pos
    except ValueError:
        fallback_idx = pos
    car_idx = int(d["car_idx"]) if d.get("car_idx") is not None else fallback_idx
    return RivalInfo(
        car_idx=car_idx,
        driver_name=str(d.get("name") or ""),
        car_number=num,
        position=pos,
        lap_dist_pct=float(d.get("dist_pct") or 0.0),
        on_pit_road=bool(d.get("in_pit", False)),
        last_lap_time_sec=float(d["last_sec"]) if d.get("last_sec") is not None else None,
        best_lap_time_sec=float(d["best_sec"]) if d.get("best_sec") is not None else None,
        gap_to_player_sec=float(d["gap_player"]) if d.get("gap_player") is not None else None,
        irating=_parse_ir_k(d.get("ir_k")),
        is_player=bool(d.get("is_player", False)),
        class_position=int(d.get("class_pos") or 0),
        pos_delta=int(d.get("pos_delta") or 0),
        country_code=str(d.get("cc") or "IR"),
        license_letter=str(d.get("lic_letter") or "R"),
        license_str=str(d.get("lic_str") or "R 2.5"),
        irating_delta=int(d["ir_delta"]) if d.get("ir_delta") is not None else None,
        car_class_id=int(d.get("class_id") or 0),
        car_class_name=str(d.get("class_name") or ""),
        car_class_color=str(d.get("class_color") or "#38bdf8"),
        car_screen_name=car_screen,
        gap_to_leader_sec=float(d["gap_leader"]) if d.get("gap_leader") is not None else None,
        lap=int(d.get("lap") or 0),
        stint_laps=int(d.get("stint") or 1),
        tire_compound=str(d.get("tire") or "D"),
        is_towing=bool(d.get("towing", False)),
        has_meatball=bool(d.get("meatball", False)),
        out_lap=bool(d.get("out_lap", False)),
        lap_rel=int(d.get("lap_rel") or 0),
        driver_swaps=int(d.get("swaps") or 0),
    )


def _opt_float(value: Any) -> float | None:
    return float(value) if value is not None else None


def apply_bridge_voice_phase(apex_live: dict[str, Any], msg: dict[str, Any]) -> None:
    """Leva a fase da voz (voz/fases-da-voz) do quadro `fast` ou do `state` para o `apex_live` dos overlays."""
    mtype = msg.get("type")
    if mtype == "fast":
        phase = msg.get("voice_phase")
        problem: Any = apex_live.get("voice_problem")
    elif mtype == "state" and isinstance(msg.get("voice"), dict):
        phase = msg["voice"].get("phase")
        problem = msg["voice"].get("problem")
    else:
        return
    if isinstance(phase, str) and phase in VOICE_PHASES:
        apex_live["voice_phase"] = phase
    apex_live["voice_problem"] = dict(problem) if isinstance(problem, dict) else None


def bridge_feed_items(msg: dict[str, Any]) -> list[Any] | None:
    """Conversa e avisos de sistema do `state` da ponte, juntos; `None` se a mensagem nao traz o feed.

    interface/aviso-de-sistema-fora-da-conversa: a ultima acao (kind "pit") sai em `system_notices`.
    """
    feed_msg = msg.get("feed")
    if not isinstance(feed_msg, list):
        return None
    notices_msg = msg.get("system_notices")
    return feed_msg + (notices_msg if isinstance(notices_msg, list) else [])


def apex_live_view(
    apex_live: dict[str, Any], feed_items: list[Any], tracker: CaptionTracker, now: float | None = None
) -> dict[str, Any]:
    """Copia do `apex_live` com a legenda do momento (overlays/legenda-some-depois-da-fala).

    O processo dos overlays decide a legenda com o mesmo `CaptionTracker` do app, a partir do
    feed e da fase que a ponte ja manda.
    """
    live = dict(apex_live)
    live["caption"] = tracker.update(
        feed_items,
        speaking=bool(live.get("is_speaking", False)),
        thinking=live.get("voice_phase") == "thinking",
        now=now,
    )
    return live


def moved_overlay_patch(oid: str, x: int, y: int, game: str | None) -> dict[str, Any]:
    """Pedido de um arraste: vai com o jogo da janela arrastada, que pode nao ser mais o ativo ao chegar."""
    return {"overlays": {oid: {"x": x, "y": y}}, "_game": game, "_silent": True, "_skip_overlay_callbacks": True}


def apply_bridge_messages_to_state(state: RaceState, msg: dict[str, Any]) -> None:
    """Atualiza um RaceState em memoria com payloads `fast` (30Hz) e `state` (5Hz) do WebUIBridge."""
    mtype = msg.get("type")
    if mtype == "fast":
        state.connected = bool(msg.get("connected", state.connected))
        state.is_on_track = bool(msg.get("is_on_track", state.is_on_track))
        state.speed_kph = float(msg.get("speed_kph") or 0.0)
        state.gear = int(msg.get("gear") or 0)
        state.rpm = float(msg.get("rpm") or 0.0)
        state.rpm_shift = float(msg.get("rpm_shift") or 7600.0)
        state.rpm_redline = float(msg.get("rpm_redline") or 8200.0)
        state.car_left_right = int(msg.get("car_left_right") or 0)
        state.inputs.throttle = float(msg.get("throttle") or 0.0)
        state.inputs.brake = float(msg.get("brake") or 0.0)
        state.inputs.clutch = float(msg.get("clutch") or 0.0)
        state.inputs.steering_rad = float(msg.get("steering_rad") or 0.0)
        state.incidents.brake_abs_active = bool(msg.get("abs_active", False))
        state.timing.delta_to_best_sec = (
            float(msg["delta_best_sec"]) if msg.get("delta_best_sec") is not None else None
        )
        state.timing.delta_to_optimal_sec = (
            float(msg["delta_opt_sec"]) if msg.get("delta_opt_sec") is not None else None
        )
        state.timing.lap_dist_pct = float(msg.get("lap_dist_pct") or 0.0)
        raw_cars = msg.get("track_cars")
        if isinstance(raw_cars, list) and raw_cars:
            pos_map: dict[int, float] = {}
            for item in raw_cars:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    try:
                        pos_map[int(item[0])] = float(item[1])
                    except (TypeError, ValueError):
                        pass
            if pos_map:
                for r in state.standings:
                    if r.car_idx in pos_map:
                        r.lap_dist_pct = pos_map[r.car_idx]
                for r in state.relative:
                    if r.car_idx in pos_map:
                        r.lap_dist_pct = pos_map[r.car_idx]
        if msg.get("pit_exit_pct") is not None and isinstance(state.pit_exit_projection, dict):
            try:
                state.pit_exit_projection["exit_lap_dist_pct"] = float(msg["pit_exit_pct"])
            except (TypeError, ValueError):
                pass
        return

    if mtype != "state":
        return

    sess = msg.get("session") or {}
    state.game = str(msg.get("game") or IRACING)
    state.connected = bool(sess.get("connected", False))
    state.is_on_track = bool(sess.get("is_on_track", False))
    state.source = str(sess.get("source") or "disconnected")
    state.notice = str(sess.get("notice") or "")
    state.session_type = str(sess.get("session_type") or "Unknown")
    state.session_environment = str(sess.get("environment") or "offline")
    state.track_name = str(sess.get("track_name") or "Unknown")
    state.car_name = str(sess.get("car_name") or "Unknown")
    state.player_position = int(sess.get("position") or 0)
    state.total_cars = int(sess.get("total_cars") or 0)
    state.timing.current_lap = int(sess.get("lap") or 0)
    state.session_laps_remain = int(sess["laps_remain"]) if sess.get("laps_remain") is not None else None
    state.session_time_remain_sec = _opt_float(sess.get("time_remain_sec"))
    state.session_state = int(sess["session_state"]) if sess.get("session_state") is not None else 4
    state.race_finished = bool(sess.get("race_finished", False))
    state.leader_lap_dist_pct = _opt_float(sess.get("leader_lap_dist_pct"))
    state.leader_est_lap_time_sec = _opt_float(sess.get("leader_est_lap_sec"))
    state.car_est_lap_time_sec = _opt_float(sess.get("car_est_lap_sec"))
    state.sof = int(sess.get("sof") or 0)
    state.player_irating = int(sess["player_irating"]) if sess.get("player_irating") is not None else None
    state.player_irating_delta = (
        int(sess["player_irating_delta"]) if sess.get("player_irating_delta") is not None else None
    )
    state.active_flags = [str(f) for f in (sess.get("active_flags") or [])]
    state.rejoin_status = str(sess.get("rejoin_status") or "inactive")
    state.rejoin_active = state.rejoin_status != "inactive"
    state.rejoin_gap_sec = float(sess["rejoin_gap_sec"]) if sess.get("rejoin_gap_sec") is not None else None
    state.car_left_right = int(sess.get("car_left_right") or 0)
    state.incidents.my_incident_count = int(sess.get("incidents") or 0)
    state.incidents.incident_limit = int(sess["incident_limit"]) if sess.get("incident_limit") is not None else None

    weather = msg.get("weather") or {}
    if weather.get("track_temp_c") is not None:
        state.weather.track_temp_c = float(weather["track_temp_c"])
    if weather.get("air_temp_c") is not None:
        state.weather.air_temp_c = float(weather["air_temp_c"])
    if weather.get("precipitation_pct") is not None:
        state.weather.precipitation_pct = float(weather["precipitation_pct"])
    if weather.get("wind_vel_kph") is not None:
        state.weather.wind_vel_kph = float(weather["wind_vel_kph"])
    if weather.get("wind_dir_deg") is not None:
        state.weather.wind_dir_deg = float(weather["wind_dir_deg"])
    wet_label = str(weather.get("wetness") or "").strip().lower()
    if wet_label:
        for member in TrackWetness:
            if member.label_pt.lower() == wet_label:
                state.weather.track_wetness = member
                break

    tires = msg.get("tires") or {}
    if isinstance(tires, dict):
        if tires.get("compound"):
            state.tires.compound_label = str(tires["compound"])
        if tires.get("stint_laps") is not None:
            state.pit.stint_laps = int(tires["stint_laps"] or 0)
        for corner_name in ("fl", "fr", "rl", "rr"):
            raw_c = tires.get(corner_name)
            if isinstance(raw_c, dict):
                target_c = getattr(state.tires, corner_name)
                target_c.cold_pressure_bar = (
                    float(raw_c["cold_pressure_bar"]) if raw_c.get("cold_pressure_bar") is not None else None
                )
                target_c.last_pit_temp_c = (
                    float(raw_c["last_pit_temp_c"]) if raw_c.get("last_pit_temp_c") is not None else None
                )
                target_c.last_pit_wear_pct = (
                    float(raw_c["last_pit_wear_pct"]) if raw_c.get("last_pit_wear_pct") is not None else None
                )
                # telemetria/desgaste-num-campo-so: o mesmo desgaste que as telas mostram
                target_c.wear_pct = float(raw_c["wear_pct"]) if raw_c.get("wear_pct") is not None else None
                target_c.wear_estimated = bool(raw_c.get("wear_estimated"))
                target_c.live_temp_c = _opt_float(raw_c.get("live_temp_c"))
                target_c.live_wear_pct = _opt_float(raw_c.get("live_wear_pct"))
                target_c.compound = raw_c.get("compound")

    # telemetria/lmu-dados-proprios
    energy, limits, damage = msg.get("energy"), msg.get("track_limits"), msg.get("damage")
    state.energy = EnergyState(**energy) if isinstance(energy, dict) else None
    state.track_limits = TrackLimitsState(**limits) if isinstance(limits, dict) else None
    state.damage = DamageState(**damage) if isinstance(damage, dict) else None
    menu = (msg.get("pit") or {}).get("menu")
    state.pit_menu = PitMenuPlan(**menu) if isinstance(menu, dict) else None
    state.fcy = msg.get("fcy")
    state.player_at_wheel = msg.get("player_at_wheel")

    diag = msg.get("diagnostics") or {}
    state.diagnostics.pit_repair_left_sec = float(diag.get("pit_repair_left_sec") or 0.0)
    state.diagnostics.pit_opt_repair_left_sec = float(diag.get("pit_opt_repair_left_sec") or 0.0)

    fuel = msg.get("fuel") or {}
    state.fuel.level_l = float(fuel.get("level_l") or 0.0)
    state.fuel.max_capacity_l = float(fuel["max_capacity_l"]) if fuel.get("max_capacity_l") is not None else None
    state.fuel.avg_per_lap_l = float(fuel["avg_per_lap_l"]) if fuel.get("avg_per_lap_l") is not None else None
    state.fuel.laps_remaining = float(fuel["laps_remaining"]) if fuel.get("laps_remaining") is not None else None

    timing = msg.get("timing") or {}
    state.timing.last_lap_time_sec = float(timing["last_lap_sec"]) if timing.get("last_lap_sec") is not None else None
    state.timing.best_lap_time_sec = float(timing["best_lap_sec"]) if timing.get("best_lap_sec") is not None else None
    state.timing.recent_lap_times_sec = [float(t) for t in (timing.get("recent_laps") or [])]
    state.timing.delta_to_best_sec = (
        float(timing["delta_best_sec"]) if timing.get("delta_best_sec") is not None else state.timing.delta_to_best_sec
    )
    state.timing.delta_to_optimal_sec = (
        float(timing["delta_opt_sec"]) if timing.get("delta_opt_sec") is not None else state.timing.delta_to_optimal_sec
    )

    pit = msg.get("pit") or {}
    state.pit.on_pit_road = bool(pit.get("on_pit_road", False))
    state.pit.in_pit_stall = bool(pit.get("in_pit_stall", False))
    state.pit.pit_limiter_on = bool(pit.get("pit_limiter_on", False))
    state.pit.pit_speed_limit_kph = (
        float(pit["pit_speed_limit_kph"]) if pit.get("pit_speed_limit_kph") is not None else None
    )
    state.pit.fast_repairs_remaining = int(pit.get("fast_repairs_remaining") or 0)
    pit_fuel = float(fuel.get("pit_sv_fuel_l") or 0.0)
    sched = pit.get("scheduled") or {}
    flags = 0
    if isinstance(sched, dict):
        tire_list = {str(t).strip().upper() for t in (sched.get("tires") or [])}
        if "LF" in tire_list:
            flags |= 0x01
        if "RF" in tire_list:
            flags |= 0x02
        if "LR" in tire_list:
            flags |= 0x04
        if "RR" in tire_list:
            flags |= 0x08
        if pit_fuel > 0 or sched.get("fuel_enabled"):
            flags |= 0x10
        if sched.get("windshield_tearoff"):
            flags |= 0x20
        if sched.get("fast_repair"):
            flags |= 0x40
        comp_val = sched.get("tire_compound")
        if comp_val is not None:
            comp_str = str(comp_val).strip().lower()
            if comp_str in ("wet", "chuva", "1"):
                state.pit.pit_sv_tire_compound = 1
            elif comp_str in ("dry", "seco", "0"):
                state.pit.pit_sv_tire_compound = 0
            else:
                state.pit.pit_sv_tire_compound = None
        else:
            state.pit.pit_sv_tire_compound = None
    elif pit_fuel > 0:
        flags |= 0x10
    state.pit.pit_sv_flags = flags
    state.pit.pit_sv_fuel_l = (pit_fuel or float(sched.get("fuel_liters") or 0.0)) if (flags & 0x10) else 0.0
    state.pit_exit_projection = pit.get("exit_projection")

    state.standings = [_deserialize_rival(r) for r in (msg.get("standings") or []) if isinstance(r, dict)]
    state.relative = [_deserialize_rival(r) for r in (msg.get("relative") or []) if isinstance(r, dict)]


def _is_pid_alive(pid: int | None) -> bool:
    if pid is None or pid <= 0:
        return True
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return int(code.value) == STILL_ACTIVE
            return False
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def run_overlay_host(bridge_url: str, parent_pid: int | None = None) -> None:
    """Processo auxiliar Qt dedicado aos overlays nativos do Apex AI v2."""
    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication

    from src.ui.desktop.assets import load_app_fonts
    from src.ui.desktop.overlays import OverlayManager

    base_url = bridge_url.rstrip("/")
    ws_url = base_url.replace("http://", "ws://").replace("https://", "wss://") + "/ws"

    qt_app = QApplication([])
    qt_app.setQuitOnLastWindowClosed(False)
    load_app_fonts()

    gc_guard = QtMainThreadGCGuard(interval_ms=2500)
    gc_guard.install(qt_app)

    inbox_lock = threading.Lock()
    pending_inbox: dict[str, dict[str, Any] | None] = {"state": None, "fast": None}
    shared_state = RaceState()
    apex_live: dict[str, Any] = {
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
        "show_context_cards": False,
    }
    last_feed_sig = {"value": ""}
    feed_cache: dict[str, list[Any]] = {"items": []}
    caption_tracker = CaptionTracker()
    track_points_cache: dict[str, list[tuple[float, float]]] = {}
    stop_event = threading.Event()
    last_reset_seq = {"value": 0}
    last_cfg_json = {"value": ""}
    cfg_game: dict[str, str | None] = {"value": None}  # jogo da configuracao que esta nas janelas
    ws_status = {"ever_connected": False, "last_ok_mono": time.monotonic()}
    patch_loop_ref: dict[str, asyncio.AbstractEventLoop | None] = {"loop": None}

    def _get_state() -> RaceState:
        return shared_state

    def _get_apex_live() -> dict[str, Any]:
        return apex_live_view(apex_live, feed_cache["items"], caption_tracker)

    def _get_track_points(track_name: str) -> list[tuple[float, float]] | None:
        return track_points_cache.get(track_name)

    def _schedule_patch(payload: dict[str, Any]) -> None:
        loop = patch_loop_ref["loop"]
        if loop is None or not loop.is_running():
            return

        async def _send() -> None:
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=2.0)) as sess:
                    await sess.patch(f"{base_url}/api/settings", json=payload)
            except Exception:
                pass

        asyncio.run_coroutine_threadsafe(_send(), loop)

    class _BridgeSignals(QObject):
        config_changed = Signal(dict)
        reset_requested = Signal()
        quit_requested = Signal()

    sigs = _BridgeSignals()

    def _on_overlay_moved(oid: str, x: int, y: int) -> None:
        _schedule_patch(moved_overlay_patch(oid, x, y, cfg_game["value"]))

    manager = OverlayManager(
        get_state=_get_state,
        initial_config={},
        on_position_changed=_on_overlay_moved,
        get_track_points=_get_track_points,
        get_apex_live=_get_apex_live,
    )

    def _apply_cfg(cfg: dict[str, Any]) -> None:
        manager.apply_config(cfg)

    def _do_reset() -> None:
        new_cfg = manager.reset_positions()
        _schedule_patch(
            {
                "overlays": new_cfg,
                "_game": cfg_game["value"],
                "_silent": True,
                "_skip_overlay_callbacks": True,
                "_overlays_reset_done": last_reset_seq["value"],
            }
        )

    sigs.config_changed.connect(_apply_cfg)
    sigs.reset_requested.connect(_do_reset)
    sigs.quit_requested.connect(qt_app.quit)

    def _apply_inbox_msg(msg: dict[str, Any]) -> None:
        apply_bridge_messages_to_state(shared_state, msg)
        apply_bridge_voice_phase(apex_live, msg)
        mtype = msg.get("type")
        if mtype == "fast":
            apex_live["voice_rms"] = float(msg.get("voice_rms") or 0.0)
            apex_live["output_rms"] = float(msg.get("output_rms") or 0.0)
            speaking_now = bool(msg.get("is_speaking", False))
            apex_live["is_speaking"] = speaking_now
            v_st = (
                str(msg.get("voice_status") or "disabled")
                if msg.get("voice_status") is not None
                else str(apex_live.get("voice_status") or "disabled")
            )
            apex_live["voice_status"] = v_st
            if speaking_now or v_st in ("ptt_recording", "thinking", "processing", "transcribing"):
                apex_live["last_activity_ts"] = time.time()
            return
        if mtype != "state":
            return
        pts = msg.get("track_map_points")
        tname = shared_state.track_name
        if isinstance(pts, list) and tname and tname != "Unknown":
            track_points_cache[tname] = [(float(p[0]), float(p[1])) for p in pts if len(p) >= 2]
        voice_msg = msg.get("voice")
        if isinstance(voice_msg, dict):
            apex_live["voice_enabled"] = bool(voice_msg.get("enabled", False))
            apex_live["voice_status"] = str(voice_msg.get("status") or "disabled")
            apex_live["is_speaking"] = bool(voice_msg.get("is_speaking", False))
        feed_msg = bridge_feed_items(msg)
        if feed_msg is not None:
            feed_cache["items"] = feed_msg
            sig_parts = []
            for kind_key, target_key in (("pilot", "last_pilot"), ("radio", "last_reply"), ("pit", "last_action")):
                found = next(
                    (it for it in reversed(feed_msg) if isinstance(it, dict) and it.get("kind") == kind_key),
                    None,
                )
                apex_live[target_key] = dict(found) if found is not None else None
                sig_parts.append(f"{found.get('time', '')}|{found.get('text', '')}" if isinstance(found, dict) else "")
            cur_sig = "||".join(sig_parts)
            if cur_sig != last_feed_sig["value"]:
                if last_feed_sig["value"] or any(sig_parts):
                    apex_live["last_activity_ts"] = time.time()
                last_feed_sig["value"] = cur_sig
        ov_msg = msg.get("overlays")
        if isinstance(ov_msg, dict) and isinstance(ov_msg.get("apex_ai"), dict):
            apex_live["show_context_cards"] = bool(ov_msg["apex_ai"].get("show_context_cards", False))
        if isinstance(ov_msg, dict):
            cfg_game["value"] = msg.get("settings_game")
            serialized = json.dumps(ov_msg, sort_keys=True)
            if serialized != last_cfg_json["value"]:
                last_cfg_json["value"] = serialized
                manager.apply_config(ov_msg)
        reset_seq = int(msg.get("overlays_reset_seq") or 0)
        if reset_seq > last_reset_seq["value"]:
            last_reset_seq["value"] = reset_seq
            _do_reset()

    import json

    def _pump_inbox() -> None:
        with inbox_lock:
            st_msg = pending_inbox["state"]
            fast_msg = pending_inbox["fast"]
            pending_inbox["state"] = None
            pending_inbox["fast"] = None
        if st_msg is not None:
            _apply_inbox_msg(st_msg)
        if fast_msg is not None:
            _apply_inbox_msg(fast_msg)

    def _ws_thread() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        patch_loop_ref["loop"] = loop

        async def _run() -> None:
            while not stop_event.is_set():
                try:
                    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10.0)) as sess:
                        async with sess.ws_connect(ws_url, heartbeat=15.0) as ws:
                            ws_status["ever_connected"] = True
                            ws_status["last_ok_mono"] = time.monotonic()
                            async for raw in ws:
                                if stop_event.is_set():
                                    break
                                if raw.type != aiohttp.WSMsgType.TEXT:
                                    continue
                                ws_status["last_ok_mono"] = time.monotonic()
                                try:
                                    msg = json.loads(raw.data)
                                except ValueError:
                                    continue
                                mtype = msg.get("type")
                                if mtype in ("state", "fast"):
                                    with inbox_lock:
                                        pending_inbox[mtype] = msg
                except Exception:
                    await asyncio.sleep(0.4)

        try:
            loop.run_until_complete(_run())
        finally:
            patch_loop_ref["loop"] = None
            loop.close()

    worker = threading.Thread(target=_ws_thread, name="ApexOverlayHostWS", daemon=True)
    worker.start()

    pump_timer = QTimer()
    pump_timer.timeout.connect(_pump_inbox)
    pump_timer.start(33)

    watchdog = QTimer()

    def _check_alive() -> None:
        if not _is_pid_alive(parent_pid):
            stop_event.set()
            sigs.quit_requested.emit()
            return
        idle = time.monotonic() - ws_status["last_ok_mono"]
        if ws_status["ever_connected"] and idle > 3.0:
            stop_event.set()
            sigs.quit_requested.emit()
        elif not ws_status["ever_connected"] and idle > 8.0:
            stop_event.set()
            sigs.quit_requested.emit()

    watchdog.timeout.connect(_check_alive)
    watchdog.start(500)

    try:
        qt_app.exec()
    finally:
        stop_event.set()
        pump_timer.stop()
        watchdog.stop()
        manager.close_all()
        worker.join(timeout=1.5)
        gc_guard.uninstall()
