from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import asdict
import hmac
import io
import json
import logging
import math
from pathlib import Path
import socket
import threading
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import quote
import wave
import webbrowser

from aiohttp import web
import numpy as np

from src.actions.spoken import pit_menu_lines
from src.audio.radio_fx import apply_radio_filter
from src.audio.tts_client import list_voice_catalog
from src.input.ptt import capture_ptt_binding_paused, format_ptt_binding, list_ptt_controllers
from src.input.wheel_catalog import (
    DEFAULT_WHEEL_MODEL_ID,
    WHEEL_SPECS_BY_ID,
    detect_connected_wheel,
    list_wheel_catalog_dicts,
    match_wheel_from_controllers,
)
from src.obs.overlay_server import OBS_LOCAL_DIR, OBS_OVERLAY_SPECS, _serialize_rival
from src.rules.engine import RulesEngine
from src.telemetry.car_brands import detect_car_category
from src.telemetry.display_mode import FULLSCREEN_FIX
from src.telemetry.game import GAMES, game_name, game_profile
from src.telemetry.irating_calc import format_irating_k
from src.telemetry.session_store import SessionStore
from src.ui import help_content, radio_feed
from src.telemetry.state import (
    RaceState,
    compute_fuel_strategy,
    decode_pit_service_plan,
    display_fuel_margin_laps,
    display_range,
    display_tire_wear,
    format_lap_time,
    range_lasts_to_finish,
)
from src.updater.install_job import UpdateInstallJob, can_install
from src.updater.integrity import verify_self_integrity
from src.updater.updater import check_for_updates
from src.version import __version__, get_resource_path

if TYPE_CHECKING:
    from src.diagnostics.crash_reporter import CrashReport
    from src.main import RaceEngineerApp

logger = logging.getLogger(__name__)

_ALLOWED_EXACT_URLS = {
    "https://aistudio.google.com/apikey",
    "https://console.groq.com/keys",
    "https://openrouter.ai/keys",
    "https://console.x.ai/",
    "https://platform.openai.com/api-keys",
    "https://ollama.com/download",
    "https://discord.gg/dFawEuKMbr",
    "https://github.com/ErikPervious/apex-ai",
    "https://www.youtube.com/@PerviousEight47",
}


def is_allowed_external_url(url: str) -> bool:
    clean = (url or "").strip()
    if clean in _ALLOWED_EXACT_URLS:
        return True
    if clean.startswith("https://github.com/ErikPervious/apex-ai/"):
        return True
    if clean.startswith("https://www.youtube.com/watch?v=") and len(clean) <= 160:
        return True
    if clean.startswith("https://youtu.be/") and len(clean) <= 80:
        return True
    return False


def _find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def detect_lan_ip() -> str:
    """Detecta o IP local da maquina na LAN sem enviar pacotes."""
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = str(sock.getsockname()[0] or "").strip()
        return ip if ip else "127.0.0.1"
    except OSError:
        try:
            ip = socket.gethostbyname(socket.gethostname())
            return ip if ip and not ip.startswith("127.") else "127.0.0.1"
        except OSError:
            return "127.0.0.1"
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


def is_loopback_remote(remote: str | None) -> bool:
    if not remote:
        return False
    addr = remote.strip().lower()
    return addr in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


_LAN_ADMIN_ROUTES: set[tuple[str, str]] = {
    ("GET", "/api/settings"),
    ("PATCH", "/api/settings"),
    ("POST", "/api/open-url"),
    ("POST", "/api/ptt/capture"),
    ("POST", "/api/voices/select"),
    ("POST", "/api/obs/preview"),
    ("POST", "/api/overlays/reset"),
    ("POST", "/api/companion/regenerate-pin"),
    ("POST", "/api/allinone/open-window"),
    ("POST", "/api/ai/test"),
    ("POST", "/api/mic/test/meter"),
    ("POST", "/api/mic/test/listen"),
    ("POST", "/api/voice/test"),
    ("GET", "/api/settings/catalog"),
    ("POST", "/api/alerts/example"),
    ("POST", "/api/slang/example"),
    ("GET", "/api/updates/status"),
    ("POST", "/api/updates/install"),
    ("GET", "/api/crash"),
    ("POST", "/api/crash/dismiss"),
}

_LAN_CONTROL_ROUTES: set[tuple[str, str]] = {
    ("POST", "/api/pit"),
    ("POST", "/api/command"),
    ("POST", "/api/mic/toggle"),
    ("POST", "/api/radio/replay"),
}


_WS_SEND_TIMEOUT_SEC = 1.0
_BUILD_ERROR_LOG_EVERY_SEC = 30.0
_WHEEL_REFRESH_SEC = 15.0  # mesmo prazo do cache de detect_connected_wheel
_BAD_JSON = "JSON inválido"
_BAD_BODY = "Payload deve ser objeto JSON"


# Recusa de /api/pit sem simulador; a tela desabilita os botoes com o mesmo motivo
def pit_no_sim_error(game: str) -> str:
    return f"Sem simulador conectado: entre numa sessão do {game_name(game)}."




def _bad_request(error: str) -> web.Response:
    return web.json_response({"ok": False, "error": error}, status=400)


async def _read_json_object(request: web.Request) -> dict[str, Any] | web.Response:
    """Corpo JSON que tem de ser objeto; qualquer outra coisa vira a resposta 400 pronta."""
    try:
        body = await request.json()
    except Exception:
        return _bad_request(_BAD_JSON)
    if not isinstance(body, dict):
        return _bad_request(_BAD_BODY)
    return body


def _text_field(body: dict[str, Any], key: str) -> str | None:
    """Texto do campo, vazio se faltar; None quando veio com outro tipo."""
    value = body.get(key, "")
    return value.strip() if isinstance(value, str) else None


def _local_port_of(transport: Any) -> int | None:
    """Porta local por onde a conexao entrou (a do listener que a aceitou)."""
    if transport is None:
        return None
    try:
        sockname = transport.get_extra_info("sockname")
        return int(sockname[1]) if sockname else None
    except Exception:
        return None


def _abort_transport(transport: Any) -> None:
    try:
        if transport is not None and not transport.is_closing():
            transport.abort()
    except Exception:
        pass


def _safe_frontend_dist() -> Path:
    return get_resource_path("frontend", "dist")


def _heard_age(voice: Any) -> float | None:
    """Idade da ultima frase aceita, em segundos (interface/frase-ouvida-com-a-resposta); `None` sem frase."""
    age = getattr(voice, "last_heard_age_sec", None)
    return round(float(age), 1) if age is not None else None


def _build_banner(state: RaceState) -> dict[str, str]:
    if not state.connected and state.notice:
        return {"level": "warning", "text": state.notice, "sub": ""}
    if not state.connected:
        return {"level": "idle", "text": f"AGUARDANDO SESSÃO DO {game_name(state.game).upper()}", "sub": "Entre na pista ou abra o app no modo demonstração"}
    if "repair" in state.active_flags:
        return {"level": "critical", "text": "BANDEIRA DE REPARO OBRIGATÓRIO", "sub": "Entre nos boxes imediatamente"}
    if "black" in state.active_flags:
        return {"level": "critical", "text": "BANDEIRA PRETA ATIVA", "sub": "Verifique penalidade / direção de prova"}
    laps_left, limit = display_range(state)
    name = "ENERGIA VIRTUAL" if limit == "energy" else "COMBUSTÍVEL"
    needs_box = laps_left is not None and not range_lasts_to_finish(state)
    if needs_box and laps_left <= 1.5:
        return {
            "level": "critical",
            "text": f"{name} {'CRÍTICA' if limit == 'energy' else 'CRÍTICO'} — BOX NESTA VOLTA",
            "sub": f"Restam apenas {laps_left:.1f} voltas",
        }
    if needs_box and laps_left <= 3.0:
        return {
            "level": "warning",
            "text": f"{name} {'BAIXA' if limit == 'energy' else 'BAIXO'} — PLANEJE O BOX",
            "sub": f"Autonomia: {laps_left:.1f} voltas",
        }
    if "yellow" in state.active_flags or "yellow_waving" in state.active_flags or "caution" in state.active_flags:
        return {"level": "warning", "text": "BANDEIRA AMARELA NA PISTA", "sub": "Atenção à frente"}
    if state.rejoin_status == "hold":
        return {"level": "critical", "text": "REJOIN: SEGURE!", "sub": "Tráfego se aproximando"}
    if "blue" in state.active_flags:
        return {"level": "info", "text": "BANDEIRA AZUL", "sub": "Carro rápido atrás"}
    if state.notice:  # overlays/aviso-de-tela-cheia-exclusiva: o unico aviso que existe com o jogo conectado
        return {"level": "warning", "text": state.notice, "sub": FULLSCREEN_FIX}
    if state.weather.precipitation_pct >= 20:
        return {
            "level": "info",
            "text": f"CONDIÇÃO DE CHUVA ({state.weather.precipitation_pct:.0f}%)",
            "sub": state.weather.track_wetness.label_pt,
        }
    return {"level": "clear", "text": "", "sub": ""}


class WebUIBridge:
    """Ponte local (127.0.0.1) entre o backend Python e o frontend React em WebView2."""

    def __init__(
        self,
        app: RaceEngineerApp,
        host: str = "127.0.0.1",
        port: int = 0,
        frontend_dist: Path | None = None,
    ) -> None:
        self.app = app
        self.host = host
        self.requested_port = int(port)
        self.port = int(port)
        self.frontend_dist = frontend_dist or _safe_frontend_dist()
        self.assets_dir = get_resource_path("assets")
        self._integrity = verify_self_integrity()

        self._fuel_history: deque[dict[str, float | int]] = deque(maxlen=12)
        self._last_fuel_lap = -1
        self._pit_enter_ts: float | None = None
        self._last_pit_duration_sec: float | None = None
        self._was_on_pit_road = False
        self._open_allinone_cb: Callable[[str], bool] | None = None
        self._quit_cb: Callable[[], None] | None = None
        self._update_job = UpdateInstallJob()
        self._crashes: deque[tuple[int, CrashReport]] = deque(maxlen=5)
        self._crash_seq = 0
        self._crash_lock = threading.Lock()
        self._sessions_cache: dict[str, dict[str, Any]] = {}
        # Ultimo volante conhecido: no laco do servidor a enumeracao de controles so roda no executor
        self._wheel_detected: dict[str, Any] = match_wheel_from_controllers([])
        self._wheel_refresh_at = 0.0
        self._wheel_refreshing = False
        self._obs_specs_cache: tuple[int, list[dict[str, Any]]] | None = None
        self._track_map_cache: tuple[str, list[tuple[float, float]], list[list[float]]] | None = None
        self._help_audio_cache: OrderedDict[tuple[str, str, str, bool], bytes] = OrderedDict()
        # interface/ajuda-demonstracao-fala-real: o texto mostrado na lista e o que o audio fala
        self._help_demo_texts: dict[str, str] = {}
        self._help_demo_style = ""
        self._help_audio_lock = threading.Lock()

        self._ws_clients: set[web.WebSocketResponse] = set()
        self._ws_transports: dict[web.WebSocketResponse, Any] = {}
        self._ws_send_tasks: dict[web.WebSocketResponse, asyncio.Task[None]] = {}
        self._lan_transports: set[Any] = set()
        self._closed_lan_ports: set[int] = set()
        self._build_error_log: dict[str, float] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._runner: web.AppRunner | None = None
        self._lan_site: web.TCPSite | None = None
        self._lan_port: int | None = None
        self._lan_error: str = ""
        self._lan_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._start_error: Exception | None = None

        if hasattr(self.app, "set_companion_callback"):
            self.app.set_companion_callback(self.sync_companion_site)
        if hasattr(self.app, "register_cache_trim_callback"):
            self.app.register_cache_trim_callback(self.clear_help_audio_cache)

    def set_allinone_window_callback(self, cb: Callable[[str], bool] | None) -> None:
        self._open_allinone_cb = cb

    def set_quit_callback(self, cb: Callable[[], None] | None) -> None:
        self._quit_cb = cb

    def show_crash(self, report: CrashReport) -> None:
        """Mostra o erro inesperado no painel; o texto ja vem mascarado pelo CrashReport."""
        with self._crash_lock:
            self._crash_seq += 1
            self._crashes.append((self._crash_seq, report))

    def _first_crash(self) -> tuple[int, CrashReport] | None:
        with self._crash_lock:
            return self._crashes[0] if self._crashes else None

    def clear_help_audio_cache(self) -> None:
        with self._help_audio_lock:
            self._help_audio_cache.clear()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _track_fuel_history(self, state: RaceState) -> None:
        if not state.connected:
            if self._last_fuel_lap != -1:
                self._fuel_history.clear()
                self._last_fuel_lap = -1
            return
        lap = state.timing.current_lap
        if lap != self._last_fuel_lap and lap >= 0:
            self._last_fuel_lap = lap
            self._fuel_history.append({"lap": lap, "fuel_l": round(state.fuel.level_l, 2)})

    def _mic_test_active(self) -> bool:
        mic_test = getattr(self.app, "mic_test", None)
        return bool(mic_test is not None and mic_test.active)

    def _mic_level(self, voice: Any) -> float:
        """Nivel do microfone: o da escuta; com ela desligada e o teste aberto, o do stream do teste."""
        if voice is not None and bool(getattr(voice, "is_running", False)):
            return float(voice.last_rms)
        if self._mic_test_active():
            return float(self.app.mic_test.level())
        return float(voice.last_rms) if voice is not None else 0.0

    def build_fast_payload(self) -> dict[str, Any]:
        s = self.app.latest_state
        voice = self.app.voice
        return {
            "type": "fast",
            "connected": s.connected,
            "is_on_track": s.is_on_track,
            "speed_kph": round(s.speed_kph, 1),
            "gear": s.gear,
            "rpm": round(s.rpm, 0),
            "rpm_shift": round(s.rpm_shift or 7600.0, 0),
            "rpm_redline": round(s.rpm_redline or 8200.0, 0),
            "rpm_pct": round(max(0.0, min(1.0, float(s.rpm) / float(s.rpm_redline or s.rpm_shift or 8000.0))), 4),
            "car_left_right": int(s.car_left_right or 0),
            "throttle": round(s.inputs.throttle, 4),
            "brake": round(s.inputs.brake, 4),
            "clutch": round(s.inputs.clutch, 4),
            "steering_rad": round(s.inputs.steering_rad, 4),
            "abs_active": s.incidents.brake_abs_active,
            "delta_best_sec": round(s.timing.delta_to_best_sec, 3) if s.timing.delta_to_best_sec is not None else None,
            "delta_opt_sec": round(s.timing.delta_to_optimal_sec, 3) if s.timing.delta_to_optimal_sec is not None else None,
            "current_lap_time_sec": round(s.timing.current_lap_time_sec, 3) if s.timing.current_lap_time_sec and s.timing.current_lap_time_sec > 0 else 0.0,
            "lap_dist_pct": round(s.timing.lap_dist_pct, 4),
            "track_cars": [
                [int(r.car_idx), round(float(r.lap_dist_pct), 4)]
                for r in s.relative
                if r.lap_dist_pct >= 0.0 and not r.is_towing
            ],
            "pit_exit_pct": (
                round(float(s.pit_exit_projection["exit_lap_dist_pct"]), 4)
                if isinstance(s.pit_exit_projection, dict)
                and s.pit_exit_projection.get("exit_lap_dist_pct") is not None
                else None
            ),
            "voice_rms": round(self._mic_level(voice), 4),
            "output_rms": round(float(self.app.audio.output_rms), 4),
            "voice_status": voice.status if voice is not None else "disabled",
            "voice_phase": self.app.get_voice_view(s)["phase"],
            "is_speaking": bool(self.app.audio.is_speaking),
            "economy_mode": bool(getattr(self.app, "economy_mode", False)),
        }

    def build_state_payload(self) -> dict[str, Any]:
        s = self.app.latest_state
        self._track_fuel_history(s)
        stint = RulesEngine.estimate_stint_status(s)
        pit_plan = decode_pit_service_plan(s.pit.pit_sv_flags, s.pit.pit_sv_fuel_l, s.pit.pit_sv_tire_compound)
        pub_cfg = self.app.get_public_settings()
        voice = self.app.voice
        voice_now = self.app.get_voice_view(s)
        feed_all = self.app.get_recent_feed()
        wheel_detected = self._wheel_now()

        laps_total = (
            s.timing.current_lap + s.session_laps_remain
            if s.session_laps_remain is not None and 0 <= s.session_laps_remain < 500
            else None
        )
        time_str = "--:--"
        if s.session_time_remain_sec is not None and s.session_time_remain_sec > 0:
            tot = max(0, int(s.session_time_remain_sec))
            hh, rem = divmod(tot, 3600)
            mm, ss = divmod(rem, 60)
            time_str = f"{hh}:{mm:02d}:{ss:02d}" if hh > 0 else f"{mm:02d}:{ss:02d}"

        margin_laps = display_fuel_margin_laps(s)
        range_laps, range_limit = display_range(s)

        track_pts = self.app.get_track_map_points(s.track_name) if s.connected and s.track_name != "Unknown" else None
        track_pts_payload: list[list[float]] | None = None
        if track_pts:
            if (
                self._track_map_cache is not None
                and self._track_map_cache[0] == s.track_name
                and self._track_map_cache[1] == track_pts
            ):
                track_pts_payload = self._track_map_cache[2]
            else:
                track_pts_payload = [[round(x, 4), round(y, 4)] for x, y in track_pts]
                self._track_map_cache = (s.track_name, track_pts, track_pts_payload)

        obs_port = int(self.app.obs_server.port)
        if self._obs_specs_cache is not None and self._obs_specs_cache[0] == obs_port:
            obs_specs = self._obs_specs_cache[1]
        else:
            obs_specs = [
                {
                    "id": oid,
                    "label": label,
                    "width": w,
                    "height": h,
                    "url": f"http://127.0.0.1:{obs_port}/overlay/{oid}",
                    "local_file": str((OBS_LOCAL_DIR / f"{oid}.html").resolve()),
                }
                for oid, label, w, h in OBS_OVERLAY_SPECS
            ]
            self._obs_specs_cache = (obs_port, obs_specs)

        def _tire(corner: Any) -> dict[str, Any]:
            # telemetria/desgaste-num-campo-so: as telas leem so wear_pct e wear_estimated
            # sem simulador nao ha stint para estimar: a roda fica sem dado em vez de "~100% est."
            wear_pct, wear_estimated = display_tire_wear(
                corner.last_pit_wear_pct,
                stint.estimated_wear_pct if s.connected else None,
                stint.stint_laps,
                live_pct=corner.live_wear_pct,
            )
            return {
                "cold_pressure_bar": round(corner.cold_pressure_bar, 2) if corner.cold_pressure_bar is not None else None,
                "last_pit_temp_c": round(corner.last_pit_temp_c, 0) if corner.last_pit_temp_c is not None else None,
                "last_pit_wear_pct": round(corner.last_pit_wear_pct, 0) if corner.last_pit_wear_pct is not None else None,
                "wear_pct": wear_pct,
                "wear_estimated": wear_estimated,
                "live": s.supports("live_tires"),
                "live_temp_c": corner.live_temp_c,
                "live_wear_pct": corner.live_wear_pct,
                "compound": corner.compound,
            }

        player_row = next((r for r in s.standings if r.is_player), None)
        player_class_name = str(player_row.car_class_name or "") if player_row is not None else ""
        player_class_id = int(player_row.car_class_id or 0) if player_row is not None else 0
        player_car_number = str(player_row.car_number or "") if player_row is not None else ""
        class_rows = (
            [r for r in s.standings if int(r.car_class_id or 0) == player_class_id]
            if player_row is not None
            else list(s.standings)
        )
        class_position = int(player_row.class_position or 0) if player_row is not None else 0
        if class_position <= 0 and player_row is not None:
            class_position = s.player_position
        class_total = len(class_rows) if class_rows else s.total_cars

        # Track pit stop duration (in-lane timer)
        if not s.connected:
            self._pit_enter_ts = None
            self._last_pit_duration_sec = None
            self._was_on_pit_road = False
        else:
            in_pit_now = bool(s.pit.on_pit_road or s.pit.in_pit_stall)
            if in_pit_now and not self._was_on_pit_road:
                self._pit_enter_ts = time.monotonic()
            elif not in_pit_now and self._was_on_pit_road and self._pit_enter_ts is not None:
                dur = time.monotonic() - self._pit_enter_ts
                if dur >= 1.0:
                    self._last_pit_duration_sec = round(dur, 1)
                self._pit_enter_ts = None
            self._was_on_pit_road = in_pit_now

        # Session / class best and predicted lap
        all_bests = [r.best_lap_time_sec for r in s.standings if r.best_lap_time_sec and r.best_lap_time_sec > 10.0]
        if s.timing.best_lap_time_sec and s.timing.best_lap_time_sec > 10.0:
            all_bests.append(s.timing.best_lap_time_sec)
        session_best_sec = min(all_bests) if all_bests else None

        cls_bests = [r.best_lap_time_sec for r in class_rows if r.best_lap_time_sec and r.best_lap_time_sec > 10.0]
        if s.timing.best_lap_time_sec and s.timing.best_lap_time_sec > 10.0:
            cls_bests.append(s.timing.best_lap_time_sec)
        class_best_sec = min(cls_bests) if cls_bests else None

        predicted_lap_sec: float | None = None
        if (
            s.timing.best_lap_time_sec
            and s.timing.best_lap_time_sec > 10.0
            and s.timing.delta_to_best_sec is not None
        ):
            cand_pred = s.timing.best_lap_time_sec + s.timing.delta_to_best_sec
            if 10.0 < cand_pred < 600.0:
                predicted_lap_sec = round(cand_pred, 3)

        fuel_strat = compute_fuel_strategy(s)
        ref_lap_sec = (
            s.timing.best_lap_time_sec
            if (s.timing.best_lap_time_sec and s.timing.best_lap_time_sec > 10.0)
            else (
                s.timing.last_lap_time_sec
                if (s.timing.last_lap_time_sec and s.timing.last_lap_time_sec > 10.0)
                else (s.car_est_lap_time_sec if (s.car_est_lap_time_sec and s.car_est_lap_time_sec > 10.0) else None)
            )
        )
        fuel_time_sec = (
            round(s.fuel.laps_remaining * ref_lap_sec, 0)
            if (s.fuel.laps_remaining is not None and s.fuel.laps_remaining >= 0 and ref_lap_sec is not None)
            else None
        )
        audio_pub = pub_cfg.get("audio") or {}
        crash = self._first_crash()

        return {
            "type": "state",
            "version": __version__,
            "game": s.game,
            "game_name": game_name(s.game),
            "settings_game": pub_cfg.get("game", s.game),  # jogo de quem sao os `overlays` deste quadro
            "capabilities": sorted(s.capabilities),
            "integrity": {
                "verified": self._integrity.verified,
                "status": self._integrity.status,
                "detail": self._integrity.detail,
            },
            "session": {
                "connected": s.connected,
                "is_on_track": s.is_on_track,
                "source": s.source,
                "notice": s.notice,
                "session_type": s.session_type,
                "environment": s.session_environment,
                "track_name": s.track_name,
                "car_name": s.car_name,
                "car_category": detect_car_category(s.car_name, player_class_name),
                "position": s.player_position,
                "total_cars": s.total_cars,
                "car_number": player_car_number,
                "class_position": class_position,
                "class_total": class_total,
                "class_name": player_class_name,
                "lap": s.timing.current_lap,
                "laps_remain": s.session_laps_remain,
                "time_remain_sec": round(s.session_time_remain_sec, 1) if s.session_time_remain_sec is not None else None,
                "session_state": s.session_state,
                "race_finished": s.race_finished,
                "leader_lap_dist_pct": s.leader_lap_dist_pct,
                "leader_est_lap_sec": s.leader_est_lap_time_sec,
                "car_est_lap_sec": s.car_est_lap_time_sec,
                "laps_total": laps_total,
                "time_str": time_str,
                "sof": s.sof,
                "sof_k": format_irating_k(s.sof) if s.sof > 0 else "-.-k",
                "player_irating": s.player_irating,
                "player_irating_delta": s.player_irating_delta,
                "active_flags": list(s.active_flags),
                "rejoin_status": s.rejoin_status,
                "rejoin_gap_sec": round(s.rejoin_gap_sec, 1) if s.rejoin_gap_sec is not None else None,
                "car_left_right": s.car_left_right,
                "incidents": s.incidents.my_incident_count,
                "incident_limit": s.incidents.incident_limit,
            },
            "weather": {
                "track_temp_c": round(s.weather.track_temp_c, 1),
                "air_temp_c": round(s.weather.air_temp_c, 1),
                "wetness": s.weather.track_wetness.label_pt,
                "precipitation_pct": round(s.weather.precipitation_pct, 0),
                "wind_vel_kph": round(s.weather.wind_vel_kph, 1) if s.weather.wind_vel_kph is not None else None,
                "wind_dir_deg": round(s.weather.wind_dir_deg, 0) if s.weather.wind_dir_deg is not None else None,
                "track_rubber": s.weather.track_rubber_state,
                "skies": s.weather.skies_label,
            },
            # telemetria/lmu-dados-proprios: None no jogo que nao informa
            "energy": asdict(s.energy) if s.energy is not None else None,
            "fcy": s.fcy,
            "track_limits": asdict(s.track_limits) if s.track_limits is not None else None,
            "damage": asdict(s.damage) if s.damage is not None else None,
            "player_at_wheel": s.player_at_wheel,
            "banner": _build_banner(s),
            "diagnostics": {
                "water_temp_c": round(s.diagnostics.water_temp_c, 1) if s.diagnostics.water_temp_c is not None else None,
                "oil_temp_c": round(s.diagnostics.oil_temp_c, 1) if s.diagnostics.oil_temp_c is not None else None,
                "brake_bias_pct": round(s.diagnostics.brake_bias_pct, 1) if s.diagnostics.brake_bias_pct is not None else None,
                "tc_level": s.diagnostics.tc_level,
                "abs_level": s.diagnostics.abs_level,
                "ers_battery_pct": round(s.diagnostics.ers_battery_pct, 0) if s.diagnostics.ers_battery_pct is not None else None,
                "pit_repair_left_sec": round(s.diagnostics.pit_repair_left_sec, 0),
                "pit_opt_repair_left_sec": round(s.diagnostics.pit_opt_repair_left_sec, 0),
                "engine_warnings": list(s.diagnostics.engine_warning_labels),
            },
            "tires": {
                "compound": s.tires.compound_label or "D",
                "stint_laps": stint.stint_laps,
                "wear_level": stint.wear_level,
                "estimated_wear_pct": stint.estimated_wear_pct,
                "has_pit_measurement": bool(s.tires.has_pit_measurement),
                "pace_drop_sec": round(stint.pace_drop_sec, 3) if stint.pace_drop_sec is not None else 0.0,
                "fl": _tire(s.tires.fl),
                "fr": _tire(s.tires.fr),
                "rl": _tire(s.tires.rl),
                "rr": _tire(s.tires.rr),
            },
            "fuel": {
                "level_l": round(s.fuel.level_l, 1),
                "max_capacity_l": round(s.fuel.max_capacity_l, 1) if s.fuel.max_capacity_l else 100.0,
                "avg_per_lap_l": round(s.fuel.avg_per_lap_l, 2) if s.fuel.avg_per_lap_l is not None else None,
                "last_lap_used_l": round(s.fuel.last_lap_used_l, 2) if s.fuel.last_lap_used_l is not None else None,
                "laps_remaining": round(s.fuel.laps_remaining, 1) if s.fuel.laps_remaining is not None else None,
                "range_laps": round(range_laps, 1) if range_laps is not None else None,
                "range_limit": range_limit,
                "margin_laps": round(margin_laps, 1) if margin_laps is not None else None,
                "race_laps_remaining_est": fuel_strat.get("race_laps_remaining_est"),
                "fuel_needed_total_l": fuel_strat.get("fuel_needed_total_l"),
                "fuel_to_add_l": fuel_strat.get("fuel_to_add_l"),
                "can_finish_without_pit": fuel_strat.get("can_finish_without_pit"),
                "fuel_time_sec": fuel_time_sec,
                "pit_sv_fuel_l": round(s.pit.pit_sv_fuel_l, 1) if (s.pit.pit_sv_flags & 0x10) else 0.0,
                "history": list(self._fuel_history),
                "auto_fuel": pub_cfg.get("auto_fuel") or {},
            },
            "timing": {
                "current_lap_sec": round(s.timing.current_lap_time_sec, 3) if s.timing.current_lap_time_sec and s.timing.current_lap_time_sec > 0 else 0.0,
                "last_lap_sec": round(s.timing.last_lap_time_sec, 3) if s.timing.last_lap_time_sec else None,
                "best_lap_sec": round(s.timing.best_lap_time_sec, 3) if s.timing.best_lap_time_sec else None,
                "last_lap_str": format_lap_time(s.timing.last_lap_time_sec) if s.timing.last_lap_time_sec else "-:--.---",
                "best_lap_str": format_lap_time(s.timing.best_lap_time_sec) if s.timing.best_lap_time_sec else "-:--.---",
                "predicted_lap_sec": predicted_lap_sec,
                "predicted_lap_str": format_lap_time(predicted_lap_sec) if predicted_lap_sec else "-:--.---",
                "session_best_sec": round(session_best_sec, 3) if session_best_sec else None,
                "session_best_str": format_lap_time(session_best_sec) if session_best_sec else "-:--.---",
                "class_best_sec": round(class_best_sec, 3) if class_best_sec else None,
                "class_best_str": format_lap_time(class_best_sec) if class_best_sec else "-:--.---",
                "delta_best_sec": round(s.timing.delta_to_best_sec, 3) if s.timing.delta_to_best_sec is not None else None,
                "delta_opt_sec": round(s.timing.delta_to_optimal_sec, 3) if s.timing.delta_to_optimal_sec is not None else None,
                "recent_laps": [round(t, 3) for t in s.timing.recent_lap_times_sec[-8:]],
            },
            "pit": {
                "on_pit_road": s.pit.on_pit_road,
                "in_pit_stall": s.pit.in_pit_stall,
                "pit_limiter_on": s.pit.pit_limiter_on,
                "pit_speed_limit_kph": round(s.pit.pit_speed_limit_kph, 0) if s.pit.pit_speed_limit_kph else None,
                "fast_repairs_remaining": s.pit.fast_repairs_remaining,
                "pit_stops_count": int(s.pit.pit_stops_count or 0),
                "stint_laps": int(stint.stint_laps),
                "last_pit_duration_sec": self._last_pit_duration_sec,
                "scheduled": pit_plan,
                "menu": asdict(s.pit_menu) if s.pit_menu is not None else None,
                "menu_lines": pit_menu_lines(s.pit_menu) if s.pit_menu is not None else None,
                "exit_projection": s.pit_exit_projection,
            },
            "standings": [_serialize_rival(r) for r in s.standings],
            "relative": [_serialize_rival(r) for r in s.relative],
            "track_map_points": track_pts_payload,
            "track_map_progress": int(self.app.track_map.get_recording_progress()),
            "feed": radio_feed.conversation(feed_all),
            "system_notices": radio_feed.system_notices(feed_all),
            "race_control": self.app.get_race_control_log()[-20:],
            "voice": {
                "enabled": bool(voice and voice.is_running),
                "mode": voice.mode if voice else "wake_word",
                "status": voice.status if voice else "disabled",
                "phase": voice_now["phase"],
                "problem": voice_now["problem"],
                "wake_words": list(voice.wake_words) if voice else [],
                "stt_provider": voice.stt_provider if voice else "whisper",
                "groq_whisper_auto": bool(voice.groq_whisper_auto) if voice else True,
                "active_stt_engine": voice.active_stt_engine if voice else "whisper_local",
                "groq_key_available": bool(self.app.strategist.get_provider_key("groq")),
                "ptt_binding": self.app.ptt.binding,
                "ptt_formatted": format_ptt_binding(self.app.ptt.binding),
                "last_heard": voice.last_heard if voice else "",
                "last_heard_age_sec": _heard_age(voice),
                # com o painel da rede local ligado o `state` sai sem PIN: o texto ouvido fica de fora
                "last_discard": radio_feed.discard_view(
                    voice, share_heard=not bool(self._get_companion_cfg().get("enabled", False))
                ),
                "is_speaking": bool(self.app.audio.is_speaking),
                "tts_provider": audio_pub.get("tts_provider", "piper"),
                "piper_voice": audio_pub.get("piper_voice"),
                "edge_voice": audio_pub.get("edge_voice"),
                "active_voice_id": audio_pub.get("active_voice_id"),
                "volume": int(self.app.audio.volume_pct),
                "downloading_voice": self.app.downloading_voice_id,
            },
            "ai": {
                "configured": self.app.strategist.is_configured,
                "model": (pub_cfg.get("ai") or {}).get("model", self.app.strategist.model),
                "api_key_masked": self.app.strategist.get_api_key_masked(),
                "last_api_error": self.app.strategist.last_api_error,
                "active_provider": (pub_cfg.get("ai") or {}).get("active_provider"),
                "active_provider_label": (pub_cfg.get("ai") or {}).get("active_provider_label", ""),
                "last_provider_used": (pub_cfg.get("ai") or {}).get("last_provider_used"),
                "configured_count": int((pub_cfg.get("ai") or {}).get("configured_count", 0)),
            },
            "ui": pub_cfg.get("ui") or {},
            "performance": pub_cfg.get("performance") or {"economy_mode": bool(getattr(self.app, "economy_mode", False))},
            "ui_nav": self.app.get_ui_navigation_state(),
            "companion": {
                "enabled": bool(self._get_companion_cfg().get("enabled", False)),
                "allow_controls": bool(self._get_companion_cfg().get("allow_controls", False)),
                "port": int(self._get_companion_cfg().get("port", 4780)),
            },
            "overlays": pub_cfg.get("overlays") or {},
            "overlays_reset_seq": int(getattr(self.app, "overlays_reset_seq", 0)),
            # So o aviso de que ha erro: o estado tambem vai para o celular na rede local
            "crash_seq": crash[0] if crash is not None else 0,
            "wheel_info": {
                "detected": wheel_detected,
                "active_model": self._active_wheel_model(self._wheel_model_setting(pub_cfg), wheel_detected),
                "catalog": list_wheel_catalog_dicts(),
            },
            "obs": {
                **(pub_cfg.get("obs") or {}),
                "preview_mode": bool(self.app.obs_server.preview_mode),
                "specs": obs_specs,
            },
        }

    def _wheel_now(self) -> dict[str, Any]:
        """Volante detectado sem enumerar controles no laco do servidor.

        No laco devolve o ultimo resultado e, vencidos os 15 s, pede a nova leitura ao executor;
        fora dele (chamada direta, sem laco para segurar) detecta na hora.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._wheel_detected = detect_connected_wheel()
            return dict(self._wheel_detected)
        known = dict(self._wheel_detected)
        if not self._wheel_refreshing and time.monotonic() >= self._wheel_refresh_at:
            self._wheel_refreshing = True
            loop.run_in_executor(None, self._refresh_wheel)
        return known

    def _refresh_wheel(self) -> None:
        try:
            self._wheel_detected = detect_connected_wheel()
        except Exception as exc:
            self._log_build_error("o volante detectado", exc)
        finally:
            self._wheel_refresh_at = time.monotonic() + _WHEEL_REFRESH_SEC
            self._wheel_refreshing = False

    @staticmethod
    def _active_wheel_model(setting: Any, detected: dict[str, Any]) -> str:
        """Modelo escolhido a mao, se valido; senao o detectado (mesma regra de resolve_wheel_model, sem enumerar)."""
        chosen = str(setting or "").strip().lower()
        if chosen != "auto" and chosen in WHEEL_SPECS_BY_ID:
            return chosen
        return str(detected.get("model_id") or DEFAULT_WHEEL_MODEL_ID)

    @staticmethod
    def _wheel_model_setting(pub_cfg: dict[str, Any]) -> Any:
        overlays = pub_cfg.get("overlays")
        inputs = overlays.get("inputs") if isinstance(overlays, dict) else None
        return inputs.get("wheel_model") if isinstance(inputs, dict) else None

    def _get_companion_cfg(self) -> dict[str, Any]:
        if hasattr(self.app, "get_companion_settings"):
            return self.app.get_companion_settings()
        pub = self.app.get_public_settings()
        raw = pub.get("companion")
        comp = dict(raw) if isinstance(raw, dict) else {}
        return {
            "enabled": bool(comp.get("enabled", False)),
            "port": int(comp.get("port", 4780) or 4780),
            "allow_controls": bool(comp.get("allow_controls", False)),
            "pin": str(comp.get("pin") or "").strip(),
        }

    def build_companion_info(self, *, is_loopback: bool) -> dict[str, Any]:
        comp = self._get_companion_cfg()
        lan_ip = detect_lan_ip()
        port = int(comp.get("port", 4780))
        with self._lan_lock:
            active = self._lan_site is not None and self._lan_port == port
            err = self._lan_error
        allow_controls = bool(comp.get("allow_controls", False))
        pin = str(comp.get("pin") or "").strip()
        info: dict[str, Any] = {
            "enabled": bool(comp.get("enabled", False)),
            "active": active,
            "lan_ip": lan_ip,
            "port": port,
            "local_port": self.port,
            "dash_url": f"http://{lan_ip}:{port}/dash",
            "focus_url": f"http://{lan_ip}:{port}/focus",
            "allinone_url": f"http://{lan_ip}:{port}/allinone",
            "local_dash_url": f"http://127.0.0.1:{self.port}/dash",
            "local_focus_url": f"http://127.0.0.1:{self.port}/focus",
            "local_allinone_url": f"http://127.0.0.1:{self.port}/allinone",
            "allow_controls": allow_controls,
            "pin_required": allow_controls and bool(pin),
            "error": err,
        }
        if is_loopback:
            info["pin"] = pin
        return info

    async def _apply_companion_site_async(self) -> dict[str, Any]:
        if self._runner is None:
            return self.build_companion_info(is_loopback=True)
        comp = self._get_companion_cfg()
        want_enabled = bool(comp.get("enabled", False))
        want_port = int(comp.get("port", 4780))

        with self._lan_lock:
            cur_site = self._lan_site
            cur_port = self._lan_port

        need_stop = cur_site is not None and (not want_enabled or cur_port != want_port)
        if need_stop and cur_site is not None:
            # Primeiro a porta deixa de valer (o middleware passa a recusar), depois caem as conexoes abertas
            with self._lan_lock:
                self._lan_site = None
                self._lan_port = None
                self._lan_error = ""
                if cur_port is not None and cur_port != self.port:
                    self._closed_lan_ports.add(cur_port)
            try:
                await cur_site.stop()
            except Exception as exc:
                logger.warning("Falha ao parar listener LAN do Companion: %s", exc)
            self._drop_lan_connections()
            cur_site = None

        if want_enabled and cur_site is None:
            try:
                new_site = web.TCPSite(self._runner, host="0.0.0.0", port=want_port)
                await new_site.start()
                with self._lan_lock:
                    self._lan_site = new_site
                    self._lan_port = want_port
                    self._lan_error = ""
                    self._closed_lan_ports.discard(want_port)
                logger.info("Companion LAN ativo em http://%s:%d/dash", detect_lan_ip(), want_port)
            except OSError as exc:
                msg = f"Porta {want_port} indisponível: {exc}"
                with self._lan_lock:
                    self._lan_site = None
                    self._lan_port = None
                    self._lan_error = msg
                logger.warning("Falha ao abrir Companion LAN: %s", msg)
        elif not want_enabled:
            with self._lan_lock:
                self._lan_error = ""

        return self.build_companion_info(is_loopback=True)

    def _drop_lan_connections(self) -> None:
        """Fecha o que entrou pela rede: parar o site so fecha a escuta, WebSocket e keep-alive seguiriam atendidos."""
        for transport in list(self._lan_transports):
            _abort_transport(transport)
        self._lan_transports.clear()
        for ws, transport in list(self._ws_transports.items()):
            port = _local_port_of(transport)
            if port is not None and port != self.port:
                self._drop_ws_client(ws)

    def _came_by_closed_lan_port(self, request: web.Request) -> bool:
        """Pedido que chegou por uma porta do Companion ja fechada; os da porta ativa ficam registrados."""
        transport = request.transport
        port = _local_port_of(transport)
        if port is None or port == self.port:
            return False
        with self._lan_lock:
            active_port = self._lan_port
            was_closed = port in self._closed_lan_ports
        if port != active_port:
            return was_closed
        if transport not in self._lan_transports:
            self._lan_transports = {t for t in self._lan_transports if not t.is_closing()}
            self._lan_transports.add(transport)
        return False

    def sync_companion_site(self) -> dict[str, Any]:
        loop = self._loop
        if loop is None or not loop.is_running():
            return self.build_companion_info(is_loopback=True)
        fut = asyncio.run_coroutine_threadsafe(self._apply_companion_site_async(), loop)
        try:
            return fut.result(timeout=4.0)
        except Exception as exc:
            with self._lan_lock:
                self._lan_error = str(exc)
            return self.build_companion_info(is_loopback=True)

    @web.middleware
    async def _lan_security_middleware(self, request: web.Request, handler: Any) -> web.StreamResponse:
        if self._came_by_closed_lan_port(request):
            refused = web.json_response({"ok": False, "error": "Companion desligado."}, status=403)
            refused.force_close()
            return refused

        if is_loopback_remote(request.remote):
            return await handler(request)

        route_key = (request.method.upper(), request.path)
        if route_key in _LAN_ADMIN_ROUTES:
            return web.json_response(
                {"ok": False, "error": "Ação administrativa permitida apenas no PC principal."},
                status=403,
            )

        if route_key in _LAN_CONTROL_ROUTES:
            comp = self._get_companion_cfg()
            if not bool(comp.get("allow_controls", False)):
                return web.json_response(
                    {"ok": False, "error": "Modo somente leitura ativo no Companion.", "read_only": True},
                    status=403,
                )
            expected_pin = str(comp.get("pin") or "").strip()
            if not expected_pin:
                return web.json_response(
                    {"ok": False, "error": "Configure um PIN de 4 dígitos no PC principal.", "pin_required": True},
                    status=403,
                )
            supplied_pin = str(request.headers.get("X-Apex-Pin") or "").strip()
            if not supplied_pin:
                try:
                    body = await request.json()
                    if isinstance(body, dict):
                        supplied_pin = str(body.get("pin") or "").strip()
                except Exception:
                    supplied_pin = ""
            if not hmac.compare_digest(supplied_pin, expected_pin):
                return web.json_response(
                    {"ok": False, "error": "PIN inválido ou ausente.", "pin_required": True},
                    status=403,
                )

        return await handler(request)

    def _create_aiohttp_app(self) -> web.Application:
        wapp = web.Application(middlewares=[self._lan_security_middleware])
        wapp.router.add_get("/ws", self._handle_ws)
        wapp.router.add_get("/api/state", self._handle_get_state)
        wapp.router.add_get("/api/companion/info", self._handle_companion_info)
        wapp.router.add_post("/api/companion/regenerate-pin", self._handle_companion_regenerate_pin)
        wapp.router.add_post("/api/command", self._handle_command)
        wapp.router.add_post("/api/pit", self._handle_pit)
        wapp.router.add_post("/api/mic/toggle", self._handle_mic_toggle)
        wapp.router.add_post("/api/radio/replay", self._handle_radio_replay)
        wapp.router.add_post("/api/mic/test/meter", self._handle_mic_test_meter)
        wapp.router.add_post("/api/mic/test/listen", self._handle_mic_test_listen)
        wapp.router.add_post("/api/voice/test", self._handle_voice_test)
        wapp.router.add_post("/api/alerts/example", self._handle_alert_example)
        wapp.router.add_post("/api/slang/example", self._handle_slang_example)
        wapp.router.add_get("/api/settings", self._handle_get_settings)
        wapp.router.add_get("/api/settings/catalog", self._handle_settings_catalog)
        wapp.router.add_patch("/api/settings", self._handle_patch_settings)
        wapp.router.add_get("/api/devices", self._handle_devices)
        wapp.router.add_post("/api/ptt/capture", self._handle_ptt_capture)
        wapp.router.add_get("/api/sessions", self._handle_list_sessions)
        wapp.router.add_get("/api/sessions/{session_id}", self._handle_session_detail)
        wapp.router.add_post("/api/sessions/{session_id}/debrief", self._handle_session_debrief)
        wapp.router.add_get("/api/help/demos", self._handle_help_demos)
        wapp.router.add_get("/api/help/demos/{demo_id}/audio", self._handle_help_demo_audio)
        wapp.router.add_get("/api/updates/check", self._handle_check_updates)
        wapp.router.add_get("/api/updates/status", self._handle_update_status)
        wapp.router.add_post("/api/updates/install", self._handle_install_update)
        wapp.router.add_get("/api/crash", self._handle_get_crash)
        wapp.router.add_post("/api/crash/dismiss", self._handle_dismiss_crash)
        wapp.router.add_get("/api/voices", self._handle_list_voices)
        wapp.router.add_post("/api/voices/select", self._handle_select_voice)
        wapp.router.add_post("/api/obs/preview", self._handle_obs_preview)
        wapp.router.add_post("/api/overlays/reset", self._handle_overlays_reset)
        wapp.router.add_post("/api/allinone/open-window", self._handle_open_allinone_window)
        wapp.router.add_post("/api/ai/test", self._handle_ai_test)
        wapp.router.add_post("/api/open-url", self._handle_open_url)
        wapp.router.add_get("/dash", self._handle_spa)
        wapp.router.add_get("/focus", self._handle_spa)
        wapp.router.add_get("/allinone", self._handle_spa)

        if self.assets_dir.is_dir():
            wapp.router.add_static("/assets/", path=str(self.assets_dir), show_index=False)

        dist_assets = self.frontend_dist / "app-assets"
        if dist_assets.is_dir():
            wapp.router.add_static("/app-assets/", path=str(dist_assets), show_index=False)

        wapp.router.add_get("/{tail:.*}", self._handle_spa)
        return wapp

    async def _handle_companion_info(self, request: web.Request) -> web.Response:
        return web.json_response(self.build_companion_info(is_loopback=is_loopback_remote(request.remote)))

    async def _handle_companion_regenerate_pin(self, _request: web.Request) -> web.Response:
        if hasattr(self.app, "regenerate_companion_pin"):
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self.app.regenerate_companion_pin)
        return web.json_response({"ok": True, **self.build_companion_info(is_loopback=True)})

    async def _handle_spa(self, request: web.Request) -> web.StreamResponse:
        tail = request.match_info.get("tail", "").lstrip("/")
        if self.frontend_dist.is_dir():
            if tail:
                cand = (self.frontend_dist / tail).resolve()
                try:
                    cand.relative_to(self.frontend_dist.resolve())
                    if cand.is_file():
                        return web.FileResponse(cand)
                except ValueError:
                    return web.Response(status=403, text="Forbidden")
            index_file = self.frontend_dist / "index.html"
            if index_file.is_file():
                return web.FileResponse(
                    index_file,
                    headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
                )
        return web.Response(
            text="Frontend build ausente. Execute: cd frontend && npm run build",
            content_type="text/plain",
            status=503,
        )

    async def _handle_ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20.0)
        await ws.prepare(request)
        self._ws_transports[ws] = request.transport
        self._ws_clients.add(ws)
        try:
            # Sem estado agora (erro ao montar), a conexao fica: o laco manda o proximo quadro
            self._send_frames(ws, self._build_frames(send_state=True, state_first=True))
            async for _msg in ws:
                pass
        finally:
            self._forget_ws_client(ws)
        return ws

    async def _handle_get_state(self, _request: web.Request) -> web.Response:
        return web.json_response(self.build_state_payload())

    async def _handle_command(self, request: web.Request) -> web.Response:
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        text = _text_field(body, "text")
        if text is None:
            return _bad_request("Texto deve ser uma frase")
        if not text:
            return _bad_request("Texto vazio")
        turn = self.app._add_feed("pilot", "PILOTO", text)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: self.app.handle_command(text, feed_turn=turn))
        return web.json_response({"ok": True, "state": self.build_state_payload()})

    async def _handle_pit(self, request: web.Request) -> web.Response:
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        action = _text_field(body, "action")
        if action is None:
            return _bad_request("Ação deve ser texto")
        action = action.lower()
        fuel_liters = 0.0
        macro_idx = 1
        if action == "fuel":
            raw_liters = body.get("liters", 0)
            if isinstance(raw_liters, bool) or not isinstance(raw_liters, (int, float)) or not math.isfinite(raw_liters):
                return _bad_request("Litros deve ser um número")
            fuel_liters = float(raw_liters)
        elif action == "chat":
            macro_idx = body.get("macro", 1)
            if isinstance(macro_idx, bool) or not isinstance(macro_idx, int):
                return _bad_request("Macro deve ser um número inteiro de 1 a 15")
        state = self.app.latest_state
        pit = self.app.pit

        # interface/botao-sem-acao-desabilitado: sem simulador nada e enviado, e a resposta diz isso
        if not state.connected:
            return web.json_response({"ok": False, "error": pit_no_sim_error(self.app.active_game), "reason": "disconnected"}, status=409)

        refusal = self.app.refuse_box_command(chat=action in ("chat", "box_this_lap"))
        if refusal is not None:
            return web.json_response({"ok": False, "error": refusal, "reason": "unsupported"}, status=409)

        def _exec() -> str:
            if action == "fuel_auto":
                liters = pit.set_fuel_to_finish(state)
                if liters is not None:
                    self.app.auto_fuel.notify_manual_override()
                    if liters <= 0.0:
                        return "Tanque já suficiente até o fim — abastecimento desmarcado."
                    return f"Combustível automático ajustado para {liters:.0f} L."
                return "Ainda sem média por volta."
            if action == "fuel":
                pit.set_fuel(fuel_liters)
                self.app.auto_fuel.notify_manual_override()
                return f"Combustível ajustado para {fuel_liters:.0f} L."
            if action == "tires_all":
                pit.change_all_tires()
                return "Troca dos 4 pneus ativada."
            if action == "tires_front":
                pit.change_tires(lf=True, rf=True, lr=False, rr=False)
                return "Troca dos pneus dianteiros ativada."
            if action == "tires_none":
                pit.clear_tires()
                return "Troca de pneus desmarcada."
            if action == "windshield":
                pit.tearoff_windshield()
                return "Limpeza de para-brisa ativada."
            if action == "fast_repair":
                pit.fast_repair()
                return "Reparo rápido marcado."
            if action == "clear":
                pit.clear_all()
                self.app.auto_fuel.notify_manual_override()
                return "Serviços de box limpos."
            if action == "box_this_lap":
                pit.send_chat_macro(1)
                return "Mensagem de chat nº 1 enviada (aviso de box)."
            if action == "chat":
                if 1 <= macro_idx <= 15:
                    pit.send_chat_macro(macro_idx)
                    return f"Mensagem de chat nº {macro_idx} enviada."
            raise ValueError(f"Ação desconhecida: {action}")

        loop = asyncio.get_running_loop()
        try:
            msg = await loop.run_in_executor(None, lambda: self.app.run_direct_pit_change(_exec))
        except ValueError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)
        self.app._add_feed("pit", "PIT", msg)
        return web.json_response({"ok": True, "message": msg, "state": self.build_state_payload()})

    async def _handle_radio_replay(self, _request: web.Request) -> web.Response:
        """interface/ouvir-de-novo: a ultima fala do engenheiro volta para a fila do player."""
        result = self.app.replay_last_engineer()
        if result == "empty":
            return web.json_response({"ok": False, "error": "Ainda não há fala do engenheiro para repetir."}, status=404)
        if result == "busy":
            return web.json_response({"ok": False, "error": "A repetição já está na fila."}, status=409)
        return web.json_response({"ok": True})

    async def _handle_mic_test_meter(self, _request: web.Request) -> web.Response:
        """interface/teste-de-microfone-e-voz: abre ou renova a janela em que o nivel e medido sem sessao."""
        loop = asyncio.get_running_loop()
        try:
            # `is_available` confere arquivo de modelo: fora do laco (interface/disco-fora-do-laco)
            result = await loop.run_in_executor(None, self.app.open_mic_meter)
        except RuntimeError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=503)
        if result.get("error"):
            # A janela esta aberta, mas o microfone nao abriu: a tela mostra o motivo em vez da barra parada
            return web.json_response({"ok": False, "error": result["error"]}, status=503)
        return web.json_response({"ok": True, "listening": result["listening"]})

    async def _handle_mic_test_listen(self, request: web.Request) -> web.Response:
        """"Fale algo": a transcricao volta so nesta resposta, para o PC que pediu (rota administrativa)."""
        reply = False
        if request.can_read_body:
            body = await _read_json_object(request)
            if isinstance(body, web.Response):
                return body
            reply = body.get("reply", False)
            if not isinstance(reply, bool):
                return _bad_request("reply deve ser verdadeiro ou falso")
        loop = asyncio.get_running_loop()
        try:
            result = await loop.run_in_executor(None, lambda: self.app.run_mic_listen_test(reply=reply))
        except RuntimeError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=409)
        return web.json_response(result)

    async def _handle_voice_test(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        accepted = await loop.run_in_executor(None, self.app.speak_voice_test)
        if not accepted:
            return web.json_response(
                {"ok": False, "error": "A voz está ocupada com outra fala. Espere terminar e teste de novo."}, status=409
            )
        return web.json_response({"ok": True})

    async def _handle_alert_example(self, request: web.Request) -> web.Response:
        """interface/alerta-com-quando-e-ouvir: toca a frase de exemplo de um alerta, fora do feed."""
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        rule = body.get("rule")
        loop = asyncio.get_running_loop()
        try:
            text = await loop.run_in_executor(None, lambda: self.app.speak_alert_example(rule))
        except ValueError as exc:
            return _bad_request(str(exc))
        if text is None:
            return web.json_response(
                {"ok": False, "error": "A voz está ocupada com este exemplo. Espere terminar e ouça de novo."}, status=409
            )
        return web.json_response({"ok": True, "text": text})

    async def _handle_slang_example(self, request: web.Request) -> web.Response:
        """interface/giria-ouvir: fala o exemplo (ou a expressao) de uma giria, fora do feed."""
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        wanted = body.get("text")
        loop = asyncio.get_running_loop()
        try:
            text = await loop.run_in_executor(None, lambda: self.app.speak_slang_example(wanted))
        except ValueError as exc:
            return _bad_request(str(exc))
        if text is None:
            return web.json_response(
                {"ok": False, "error": "A voz está ocupada com o exemplo anterior. Espere terminar e ouça de novo."},
                status=409,
            )
        return web.json_response({"ok": True, "text": text})

    async def _handle_settings_catalog(self, _request: web.Request) -> web.Response:
        """Padroes de fabrica e catalogo dos alertas; o arquivo de padroes e lido fora do laco."""
        loop = asyncio.get_running_loop()
        return web.json_response(await loop.run_in_executor(None, self.app.get_settings_catalog))

    async def _handle_mic_toggle(self, _request: web.Request) -> web.Response:
        voice = self.app.voice
        if voice is None:
            return web.json_response({"ok": False, "error": "Microfone indisponível"}, status=400)
        want_on = not voice.is_running
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(
                None, lambda: self.app.apply_settings_update({"voice": {"enabled": want_on}, "_silent": True})
            )
        except (ValueError, TypeError) as exc:
            return _bad_request(str(exc))
        return web.json_response({"ok": True, "enabled": voice.is_running})

    async def _handle_get_settings(self, request: web.Request) -> web.Response:
        game = request.query.get("game")
        if game is not None and game not in GAMES:
            return _bad_request("Jogo desconhecido.")
        return web.json_response(self.app.get_public_settings(game))

    async def _handle_patch_settings(self, request: web.Request) -> web.Response:
        patch = await _read_json_object(request)
        if isinstance(patch, web.Response):
            return patch
        loop = asyncio.get_running_loop()
        try:
            updated = await loop.run_in_executor(None, lambda: self.app.apply_settings_update(patch))
        except (ValueError, TypeError) as exc:
            # O app confere tudo antes de aplicar: entrada com tipo errado nao muda nada
            return _bad_request(str(exc) or "Configuração inválida")
        body: dict[str, Any] = {"ok": True, "settings": updated}
        warning = getattr(self.app, "last_settings_warning", None)
        if isinstance(warning, str) and warning:
            # Salvou em parte (ex.: o .env nao gravou): a tela nao pode anunciar tudo como salvo
            body["warning"] = warning
        return web.json_response(body)

    async def _handle_devices(self, _request: web.Request) -> web.Response:
        from src.audio.player import AudioPlayer
        from src.audio.voice_listener import WakeWordVoiceListener

        loop = asyncio.get_running_loop()
        inputs = await loop.run_in_executor(None, WakeWordVoiceListener.list_input_devices)
        outputs = await loop.run_in_executor(None, AudioPlayer.list_output_devices)
        controllers = await loop.run_in_executor(None, list_ptt_controllers)
        return web.json_response({"inputs": inputs, "outputs": outputs, "controllers": controllers})

    async def _handle_ptt_capture(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        # voz/captura-pausa-o-monitor
        captured = await loop.run_in_executor(
            None, lambda: capture_ptt_binding_paused(self.app.ptt, timeout_sec=10.0)
        )
        controllers = await loop.run_in_executor(None, list_ptt_controllers)
        return web.json_response(
            {
                "ok": bool(captured),
                "binding": captured,
                "formatted": format_ptt_binding(captured),
                "controllers": controllers,
            }
        )

    def _collect_sessions(self) -> list[dict[str, Any]]:
        store = self.app.session_store
        catalog = store.list_car_track_catalog()
        rows: list[dict[str, Any]] = []
        new_cache: dict[str, dict[str, Any]] = {}
        for item in catalog:
            car_slug = str(item.get("car_slug") or "")
            track_slug = str(item.get("track_slug") or "")
            if not car_slug or not track_slug:
                continue
            prof = store.load_profile(str(item.get("car") or car_slug), str(item.get("track") or track_slug))
            sessions = store.list_sessions(car_slug, track_slug)
            for idx, sess in enumerate(sessions):
                sid = f"{car_slug}__{track_slug}__{idx}"
                new_cache[sid] = {"meta": sess, "profile": prof, "car": item.get("car"), "track": item.get("track")}
                rows.append(
                    {
                        "id": sid,
                        "car": item.get("car") or car_slug,
                        "track": item.get("track") or track_slug,
                        "date": sess.get("date"),
                        "session_type": sess.get("session_type") or "Race",
                        "environment": sess.get("environment") or "offline",
                        "best_lap_sec": sess.get("best_lap_sec"),
                        "laps_completed": sess.get("laps_completed") or 0,
                        "incidents": sess.get("incidents") or 0,
                        "final_position": sess.get("final_position") or 0,
                        "total_cars": sess.get("total_cars") or 0,
                    }
                )
        rows.sort(key=lambda r: str(r.get("date") or ""), reverse=True)
        self._sessions_cache = new_cache
        return rows

    @staticmethod
    def _read_session_files(entry: dict[str, Any]) -> tuple[dict[str, Any], list[Any], Any]:
        """Telemetria, radio e KPIs de uma sessao salva; le disco, entao so roda no executor."""
        meta = entry["meta"]
        tel = SessionStore.load_session_telemetry(meta.get("telemetry_path"))
        radio = SessionStore.load_session_radio(meta.get("radio_path"))
        return tel, radio, SessionStore.compute_session_kpis(tel, entry.get("profile"))

    async def _handle_list_sessions(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        sessions = await loop.run_in_executor(None, self._collect_sessions)
        return web.json_response({"sessions": sessions})

    async def _handle_session_detail(self, request: web.Request) -> web.Response:
        sid = request.match_info.get("session_id", "")
        if sid not in self._sessions_cache:
            await asyncio.get_running_loop().run_in_executor(None, self._collect_sessions)
        entry = self._sessions_cache.get(sid)
        if entry is None:
            return web.json_response({"error": "Sessão não encontrada"}, status=404)
        meta = entry["meta"]
        tel, radio, kpis = await asyncio.get_running_loop().run_in_executor(None, self._read_session_files, entry)
        return web.json_response(
            {
                "id": sid,
                "car": entry.get("car"),
                "track": entry.get("track"),
                "meta": {k: v for k, v in meta.items() if k not in ("telemetry_path", "radio_path")},
                "kpis": kpis,
                "laps": tel.get("laps") or [],
                "corner_summary": tel.get("corner_summary") or [],
                "radio": radio[-80:],
            }
        )

    async def _handle_session_debrief(self, request: web.Request) -> web.Response:
        sid = request.match_info.get("session_id", "")
        if sid not in self._sessions_cache:
            await asyncio.get_running_loop().run_in_executor(None, self._collect_sessions)
        entry = self._sessions_cache.get(sid)
        if entry is None:
            return web.json_response({"error": "Sessão não encontrada"}, status=404)
        loop = asyncio.get_running_loop()
        debrief = await loop.run_in_executor(
            None,
            lambda: self.app.strategist.generate_post_race_debrief(
                SessionStore.load_session_telemetry(entry["meta"].get("telemetry_path")), entry.get("profile")
            ),
        )
        return web.json_response({"ok": True, "debrief": debrief})

    def _active_voice_id(self) -> str:
        pub_audio = (self.app.get_public_settings().get("audio") or {})
        return str(pub_audio.get("active_voice_id") or "piper:pt_BR-faber-medium")

    def _synthesize_help_demo_wav(self, demo_id: str, text: str) -> bytes | None:
        tts = getattr(self.app, "tts", None)
        if tts is None or not getattr(tts, "is_configured", False):
            return None
        voice_id = self._active_voice_id()
        tts_voice_name = str(getattr(tts, "voice_name", "") or "")
        rate_sig = str(getattr(tts, "speed", getattr(tts, "rate", "")) or "")
        radio_filter = bool(getattr(getattr(self.app, "audio", None), "radio_filter", False))
        # o texto entra na chave: trocar o estilo muda a frase do mesmo exemplo
        cache_key = (f"{demo_id}|{text}", f"{voice_id}|{tts_voice_name}", rate_sig, radio_filter)
        with self._help_audio_lock:
            cached = self._help_audio_cache.get(cache_key)
            if cached is not None:
                self._help_audio_cache.move_to_end(cache_key)
                return cached

        pcm = tts.synthesize_pcm(text)
        if not pcm:
            return None
        # Piper ajusta sample_rate real do .onnx.json durante a primeira sintese
        sr = int(getattr(tts, "sample_rate", 24000) or 24000)
        if radio_filter:
            arr = np.frombuffer(pcm, dtype=np.int16)
            if arr.size:
                pcm = apply_radio_filter(arr, sample_rate=sr, add_squelch=True).tobytes()

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm)
        wav_bytes = buf.getvalue()

        with self._help_audio_lock:
            self._help_audio_cache[cache_key] = wav_bytes
            self._help_audio_cache.move_to_end(cache_key)
            while len(self._help_audio_cache) > 8:
                self._help_audio_cache.popitem(last=False)
        return wav_bytes

    def _help_payload(self) -> dict[str, Any]:
        """Demonstracoes com a fala real no estilo de agora, grupos de comandos e os numeros das listas."""
        active_voice_id = self._active_voice_id()
        tts_ready = bool(getattr(getattr(self.app, "tts", None), "is_configured", False))
        game = self.app.active_game
        demos = help_content.public_demos(game)
        # Mesma frase enquanto estilo e jogo nao mudam: outra aba ou o celular nao trocam o texto de quem ja listou
        style = f"{game}:{help_content.alerts.PHRASE_BOOK.style}"
        if style == self._help_demo_style and all(d["id"] in self._help_demo_texts for d in demos):
            for demo in demos:
                demo["text"] = self._help_demo_texts[demo["id"]]
        else:
            self._help_demo_texts = {demo["id"]: demo["text"] for demo in demos}
            self._help_demo_style = style
        for demo in demos:
            demo["url"] = f"/api/help/demos/{demo['id']}/audio?v={quote(active_voice_id)}"
            demo["available"] = tts_ready  # sem voz configurada nao ha audio: nao existe gravacao pronta
        return {"demos": demos, "groups": help_content.public_groups(game), "facts": help_content.help_facts(game)}

    async def _handle_help_demos(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        return web.json_response(await loop.run_in_executor(None, self._help_payload))

    def _help_demo_text(self, demo: help_content.HelpDemo) -> str:
        """O texto que a tela mostrou para o exemplo; pedido direto, sem lista antes, resolve na hora."""
        shown = self._help_demo_texts.get(demo.id)
        if shown is None:
            shown = self._help_demo_texts[demo.id] = help_content.demo_text(demo)
        return shown

    async def _handle_help_demo_audio(self, request: web.Request) -> web.Response:
        demo_id = request.match_info.get("demo_id", "").strip()
        demo = help_content.find_demo(demo_id, self.app.active_game)
        if demo is None:
            return web.json_response({"error": "Exemplo não encontrado."}, status=404)

        loop = asyncio.get_running_loop()
        try:
            wav_bytes = await loop.run_in_executor(
                None,
                lambda: self._synthesize_help_demo_wav(demo_id, self._help_demo_text(demo)),
            )
        except Exception as exc:
            logger.warning("Falha ao sintetizar demo '%s' na voz ativa: %s", demo_id, exc)
            wav_bytes = None

        if wav_bytes:
            return web.Response(
                body=wav_bytes,
                content_type="audio/wav",
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
        return web.json_response({"error": "Áudio de exemplo indisponível."}, status=503)

    async def _handle_check_updates(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        res = await loop.run_in_executor(None, check_for_updates)
        rel = res.release
        return web.json_response(
            {
                "update_available": res.update_available,
                "current_version": res.current_version,
                "error": res.error,
                "release": (
                    {
                        "version": rel.version,
                        "title": rel.title,
                        "changelog": rel.changelog,
                        "release_url": rel.release_url,
                    }
                    if rel is not None
                    else None
                ),
                "can_install": can_install(rel),
            }
        )

    @staticmethod
    def _is_own_window(request: web.Request) -> bool:
        return request.host.split(":")[0] in ("127.0.0.1", "localhost")

    async def _handle_update_status(self, _request: web.Request) -> web.Response:
        return web.json_response(self._update_job.status())

    async def _handle_install_update(self, request: web.Request) -> web.Response:
        if request.headers.get("X-Apex-Action") != "install-update" or not self._is_own_window(request):
            return web.json_response({"ok": False, "error": "Pedido aceito só da janela do app."}, status=403)
        if not self._update_job.start(self._quit_cb):
            return web.json_response({"ok": False, "error": "Atualização já em andamento."}, status=409)
        return web.json_response({"ok": True})

    async def _handle_get_crash(self, request: web.Request) -> web.Response:
        if not self._is_own_window(request):
            return web.json_response({"ok": False, "error": "Pedido aceito só da janela do app."}, status=403)
        first = self._first_crash()
        if first is None:
            return web.json_response({"crash": None})
        seq, report = first
        return web.json_response(
            {
                "crash": {
                    "seq": seq,
                    "timestamp": report.timestamp,
                    "summary": f"{report.exc_type}: {report.exc_message}"[:240],
                    "location": report.location,
                    "issue_url": report.issue_url,
                    "log_file": report.log_path.name if report.log_path is not None else None,
                }
            }
        )

    async def _handle_dismiss_crash(self, request: web.Request) -> web.Response:
        """Fecha so o aviso que estava na tela; outro que tenha chegado aparece em seguida."""
        if not self._is_own_window(request):
            return web.json_response({"ok": False, "error": "Pedido aceito só da janela do app."}, status=403)
        seen = request.query.get("seq", "")
        with self._crash_lock:
            if self._crashes and str(self._crashes[0][0]) == seen:
                self._crashes.popleft()
        return web.json_response({"ok": True})

    async def _handle_list_voices(self, _request: web.Request) -> web.Response:
        pub_audio = (self.app.get_public_settings().get("audio") or {})
        return web.json_response(
            {
                "voices": list_voice_catalog(),
                "active_voice_id": pub_audio.get("active_voice_id"),
                "downloading_voice": self.app.downloading_voice_id,
            }
        )

    async def _handle_select_voice(self, request: web.Request) -> web.Response:
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        voice_id = _text_field(body, "voice_id")
        preview = body.get("preview", False)
        if not voice_id:
            return _bad_request("voice_id obrigatório")
        if not isinstance(preview, bool):
            return _bad_request("preview deve ser verdadeiro ou falso")
        loop = asyncio.get_running_loop()
        try:
            result = await loop.run_in_executor(
                None,
                lambda: self.app.select_voice(voice_id, download_if_missing=True, speak_sample=preview),
            )
        except ValueError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=500)
        return web.json_response({**result, "state": self.build_state_payload()})

    async def _handle_obs_preview(self, request: web.Request) -> web.Response:
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        enabled = body.get("enabled", False)
        if not isinstance(enabled, bool):
            return _bad_request("enabled deve ser verdadeiro ou falso")
        self.app.obs_server.set_preview_mode(enabled)
        return web.json_response({"ok": True, "preview_mode": bool(self.app.obs_server.preview_mode)})

    async def _handle_overlays_reset(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        if hasattr(self.app, "reset_overlay_positions"):
            ov_snap = await loop.run_in_executor(None, self.app.reset_overlay_positions)
        else:
            ov_snap = {}
        return web.json_response(
            {
                "ok": True,
                "overlays": ov_snap,
                "overlays_reset_seq": int(getattr(self.app, "overlays_reset_seq", 0)),
                "state": self.build_state_payload(),
            }
        )

    async def _handle_ai_test(self, request: web.Request) -> web.Response:
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        provider_id = (_text_field(body, "provider_id") or "").lower()
        api_key = body.get("api_key")
        key_id = body.get("key_id")
        model = body.get("model")
        base_url = body.get("base_url")
        if not provider_id:
            return _bad_request("provider_id obrigatório")
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None,
            lambda: self.app.strategist.test_provider(
                provider_id,
                api_key=str(api_key) if api_key is not None else None,
                key_id=str(key_id) if key_id is not None else None,
                model=str(model) if model is not None else None,
                base_url=str(base_url) if base_url is not None else None,
            ),
        )
        return web.json_response(result)

    async def _handle_open_allinone_window(self, _request: web.Request) -> web.Response:
        cb = self._open_allinone_cb
        target_url = f"{self.url.rstrip('/')}/allinone"
        if cb is not None:
            loop = asyncio.get_running_loop()
            try:
                ok = await loop.run_in_executor(None, lambda: bool(cb(target_url)))
                if ok:
                    return web.json_response({"ok": True, "mode": "native", "url": "/allinone"})
            except Exception as exc:
                logger.warning("Falha ao abrir janela nativa All-in-One: %s", exc)
        return web.json_response({"ok": False, "mode": "browser", "url": "/allinone"})

    async def _handle_open_url(self, request: web.Request) -> web.Response:
        body = await _read_json_object(request)
        if isinstance(body, web.Response):
            return body
        target = _text_field(body, "url") or ""
        if not is_allowed_external_url(target):
            return web.json_response({"ok": False, "error": "URL não autorizada"}, status=400)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: webbrowser.open(target))
        return web.json_response({"ok": True, "url": target})

    def _log_build_error(self, what: str, exc: Exception) -> None:
        """Registra o erro sem inundar o log: o mesmo erro, no maximo uma vez a cada 30 s."""
        key = f"{what}:{type(exc).__name__}:{exc}"
        now = time.monotonic()
        last = self._build_error_log.get(key)
        if last is not None and (now - last) < _BUILD_ERROR_LOG_EVERY_SEC:
            return
        if len(self._build_error_log) > 50:
            self._build_error_log.clear()
        self._build_error_log[key] = now
        logger.error("Falha ao montar %s para a interface: %s", what, exc, exc_info=exc)

    def _build_frames(self, *, send_state: bool, state_first: bool = False) -> list[str]:
        """Quadros ja em texto; o que falhar ao montar e registrado e fica de fora, sem derrubar o laco."""
        builders: list[tuple[str, Callable[[], dict[str, Any]]]] = [("o quadro rápido", self.build_fast_payload)]
        if send_state:
            builders.insert(0 if state_first else 1, ("o estado", self.build_state_payload))
        frames: list[str] = []
        for what, build in builders:
            try:
                frames.append(json.dumps(build()))
            except Exception as exc:
                self._log_build_error(what, exc)
        return frames

    def _forget_ws_client(self, ws: web.WebSocketResponse) -> None:
        self._ws_clients.discard(ws)
        self._ws_transports.pop(ws, None)
        self._ws_send_tasks.pop(ws, None)

    def _drop_ws_client(self, ws: web.WebSocketResponse) -> None:
        """Corta a conexao na hora: fechar com educacao esperaria o cliente que nao le."""
        transport = self._ws_transports.get(ws)
        self._forget_ws_client(ws)
        _abort_transport(transport)

    async def _send_with_deadline(self, ws: web.WebSocketResponse, frames: list[str]) -> None:
        try:
            async with asyncio.timeout(_WS_SEND_TIMEOUT_SEC):
                for frame in frames:
                    await ws.send_str(frame)
        except asyncio.CancelledError:
            raise
        except Exception:
            self._drop_ws_client(ws)

    def _send_frames(self, ws: web.WebSocketResponse, frames: list[str]) -> None:
        """Um envio por cliente de cada vez: quem ainda nao terminou o anterior perde este quadro e nao segura os outros."""
        if not frames:
            return
        if ws.closed:
            self._forget_ws_client(ws)
            return
        pending = self._ws_send_tasks.get(ws)
        if pending is not None and not pending.done():
            return
        self._ws_send_tasks[ws] = asyncio.get_running_loop().create_task(self._send_with_deadline(ws, frames))

    def _broadcast_plan(self, tick: int) -> tuple[float, bool]:
        connected = bool(self.app.latest_state.connected)
        if not connected:
            # interface/ritmo-do-websocket: com o teste de microfone aberto o medidor de nivel precisa andar
            return (0.10, tick % 5 == 0) if self._mic_test_active() else (0.5, True)
        if bool(getattr(self.app, "economy_mode", False)):
            return 0.10, tick % 5 == 0
        return 0.033, tick % 6 == 0

    async def _broadcast_loop(self) -> None:
        tick = 0
        while not self._stop_event.is_set():
            sleep_sec = 0.5
            try:
                sleep_sec, send_state = self._broadcast_plan(tick)
                if self._ws_clients:
                    frames = self._build_frames(send_state=send_state)
                    for ws in list(self._ws_clients):
                        self._send_frames(ws, frames)
            except Exception as exc:
                self._log_build_error("o envio", exc)
            tick += 1
            await asyncio.sleep(sleep_sec)

    def _run_server(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        bcast_task: asyncio.Task[None] | None = None
        try:
            chosen_port = self.requested_port if self.requested_port > 0 else _find_free_port(self.host)
            self.port = chosen_port
            wapp = self._create_aiohttp_app()
            runner = web.AppRunner(wapp, access_log=None, shutdown_timeout=1.5)
            self._runner = runner
            loop.run_until_complete(runner.setup())
            site = web.TCPSite(runner, host=self.host, port=self.port)
            loop.run_until_complete(site.start())
            if bool(self._get_companion_cfg().get("enabled", False)):
                loop.run_until_complete(self._apply_companion_site_async())
            bcast_task = loop.create_task(self._broadcast_loop())
            self._ready_event.set()
            loop.run_until_complete(bcast_task)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            self._start_error = exc
            self._ready_event.set()
            logger.exception("Erro no servidor WebUIBridge: %s", exc)
        finally:
            for ws in list(self._ws_clients):
                try:
                    loop.run_until_complete(asyncio.wait_for(ws.close(), timeout=0.5))
                except Exception:
                    pass
            for task in list(self._ws_send_tasks.values()):
                task.cancel()
            self._ws_clients.clear()
            self._ws_transports.clear()
            self._ws_send_tasks.clear()
            self._lan_transports.clear()
            with self._lan_lock:
                self._lan_site = None
                self._lan_port = None
            if self._runner is not None:
                try:
                    loop.run_until_complete(asyncio.wait_for(self._runner.cleanup(), timeout=1.5))
                except Exception:
                    pass
            loop.close()
            self._loop = None

    def start(self) -> str:
        if self.is_running:
            return self.url
        self._stop_event.clear()
        self._ready_event.clear()
        self._start_error = None
        self._thread = threading.Thread(target=self._run_server, name="ApexWebUIBridge", daemon=True)
        self._thread.start()
        self._ready_event.wait(timeout=5.0)
        if self._start_error is not None:
            raise RuntimeError(f"Falha ao iniciar WebUIBridge: {self._start_error}") from self._start_error
        return self.url

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
