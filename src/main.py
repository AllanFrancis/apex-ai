from __future__ import annotations

import argparse
import copy
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
import faulthandler
import gc
import json
import math
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time
import traceback
from typing import Any, TypeVar
import uuid

from dotenv import load_dotenv
import yaml

from src.actions.auto_fuel import AutoFuelConfig, AutoFuelController
from src.actions.command_router import CommandAction, REVERSIBLE_ACTION_DOMAINS, UI_TAB_LABELS
from src.actions import lmu_box, spoken
from src.actions.pit_controller import PitCommandRecord, PitController, plan_after_commands
from src.ai.env_config import (
    MALFORMED_API_KEY_MESSAGE,
    api_key_id,
    is_malformed_api_key,
    normalize_api_key,
    normalize_api_keys,
    save_env_api_keys,
)
from src.ai.providers import PROVIDER_MAP, normalize_provider_priority, validate_ollama_base_url
from src.ai.slang import SLANG_BOOK, normalize_slang, slang_example_text, slang_problem
from src.ai.strategist import RaceStrategist
from src.audio.alerts import (
    ENGINEER_STYLE_LABELS,
    PHRASE_BOOK,
    AlertPriority,
    normalize_style,
    player_first_name,
    scrub_driver_name,
)
from src.audio.devices import MAX_DEVICE_NAME, check_device_value
from src.audio.model_paths import (
    DEFAULT_PIPER_VOICE,
    DEFAULT_WHISPER_MODEL,
    download_piper_voice,
    is_piper_model_available,
    is_whisper_model_available,
)
from src.audio.player import AudioPlayer
from src.audio.tts_client import (
    EdgeTTSClient,
    PiperTTSClient,
    VOICE_CATALOG,
    _is_edge_runtime_available,
    create_offline_backup_tts,
    create_tts_client,
    list_voice_catalog,
)
from src.audio import voice_listener as voice_listener_mod
from src.audio.mic_test import LISTEN_SEC as MIC_LISTEN_SEC, MicTest, peak_rms
from src.audio.voice_listener import WakeWordVoiceListener
from src.audio.voice_state import voice_view
from src.diagnostics.crash_reporter import GlobalCrashManager
from src.diagnostics.single_instance import SingleInstanceGuard, hold_app_running_mutex
from src.input.hotkeys import HotkeyManager
from src.input.ptt import PushToTalkMonitor, format_ptt_binding
from src.obs.overlay_server import OBSOverlayServer
from src.rules.alert_catalog import (
    ALERT_CATALOG,
    CHATTER_LEVELS,
    chatter_coach_interval,
    chatter_global_cooldown,
    example_phrase,
    public_alert_catalog,
    public_settings_defaults,
)
from src.rules.engine import DEFAULT_ENABLED_RULES, RulesConfig, RulesEngine
from src.settings_store import PATH_GROUPS, SettingsStore, backup_flat_file, is_grouped, preferred_game, rule_exists, split_settings
from src.telemetry.base import TelemetryClient
from src.telemetry.display_mode import (
    FULLSCREEN_FIX,
    FULLSCREEN_NOTICE,
    FULLSCREEN_SPEECH,
    FullscreenWatch,
    exe_in_exclusive_fullscreen,
)
from src.telemetry.game import AUTO, GAMES, IRACING, LMU, LMU_EXE, GameDecision, GameSelector, available_games, game_name, game_profile
from src.telemetry.track_map import TrackMapBuilder, compute_pit_exit_projection
from src.telemetry.lap_analyzer import LapCornerAnalyzer
from src.telemetry import monitor as settings_loader
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import (
    SOURCE_MODES,
    create_client,
    ensure_settings_file,
    load_settings,
    local_api_config,
    read_settings_raw,
    render_plain,
)
from src.telemetry.session_store import SessionStore
from src.telemetry.state import RaceState
from src.ui import radio_feed
from src.obs.radio_caption import CaptionTracker
from src.version import get_resource_path, get_user_data_dir, is_frozen


_T = TypeVar("_T")

_READ_RETRY_SEC = 1.0
_READ_FAILURES_TO_DISCONNECT = 3
# Retornos ao piloto quando ele fala e nada acontece: chave na fila e intervalo minimo de cada um.
FEEDBACK_KEY_PREFIX = "feedback_"
WAKE_ACK_COOLDOWN_SEC = 5.0
NOT_UNDERSTOOD_COOLDOWN_SEC = 4.0
PTT_NO_SIM_COOLDOWN_SEC = 30.0
VOICE_TEST_KEY_PREFIX = "voice_sample_test_"  # frases fixas do teste de voz e do pedido de teste
MIC_OPEN_ERROR = "Não consegui abrir o microfone: {detail}. Confira o microfone escolhido e o cabo."
_SAME_ERROR_QUIET_SEC = 300.0


@dataclass(slots=True)
class _TelemetryLoopState:
    """O que o ciclo de telemetria lembra de uma leitura para a outra."""

    last_rules_eval: float = 0.0
    was_connected: bool = False
    disconnected_since: float | None = None
    standby_unloaded: bool = False
    last_session_key: tuple[str, str, str, int] | None = None
    read_failures: int = 0
    last_notice: str = ""
    fullscreen: FullscreenWatch = field(default_factory=FullscreenWatch)
    fullscreen_told: bool = False


SETTINGS_SCHEMA_VERSION = 2

_AIO_PRESETS: tuple[str, ...] = (
    "oled_hc",
    "f1_telemetry",
    "gt3_amber",
    "night_red",
    "paddock_green",
    "daylight_hc",
    "custom",
)
_AIO_COLOR_KEYS: tuple[str, ...] = (
    "bg",
    "surface",
    "surface_alt",
    "border",
    "text",
    "muted",
    "accent",
    "good",
    "warn",
    "bad",
    "purple",
    "player_bg",
)
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _sanitize_all_in_one_ui(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    preset = str(src.get("preset") or "oled_hc").strip().lower()
    if preset not in _AIO_PRESETS:
        preset = "oled_hc"
    try:
        font_scale = max(85, min(135, int(round(float(src.get("font_scale", 100))))))
    except (TypeError, ValueError):
        font_scale = 100
    density = str(src.get("density") or "normal").strip().lower()
    if density not in ("normal", "compact"):
        density = "normal"
    raw_colors = src.get("colors")
    colors: dict[str, str] = {}
    if isinstance(raw_colors, dict):
        for key in _AIO_COLOR_KEYS:
            val = raw_colors.get(key)
            if isinstance(val, str):
                clean = val.strip()
                if _HEX_COLOR_RE.match(clean):
                    colors[key] = clean.lower()
    return {
        "preset": preset,
        "font_scale": font_scale,
        "density": density,
        "colors": colors,
    }

_ALL_OVERLAY_IDS: tuple[str, ...] = (
    "standings",
    "relative",
    "spotter_rejoin",
    "inputs",
    "radar",
    "pit_lane",
    "delta_bar",
    "gap_rivals",
    "mini_fuel",
    "track_map",
    "apex_ai",
)


def _trim_process_working_set() -> None:
    """Forca coleta de lixo e pede ao Windows para devolver paginas ociosas de RAM."""
    gc.collect()
    if os.name == "nt":
        try:
            import ctypes
            import ctypes.wintypes as wt

            k32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            k32.GetCurrentProcess.restype = wt.HANDLE
            psapi.EmptyWorkingSet.argtypes = [wt.HANDLE]
            psapi.EmptyWorkingSet.restype = wt.BOOL
            psapi.EmptyWorkingSet(k32.GetCurrentProcess())
        except Exception:
            pass


def announce_settings_recovery(app: "RaceEngineerApp") -> bool:
    """Conta ao piloto, como aviso de sistema, que o settings.yaml ilegivel foi trocado pelos padroes."""
    notice = settings_loader.LAST_SETTINGS_RECOVERY
    if not notice:
        return False
    settings_loader.LAST_SETTINGS_RECOVERY = None
    print(f"[AVISO] {notice}", flush=True)
    app._add_feed("pit", "CONFIG", notice)
    return True


def migrate_settings_for_offline_voice(settings: dict[str, Any]) -> bool:
    """Migra configs antigas (v1.1.x) para voz 100% local quando os modelos estao presentes."""
    cur_ver = int(settings.get("settings_schema_version") or 1)
    if cur_ver >= SETTINGS_SCHEMA_VERSION:
        return False

    audio_cfg = settings.setdefault("audio", {})
    voice_cfg = settings.setdefault("voice", {})

    piper_voice = str(audio_cfg.get("piper_voice") or DEFAULT_PIPER_VOICE)
    audio_cfg.setdefault("piper_voice", piper_voice)
    audio_cfg.setdefault("piper_speed", 1.18)

    whisper_model = str(voice_cfg.get("whisper_model") or DEFAULT_WHISPER_MODEL)
    if is_whisper_model_available(whisper_model):
        if not str(voice_cfg.get("stt_provider") or "").strip():
            voice_cfg["stt_provider"] = "whisper"
        voice_cfg.setdefault("whisper_model", whisper_model)

    settings["settings_schema_version"] = SETTINGS_SCHEMA_VERSION
    return True


def open_settings_store(cfg_path: Path) -> tuple[SettingsStore, str]:
    """Le o arquivo e, se ele for do formato plano, o converte em grupos no disco (distribuicao/migracao-em-grupos).

    Devolve tambem o aviso para o piloto quando a conversao nao pode ser gravada: o app abre com ela em
    memoria e o arquivo fica como estava.
    """
    raw = read_settings_raw(cfg_path)
    if is_grouped(raw):
        return SettingsStore.from_raw(raw), ""
    migrate_settings_for_offline_voice(raw)
    store = SettingsStore.from_raw(raw)
    try:
        backup_flat_file(cfg_path)
        saved = RaceEngineerApp._write_config_atomic(cfg_path, store.to_yaml())
    except OSError as exc:
        print(f"[AVISO] Falha ao guardar a copia de {cfg_path}: {exc}")
        saved = False
    if saved:
        store.migrated = False
        return store, ""
    return store, (
        "Não foi possível gravar as configurações no formato novo. O arquivo antigo ficou como estava "
        "e o app abriu com as suas preferências."
    )


def _apply_key_patch(keys: list[str], patch: dict[str, Any]) -> list[str]:
    """Aplica o pedido da interface: api_key troca/remove a 1a chave; add_keys e remove_key_ids editam a lista."""
    result = list(keys)
    if "api_key" in patch:
        result[:1] = [normalize_api_key(str(patch.get("api_key") or ""))]
    remove_ids = patch.get("remove_key_ids")
    if isinstance(remove_ids, list):
        result = [k for k in result if api_key_id(k) not in remove_ids]
    add_keys = patch.get("add_keys")
    if isinstance(add_keys, list):
        result += [str(k or "") for k in add_keys]
    return normalize_api_keys(result)


_SETTINGS_SECTIONS = ("telemetry", "alerts", "audio", "voice", "overlays", "obs", "ui", "companion", "auto_fuel", "local_api", "performance", "ai")
# Campos numericos: os de cima precisam vir com numero; os de baixo aceitam None ("nao mexer")
_SETTINGS_NUMBERS: dict[str, tuple[str, ...]] = {
    "audio": ("volume", "piper_speed"),
    "ui": ("font_scale",),
    "companion": ("port",),
    "performance": ("auto_unload_standby_sec",),
}
_SETTINGS_OPTIONAL_NUMBERS: dict[str, tuple[str, ...]] = {
    "voice": ("energy_threshold", "silence_timeout_sec"),
    "auto_fuel": ("safety_margin_laps",),
}


def _finite_number(value: Any) -> float | None:
    """O valor como numero finito, ou None se nao for numero, for infinito ou NaN."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _check_ai_keys_patch(ai_patch: dict[str, Any]) -> None:
    """ia/chave-com-espaco-e-recusada: nenhuma chave do pedido pode ter espaco ou controle no meio."""
    candidates: list[tuple[str, Any]] = [("gemini", ai_patch["api_key"])] if "api_key" in ai_patch else []
    providers = ai_patch.get("providers", {})
    if not isinstance(providers, dict):
        raise ValueError("Configuração inválida: 'ai.providers' deve ser um objeto.")
    for pid, p_patch in providers.items():
        if not isinstance(p_patch, dict):
            continue
        add_keys = p_patch.get("add_keys")
        candidates += [(str(pid), k) for k in [p_patch.get("api_key"), *(add_keys if isinstance(add_keys, list) else [])]]
    for pid, key in candidates:
        if is_malformed_api_key(str(key or "")):
            raise ValueError(f"Chave de API de {pid} recusada: {MALFORMED_API_KEY_MESSAGE}")


def _check_settings_patch(patch: Any) -> None:
    """Confere o pedido inteiro antes de aplicar qualquer parte; recusa com ValueError em pt-BR."""

    def refuse(what: str) -> None:
        raise ValueError(f"Configuração inválida: {what}.")

    if not isinstance(patch, dict):
        refuse("o pedido deve ser um objeto")
    for section in _SETTINGS_SECTIONS:
        if section in patch and not isinstance(patch[section], dict):
            refuse(f"'{section}' deve ser um objeto")
    for required, table in ((True, _SETTINGS_NUMBERS), (False, _SETTINGS_OPTIONAL_NUMBERS)):
        for section, fields in table.items():
            sec = patch.get(section, {})
            for field in fields:
                if field not in sec or (sec[field] is None and not required):
                    continue
                if _finite_number(sec[field]) is None:
                    refuse(f"'{section}.{field}' deve ser um número finito")
    reset_done = patch.get("_overlays_reset_done")
    if reset_done is not None and _finite_number(reset_done) is None:
        refuse("'_overlays_reset_done' deve ser um número finito")
    style = patch.get("audio", {}).get("engineer_style")
    if "engineer_style" in patch.get("audio", {}) and (not isinstance(style, str) or style not in ENGINEER_STYLE_LABELS):
        refuse("'audio.engineer_style' deve ser " + ", ".join(f"'{s}'" for s in ENGINEER_STYLE_LABELS))
    if "engineer_slang" in patch.get("audio", {}):
        slang_refusal = slang_problem(patch["audio"]["engineer_slang"])
        if slang_refusal:
            refuse(slang_refusal)
    for section, field in (("voice", "mic_device"), ("audio", "output_device")):
        if field in patch.get(section, {}) and not check_device_value(patch[section][field]):
            refuse(f"'{section}.{field}' deve ser o nome do dispositivo (texto de até {MAX_DEVICE_NAME} caracteres) ou nulo")
    if patch.get("_game") is not None and (not isinstance(patch["_game"], str) or patch["_game"] not in GAMES):
        refuse("'_game' deve ser " + ", ".join(f"'{gid}'" for gid in GAMES))
    game_choices = (AUTO, *(g.id for g in available_games()))
    if "game" in patch.get("telemetry", {}) and patch["telemetry"]["game"] not in game_choices:
        refuse("'telemetry.game' deve ser " + ", ".join(f"'{c}'" for c in game_choices))
    alerts = patch.get("alerts", {})
    if "rules" in alerts and not isinstance(alerts["rules"], dict):
        refuse("'alerts.rules' deve ser um objeto")
    if "chatter" in alerts and (not isinstance(alerts["chatter"], str) or alerts["chatter"] not in CHATTER_LEVELS):
        refuse("'alerts.chatter' deve ser " + ", ".join(f"'{level}'" for level in CHATTER_LEVELS))
    obs = patch.get("obs", {})
    if "port" in obs:
        port = _finite_number(obs["port"])
        if isinstance(obs["port"], bool) or port is None or port != int(port) or not 1 <= port <= 65535:
            refuse("'obs.port' deve ser um inteiro de 1 a 65535")
    local_api = patch.get("local_api", {})
    if "enabled" in local_api and not isinstance(local_api["enabled"], bool):
        refuse("'local_api.enabled' deve ser verdadeiro ou falso")
    if "write" in local_api and not isinstance(local_api["write"], bool):
        refuse("'local_api.write' deve ser verdadeiro ou falso")
    if "port" in local_api and not (type(local_api["port"]) is int and 1 <= local_api["port"] <= 65535):
        refuse("'local_api.port' deve ser um inteiro de 1 a 65535")
    for oid in _ALL_OVERLAY_IDS:
        if oid in patch.get("overlays", {}) and not isinstance(patch["overlays"][oid], dict):
            refuse(f"'overlays.{oid}' deve ser um objeto")
    _check_ai_keys_patch(patch.get("ai", {}))


def _factory_slang() -> object:
    """ia/dicionario-de-fabrica: a lista de `settings.default.yaml`, para o `settings.yaml` sem a chave."""
    audio = load_settings(get_resource_path("config", "settings.default.yaml")).get("audio")
    return audio.get("engineer_slang") if isinstance(audio, dict) else None


def first_run_wizard_seen(ui_cfg: Any) -> bool:
    """interface/assistente-de-primeiro-uso: sem a flag no arquivo, quem ja viu o video ou o tour da v2 nao e novato."""
    ui = ui_cfg if isinstance(ui_cfg, dict) else {}
    if "first_run_wizard_seen" in ui:
        return bool(ui["first_run_wizard_seen"])
    return bool(ui.get("v2_video_watched", False) or ui.get("v2_tour_completed", False))


def migrate_device_settings(settings: dict[str, Any]) -> bool:
    """Troca o indice salvo de microfone e saida pelo nome do dispositivo; True se algo mudou."""
    changed = False
    for section, field, migrate in (
        ("voice", "mic_device", WakeWordVoiceListener.saved_mic_name),
        ("audio", "output_device", AudioPlayer.saved_output_name),
    ):
        cfg = settings.get(section)
        if not isinstance(cfg, dict) or cfg.get(field) is None:
            continue
        cfg[field], field_changed = migrate(cfg[field])
        changed = changed or field_changed
    return changed


def rules_config_of(settings: dict[str, Any]) -> RulesConfig:
    """Limiares e liga/desliga dos alertas; regra ausente do arquivo segue DEFAULT_ENABLED_RULES."""
    alerts = settings.get("alerts") if isinstance(settings.get("alerts"), dict) else {}
    rules = alerts.get("rules") if isinstance(alerts.get("rules"), dict) else {}
    return RulesConfig(
        low_fuel_laps_warning=float(alerts.get("low_fuel_laps_warning", 3.0)),
        low_fuel_laps_critical=float(alerts.get("low_fuel_laps_critical", 1.5)),
        low_energy_laps_warning=float(alerts.get("low_energy_laps_warning", 3.0)),
        low_energy_laps_critical=float(alerts.get("low_energy_laps_critical", 1.5)),
        incident_warning_delta=int(alerts.get("incident_warning_delta", 1)),
        enabled_rules={**DEFAULT_ENABLED_RULES, **{k: bool(v) for k, v in rules.items()}},
    )


def auto_fuel_config_of(settings: dict[str, Any]) -> AutoFuelConfig:
    af_cfg = settings.get("auto_fuel") if isinstance(settings.get("auto_fuel"), dict) else {}
    return AutoFuelConfig(
        enabled=bool(af_cfg.get("enabled", False)),
        safety_margin_laps=float(af_cfg.get("safety_margin_laps", 0.7)),
        trigger_mode="continuous" if af_cfg.get("trigger_mode", "on_pit_entry") == "continuous" else "on_pit_entry",
    )


class RaceEngineerApp:
    """Orquestrador principal: Telemetria + Regras + Pit + Voz Wake-Word + Estrategista IA + App Desktop."""

    def __init__(
        self,
        settings: dict[str, Any],
        config_path: Path = Path("config/settings.yaml"),
        mode: str | None = None,
        dry_run_audio: bool = False,
        enable_voice: bool | None = None,
        env_path: Path | None = None,
        game: str | None = None,
        store: SettingsStore | None = None,
    ) -> None:
        """`store` traz os grupos do arquivo; sem ele, `settings` e a visao plana do jogo ativo."""
        tel_cfg = settings.get("telemetry", {})
        self._game_selector = GameSelector(game or tel_cfg.get("game", AUTO), tel_cfg.get("last_game"))
        self._both_games_warned = False
        first_game = self._game_selector.decide()
        self._game = first_game.game
        if store is not None:
            settings = store.view(self._game)
        self._store = store if store is not None else SettingsStore.from_raw(settings)
        self.settings = settings
        self.config_path = config_path
        if env_path is not None:
            self.env_path = env_path
        elif is_frozen():
            self.env_path = get_user_data_dir() / ".env"
        elif config_path == Path("config/settings.yaml"):
            self.env_path = Path(".env")
        else:
            self.env_path = config_path.parent / ".env"

        data_root = get_user_data_dir()
        tel_cfg = settings.get("telemetry", {})
        alert_cfg = settings.get("alerts", {})
        audio_cfg = settings.get("audio", {})
        ai_cfg = settings.get("ai", {})
        voice_cfg = settings.get("voice", {})
        devices_migrated = migrate_device_settings(settings)

        # Estilo do engenheiro: frases fixas, prompt da IA e voz Gemini leem de PHRASE_BOOK.
        PHRASE_BOOK.style = normalize_style(audio_cfg.get("engineer_style"))
        PHRASE_BOOK.driver_name = ""  # sem nome ate a telemetria trazer o do piloto: vale "piloto"
        # Dicionario de girias: o prompt da IA le de SLANG_BOOK a cada pedido.
        SLANG_BOOK.entries = normalize_slang(
            audio_cfg["engineer_slang"] if "engineer_slang" in audio_cfg else _factory_slang()
        )

        self.capture_hz = float(tel_cfg.get("capture_hz", 60))
        self.rules_hz = float(tel_cfg.get("rules_hz", 2))

        self._feed_lock = threading.Lock()
        self._radio_file_lock = threading.Lock()
        self._feed: deque[dict[str, Any]] = deque(maxlen=60)  # a conversa: Piloto, Engenheiro e Alerta
        self._system_feed: deque[dict[str, Any]] = deque(maxlen=30)  # avisos de sistema, em fila propria
        self._last_feed_ts: float = 0.0
        self._feed_seq = 0
        self._feed_turn = 0
        self._caption = CaptionTracker()  # legenda do radio do OBS e da interface antiga
        self._turn_by_reply_key: dict[str, int] = {}  # chave `ai_reply_N` -> turno do pedido que a gerou
        self._rc_log: deque[dict[str, str]] = deque(maxlen=30)
        self.session_store = SessionStore(
            base_dir=data_root / "data" / "sessions",
            mock_dir=data_root / "cache" / "mock_sessions",
            game=self._game,
        )
        self._fallback_radio_log = (
            data_root / "cache" / "mock_sessions" / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_radio.jsonl"
        )

        chosen_mode = mode or tel_cfg.get("mode", "auto")
        self.telemetry: TelemetryClient = create_client(chosen_mode, settings, self._game)
        self.telemetry.fuel_history_lookup = self.session_store.get_recent_avg_fuel
        self.tts = create_tts_client(settings)

        raw_cache_dir = Path(audio_cfg.get("cache_dir", "cache/audio"))
        eff_cache_dir = raw_cache_dir if raw_cache_dir.is_absolute() or not is_frozen() else (data_root / raw_cache_dir)
        self.audio = AudioPlayer(
            output_device=audio_cfg.get("output_device"),
            sample_rate=int(audio_cfg.get("sample_rate", 24000)),
            global_cooldown_sec=float(alert_cfg.get("global_cooldown_sec", 4.0)),
            cache_dir=eff_cache_dir,
            tts_client=self.tts,
            radio_filter=bool(audio_cfg.get("radio_filter", False)),
            dry_run=dry_run_audio,
            on_play_callback=self._on_radio_play,
            volume=float(audio_cfg.get("volume", 100)) / 100.0,
            backup_tts_factory=lambda: create_offline_backup_tts(self.settings),
        )

        self.rules = RulesEngine(config=rules_config_of(settings), audio_player=self.audio)

        self.pit = PitController(
            telemetry_client=self.telemetry,
            audio_player=self.audio,
        )

        self.auto_fuel = AutoFuelController(pit_controller=self.pit, config=auto_fuel_config_of(settings))

        coach_cfg = settings.get("coaching", {})
        self.lap_analyzer = LapCornerAnalyzer(
            output_dir=data_root / "data" / "sessions",
            session_store=self.session_store,
            enabled=self.rules.is_rule_enabled("corner_coaching"),
            min_callout_interval_sec=float(coach_cfg.get("min_callout_interval_sec", 50.0)),
            gain_threshold_sec=float(coach_cfg.get("gain_threshold_sec", -0.30)),
            loss_threshold_sec=float(coach_cfg.get("loss_threshold_sec", 0.48)),
            min_baseline_laps=int(coach_cfg.get("min_baseline_laps", 2)),
        )
        # alertas/nivel-de-falacao: os intervalos do arquivo sao a base; o nivel so os multiplica
        self._base_global_cooldown_sec = self.audio.global_cooldown_sec
        self._base_coach_interval_sec = self.lap_analyzer.min_callout_interval_sec
        self._settings_defaults: dict[str, Any] | None = None
        self._apply_chatter(alert_cfg.get("chatter"))
        self.track_map = TrackMapBuilder(cache_dir=data_root / "cache" / "track_maps", game=self._game)

        self._settings_lock = threading.RLock()
        # Fila das aplicacoes de configuracao; sempre pego ANTES do _settings_lock, nunca o contrario
        self._settings_apply_lock = threading.RLock()
        self._voice_download_lock = threading.Lock()
        self._voice_download_id: str | None = None
        self._ui_nav_lock = threading.Lock()
        self._ui_nav_seq: int = 0
        self._ui_nav_tab: str = "pitwall"
        self._ui_nav_sub_view: str | None = None
        self._undo_lock = threading.Lock()
        self._undo_stack: deque[dict[str, Any]] = deque(maxlen=10)
        self._undo_epoch = 0  # sobe a cada limpeza da pilha (troca de sessao); protegido por _undo_lock
        self._turn_local = threading.local()  # epoca do desfazer no inicio da pergunta em andamento
        self._thinking_lock = threading.Lock()
        self._thinking_count = 0  # perguntas livres com a resposta ainda sendo montada (fase `thinking`)
        self.strategist = RaceStrategist(
            model=str(ai_cfg.get("text_model", "gemini-3.5-flash-lite")),
            audio_player=self.audio,
            pit_controller=self.pit,
            lap_analyzer=self.lap_analyzer,
            session_store=self.session_store,
            overlay_handler=self._apply_overlay_action,
            overlay_state_getter=self._get_overlays_snapshot,
            ui_nav_handler=self.request_ui_navigation,
            volume_handler=self._apply_volume_action,
            speech_speed_handler=self._apply_speech_speed_action,
            voice_switch_handler=self._apply_voice_switch_action,
            revert_handler=self._apply_revert_last_action,
            ai_revert_handler=lambda: self._apply_revert_last_action(by_pilot=False),
            action_batch_recorder=self._begin_reversible_action_batch,
            max_history_turns=int(ai_cfg.get("history_turns", 6)),
            provider_priority=ai_cfg.get("provider_priority"),
            providers_config=ai_cfg.get("providers"),
            env_path=self.env_path,
        )
        self.strategist.on_reply_key = self._bind_reply_turn

        self._state_lock = threading.Lock()
        self._config_file_lock = threading.Lock()
        self.last_settings_warning: str | None = None  # o que o ultimo salvamento nao conseguiu gravar
        self._settings_save_seq = 0  # numerado sob _settings_lock, na ordem em que as mudancas foram aplicadas
        self._settings_written_seq = 0  # ultimo numero gravado; protegido por _config_file_lock
        if devices_migrated:
            self._save_migrated_devices()
        self._latest_state: RaceState = RaceState(game=self._game)
        self._stop_event = threading.Event()
        self._loop_thread: threading.Thread | None = None
        self._overlay_callbacks: list[Any] = []

        self.hotkeys: HotkeyManager | None = self._make_hotkeys()
        self._hotkeys_wanted = False  # o app foi aberto com atalhos globais (start)

        voice_enabled = voice_cfg.get("enabled", True) if enable_voice is None else enable_voice
        voice_mode = str(voice_cfg.get("mode") or "wake_word")
        stt_provider = str(voice_cfg.get("stt_provider") or "whisper")
        whisper_model = str(voice_cfg.get("whisper_model") or DEFAULT_WHISPER_MODEL)
        ptt_binding = voice_cfg.get("ptt_binding")
        self.voice: WakeWordVoiceListener | None = WakeWordVoiceListener(
            wake_words=list(voice_cfg.get("wake_words") or ["apex", "engenheiro"]),
            on_command=self._on_voice_command,
            mic_device=voice_cfg.get("mic_device"),
            energy_threshold=float(voice_cfg.get("energy_threshold", 0.015)),
            language=str(voice_cfg.get("language", "pt-BR")),
            mode=voice_mode,
            stt_provider=stt_provider,
            whisper_model=whisper_model,
            silence_timeout_sec=float(voice_cfg.get("silence_timeout_sec", 0.90)),
            groq_whisper_auto=bool(voice_cfg.get("groq_whisper_auto", True)),
            get_groq_api_key=lambda: self.strategist.get_provider_key("groq"),
            should_listen=lambda: self.latest_state.connected,
            should_pause_wake=lambda: self.audio.is_speaking,
            on_barge_in=self._on_voice_barge_in,
            on_feedback=self._on_voice_feedback,
            get_spoken_text=lambda: self.audio.current_text,
        )
        self.ptt = PushToTalkMonitor(
            binding=str(ptt_binding) if ptt_binding else None,
            on_press=self._on_ptt_press,
            on_release=self._on_ptt_release,
        )
        self.voice.set_game(self._game)
        self._voice_autostart = bool(voice_enabled)
        # voz/teste-de-microfone: a janela de teste que a escuta consulta no laco de captura
        self.mic_test = MicTest(lambda: self.voice, get_sd=lambda: voice_listener_mod.sd)
        self._voice_test_used = False  # um teste pode ter recarregado modelos ja descarregados na espera
        self.voice.mic_test = self.mic_test

        obs_cfg = settings.get("obs") if isinstance(settings.get("obs"), dict) else {}
        self._obs_enabled = bool(obs_cfg.get("enabled", False))
        self.obs_server = OBSOverlayServer(
            get_state=lambda: self.latest_state,
            port=int(obs_cfg.get("port", 4747)),
            get_track_points=self.get_track_map_points,
            get_apex_live=self.get_apex_live_snapshot,
            get_wheel_model=self.get_active_wheel_model,
        )
        perf_cfg = settings.get("performance") if isinstance(settings.get("performance"), dict) else {}
        self._economy_mode = bool(perf_cfg.get("economy_mode", False))
        try:
            self._standby_unload_sec = max(5.0, float(perf_cfg.get("auto_unload_standby_sec", 45.0)))
        except (TypeError, ValueError):
            self._standby_unload_sec = 45.0
        self._cache_trim_callbacks: list[Any] = []
        self._companion_callback: Any = None
        self.on_background_error: Callable[[Exception, str], None] | None = None
        self._background_errors: dict[tuple[str, str, str], float] = {}
        self._overlays_reset_seq: int = 0
        self._overlays_reset_done: int = 0
        comp_cfg = settings.setdefault("companion", {})
        if isinstance(comp_cfg, dict):
            comp_cfg.setdefault("enabled", False)
            comp_cfg.setdefault("port", 4780)
            comp_cfg.setdefault("allow_controls", False)
            comp_cfg.setdefault("pin", "")
        self._warn_both_games_open(first_game)

    @property
    def active_game(self) -> str:
        """O jogo ativo, para quem consulta sem um RaceState na mao."""
        return self._game

    def _warn_both_games_open(self, decision: GameDecision) -> None:
        if decision.both_open and not self._both_games_warned:
            self.add_system_notice(
                "JOGO",
                f"Os dois jogos estão abertos: o Apex está no {game_name(decision.game)}, o último usado. "
                "Para usar o outro, escolha o jogo nas Configurações.",
                audit=False,
            )
        self._both_games_warned = decision.both_open

    def _game_stage(self) -> None:
        """telemetria/troca-de-jogo-so-desconectado: so roda no ramo desconectado do ciclo."""
        decision = self._game_selector.decide()
        self._warn_both_games_open(decision)
        if decision.game != self._game:
            self._switch_game(decision.game)

    def _make_hotkeys(self) -> HotkeyManager | None:
        cfg = self.settings.get("hotkeys", {})
        if not (cfg.get("enabled", False) and cfg.get("bindings")):
            return None
        return HotkeyManager(bindings=cfg["bindings"], on_trigger=self.handle_command)

    def _apply_game_settings(self) -> None:
        """Reaplica, da visao do jogo novo, tudo o que e por jogo e foi copiado para um componente."""
        self.rules.config = rules_config_of(self.settings)
        coach = self.settings.get("coaching", {})
        self.lap_analyzer.enabled = self.rules.is_rule_enabled("corner_coaching")
        self.lap_analyzer.gain_threshold_sec = float(coach.get("gain_threshold_sec", -0.30))
        self.lap_analyzer.loss_threshold_sec = float(coach.get("loss_threshold_sec", 0.48))
        self.lap_analyzer.min_baseline_laps = max(1, int(coach.get("min_baseline_laps", 2)))
        self._base_coach_interval_sec = max(10.0, float(coach.get("min_callout_interval_sec", 50.0)))
        self._apply_chatter(self.settings.get("alerts", {}).get("chatter"))
        fuel = auto_fuel_config_of(self.settings)
        self.auto_fuel.update_config(
            enabled=fuel.enabled, safety_margin_laps=fuel.safety_margin_laps, trigger_mode=fuel.trigger_mode
        )
        if self.hotkeys is not None:
            self.hotkeys.stop()
        self.hotkeys = self._make_hotkeys()
        if self.hotkeys is not None and self._hotkeys_wanted:
            self.hotkeys.start()

    def _settings_yaml(self) -> str:
        """O arquivo inteiro, em grupos, com a visao do jogo ativo absorvida. Chame com o _settings_lock."""
        self._store.absorb(self.settings, self._game)
        return self._store.to_yaml()

    def _switch_game(self, game: str) -> None:
        source = "mock" if isinstance(self.telemetry, MockTelemetryClient) else "real"
        # A fila das aplicacoes vem antes: nenhum salvamento pode estar no meio, com a visao do jogo antigo na mao
        with self._settings_apply_lock, self._settings_lock:
            self._store.absorb(self.settings, self._game)
            before = (self._game, self.settings)
            client = create_client(source, self._store.view(game), game)
            try:
                self._game, self.settings = game, self._store.view(game)
                self._apply_game_settings()
            except (TypeError, ValueError):
                # Valor invalido no grupo do jogo novo: fica tudo no de antes, e a falha aparece no aviso do laco
                self._game, self.settings = before
                self._apply_game_settings()
                raise
            overlays = self._get_overlays_snapshot()
        self._clear_undo_stack()  # "desfaz" nao pode levar os overlays de um jogo para o outro
        self._notify_overlays(overlays)
        client.fuel_history_lookup = self.session_store.get_recent_avg_fuel
        self.telemetry.disconnect()
        self.telemetry = client
        self.pit.set_client(client)
        self.lap_analyzer.reset()  # fecha o relatorio do jogo antigo antes de as pastas mudarem
        self.session_store.game = game
        self.track_map.set_game(game)
        if self.voice is not None:
            self.voice.set_game(game)
        with self._state_lock:
            self._latest_state = RaceState(game=game)
        self.add_system_notice("JOGO", f"Jogo ativo: {game_name(game)}", audit=False)

    def _remember_last_game(self, state: RaceState) -> None:
        """Guarda o jogo que conectou de verdade; o simulado nao conta como uso."""
        if state.simulated or state.game == self._game_selector.last_used:
            return
        self._game_selector.last_used = state.game
        with self._settings_lock:
            self.settings.setdefault("telemetry", {})["last_game"] = state.game
            yaml_text = self._settings_yaml()
            self._settings_save_seq += 1
            save_seq = self._settings_save_seq
        self._write_settings_in_order(save_seq, yaml_text)

    def get_track_map_points(self, track_name: str) -> list[tuple[float, float]] | None:
        m = self.track_map.get_map(track_name)
        return list(m.points) if m is not None else None

    def get_active_wheel_model(self) -> str:
        from src.input.wheel_catalog import resolve_wheel_model

        with self._settings_lock:
            ov_inp = (self.settings.get("overlays") or {}).get("inputs") or {}
            override = ov_inp.get("wheel_model") if isinstance(ov_inp, dict) else None
        return resolve_wheel_model(override)

    def _current_radio_log_path(self) -> Path:
        state = self.latest_state
        if state.connected and state.car_name != "Unknown" and state.track_name != "Unknown":
            _, radio_path = self.lap_analyzer.ensure_session_files(state)
            return radio_path
        return self._fallback_radio_log

    def _get_overlays_snapshot(self) -> dict[str, Any]:
        with self._settings_lock:
            raw = self.settings.get("overlays")
            if not isinstance(raw, dict):
                return {}
            return {k: (dict(v) if isinstance(v, dict) else v) for k, v in raw.items()}

    def _apply_overlay_action(self, ov_patch: dict[str, Any]) -> None:
        self.apply_settings_update({"overlays": ov_patch, "_silent": True})

    @property
    def overlays_reset_seq(self) -> int:
        """Numero do reset pedido e ainda nao cumprido pelos overlays; 0 quando nao ha nenhum."""
        with self._settings_lock:
            return self._overlays_reset_seq if self._overlays_reset_seq > self._overlays_reset_done else 0

    def reset_overlay_positions(self) -> dict[str, Any]:
        """Limpa as coordenadas salvas de todos os overlays e incrementa o sinal de reset."""
        ov_patch: dict[str, Any] = {"scale": 1.0, "opacity": 0.95}
        for oid in _ALL_OVERLAY_IDS:
            ov_patch[oid] = {"x": None, "y": None}
        with self._settings_lock:
            self._overlays_reset_seq += 1
        self.apply_settings_update({"overlays": ov_patch, "_silent": True})
        return self._get_overlays_snapshot()

    @property
    def downloading_voice_id(self) -> str | None:
        with self._voice_download_lock:
            return self._voice_download_id

    def request_ui_navigation(self, tab: str, sub_view: str | None = None) -> None:
        valid_tabs = ("pitwall", "grid", "telemetry", "overlays", "discord", "help", "settings", "credits", "allinone")
        clean_tab = str(tab or "").strip().lower()
        if clean_tab not in valid_tabs:
            return
        clean_sub = str(sub_view).strip().lower() if sub_view else None
        if clean_sub not in ("standings", "relative", "map"):
            clean_sub = None
        with self._ui_nav_lock:
            self._ui_nav_seq += 1
            self._ui_nav_tab = clean_tab
            self._ui_nav_sub_view = clean_sub

    def get_ui_navigation_state(self) -> dict[str, Any]:
        with self._ui_nav_lock:
            return {
                "seq": self._ui_nav_seq,
                "tab": self._ui_nav_tab,
                "sub_view": self._ui_nav_sub_view,
            }

    def _apply_volume_action(self, mode: str, value: int) -> int:
        before_pct = self.audio.volume_pct
        new_pct = self._change_volume(mode, value)
        if new_pct == 0 and before_pct > 0:
            # voz/volume-e-mudo: a confirmacao do pedido ainda toca, no volume de antes
            self.audio.allow_farewell(before_pct / 100.0)
        return new_pct

    def _change_volume(self, mode: str, value: int) -> int:
        if mode == "set":
            if value < 0:
                if self.audio.volume_pct == 0:
                    new_pct = self.audio.toggle_mute()
                else:
                    new_pct = self.audio.volume_pct
            else:
                new_pct = self.audio.set_volume_pct(value)
        elif mode == "adjust":
            new_pct = self.audio.set_volume_pct(self.audio.volume_pct + value)
        else:
            new_pct = self.audio.volume_pct
        self.apply_settings_update({"audio": {"volume": new_pct}, "_silent": True})
        return new_pct

    def _apply_speech_speed_action(self, mode: str, value: float) -> str:
        # "normal" e a velocidade de fabrica de cada voz (Piper 1.18, Edge +40%), nao 1.00
        _NORMAL_PIPER_SPEED, _NORMAL_EDGE_SPEED = 1.18, 1.40
        if isinstance(self.tts, PiperTTSClient):
            base_spd = float(self.tts.speed)
            raw_new = value if mode == "set" else (base_spd + value)
            new_spd = round(max(0.75, min(1.65, raw_new)), 2)
            self.apply_settings_update({"audio": {"piper_speed": new_spd}, "_silent": True})
            return spoken.speech_rate_vs_normal(new_spd, _NORMAL_PIPER_SPEED)
        if isinstance(self.tts, EdgeTTSClient):
            cur_raw = str(self.tts.rate or "+40%").strip().replace("%", "")
            try:
                cur_pct = int(cur_raw)
            except ValueError:
                cur_pct = 40
            if mode == "set":
                new_pct = int(round((value - 1.0) * 100))
            else:
                new_pct = cur_pct + int(round(value * 100))
            new_pct = max(-25, min(65, new_pct))
            rate_str = f"{new_pct:+d}%"
            self.apply_settings_update({"audio": {"edge_rate": rate_str}, "_silent": True})
            return spoken.speech_rate_vs_normal(1.0 + new_pct / 100.0, _NORMAL_EDGE_SPEED)
        raw_cur = float((self.settings.get("audio") or {}).get("piper_speed", 1.18))
        new_spd = round(max(0.75, min(1.65, value if mode == "set" else (raw_cur + value))), 2)
        self.apply_settings_update({"audio": {"piper_speed": new_spd}, "_silent": True})
        return spoken.speech_rate_vs_normal(new_spd, _NORMAL_PIPER_SPEED)

    def _apply_voice_switch_action(self, requested: str) -> tuple[bool, str]:
        import unicodedata

        def _norm(txt: str) -> str:
            nfkd = unicodedata.normalize("NFKD", (txt or "").lower())
            return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).strip()

        def _short(entry: dict[str, Any]) -> str:
            return str(entry.get("label") or entry.get("voice") or "").split("(")[0].strip()

        req = _norm(requested)
        catalog = list_voice_catalog()
        available = [e for e in catalog if e.get("installed")]
        # Erro diz o que fazer, com exemplo, em vez de ler a lista inteira de vozes
        hint = (
            f"peça outra, como 'troca a voz para {_short(available[0])}'"
            if available
            else "escolha uma em Configurações"
        )

        target: dict[str, Any] | None = None
        if req in ("feminina", "mulher", "voz feminina", "voz de mulher"):
            fem_avail = [e for e in available if e.get("gender") == "F"]
            if fem_avail:
                # voz/voz-feminina-prefere-local: a que funciona sem internet primeiro, depois a Francisca
                local = next((e for e in fem_avail if e.get("mode") == "offline"), None)
                target = local or next((e for e in fem_avail if "francisca" in _norm(_short(e))), fem_avail[0])
            else:
                target = next((e for e in catalog if e.get("gender") == "F"), None)
        elif req in ("masculina", "homem", "voz masculina", "voz de homem"):
            masc_avail = [e for e in available if e.get("gender") == "M"]
            if masc_avail:
                target = next((e for e in masc_avail if "faber" in _norm(_short(e))), masc_avail[0])
            else:
                target = next((e for e in catalog if e.get("gender") == "M"), None)
        else:
            for e in catalog:
                short_n = _norm(_short(e))
                if req and (
                    req == _norm(str(e.get("id") or ""))
                    or req == _norm(str(e.get("voice") or ""))
                    or req == short_n
                    or req in short_n
                    or short_n in req
                ):
                    target = e
                    break

        if target is None:
            return False, f"Não achei essa voz: {hint}."

        short_target = _short(target)
        if not target.get("installed"):
            if target.get("provider") == "piper":
                return (
                    False,
                    f"A voz {short_target} ainda não foi baixada, e na pista eu não baixo: "
                    f"baixe em Configurações ou {hint}.",
                )
            return False, f"A voz {short_target} não está disponível agora: {hint}."

        self.select_voice(str(target["id"]), download_if_missing=False, speak_sample=False)
        return True, f"voz alterada para {short_target}"

    def select_voice(
        self,
        voice_id: str,
        download_if_missing: bool = True,
        speak_sample: bool = False,
    ) -> dict[str, Any]:
        """Seleciona voz do catalogo (Piper offline ou Edge online) baixando modelo se preciso."""
        entry = next((v for v in VOICE_CATALOG if v["id"] == voice_id), None)
        if entry is None:
            raise ValueError(f"Voz desconhecida: {voice_id}")
        prov = str(entry["provider"])
        v_name = str(entry["voice"])

        if prov == "piper" and not is_piper_model_available(v_name):
            if not download_if_missing:
                raise RuntimeError(f"Modelo Piper '{v_name}' não instalado.")
            with self._voice_download_lock:
                if self._voice_download_id is not None:
                    raise RuntimeError("Já existe um download de voz em andamento.")
                self._voice_download_id = voice_id
            try:
                download_piper_voice(v_name)
            finally:
                with self._voice_download_lock:
                    self._voice_download_id = None

        audio_patch: dict[str, Any] = {"tts_provider": prov}
        if prov == "piper":
            audio_patch["piper_voice"] = v_name
        elif prov == "edge":
            audio_patch["edge_voice"] = v_name

        updated = self.apply_settings_update({"audio": audio_patch, "_silent": True})
        if speak_sample and self.audio._worker is not None and self.audio._worker.is_alive():
            self.audio.enqueue_tts(
                f"Voz alterada para {str(entry['label']).split('(')[0].strip()}.",
                key=f"voice_sample_{v_name}",
                priority=AlertPriority.HIGH,
                cooldown_sec=0.0,
                category="ai",
            )
        return {
            "ok": True,
            "voice_id": voice_id,
            "settings": updated,
            "voices": list_voice_catalog(),
        }

    def _append_radio_audit(self, record: dict[str, Any]) -> None:
        try:
            with self._radio_file_lock:
                path = self._current_radio_log_path()
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as fh:
                    # alertas/nome-fora-do-disco: no arquivo, o primeiro nome do piloto vira "piloto"
                    safe = {k: scrub_driver_name(v) if isinstance(v, str) else v for k, v in record.items()}
                    fh.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), **safe}, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _bind_reply_turn(self, key: str) -> None:
        """A resposta `key` nasceu do pedido em andamento nesta thread: guarda o turno dele."""
        turn = getattr(self._turn_local, "feed_turn", None)
        if turn is None:
            return
        with self._feed_lock:
            self._turn_by_reply_key[key] = turn
            while len(self._turn_by_reply_key) > 16:  # resposta que nunca tocou nao fica para sempre
                del self._turn_by_reply_key[next(iter(self._turn_by_reply_key))]

    def _add_feed(
        self, kind: str, tag: str, text: str, *, key: str | None = None, audit: bool = True
    ) -> int | None:
        """Poe uma mensagem no feed com tipo, etiqueta, `id` e `turn` (interface/feed-etiqueta-por-tipo).

        `key` e a chave da fila do player, so para decidir o tipo: ela nao vai para a tela.
        Devolve o `turn` da mensagem; o do piloto segue para `handle_command(feed_turn=...)`.
        """
        ftype = radio_feed.feed_type(kind, key)
        entry: dict[str, Any] = {
            "kind": kind,
            "type": ftype,
            "label": radio_feed.FEED_LABELS[ftype],
            "tag": tag,
            "text": text,
            "time": datetime.now().strftime("%H:%M:%S"),
            "ts": time.time(),  # overlays/legenda-some-depois-da-fala: a legenda conta o tempo daqui
            "turn": None,
        }
        with self._feed_lock:
            self._feed_seq += 1
            entry["id"] = self._feed_seq
            if ftype == radio_feed.FEED_TYPE_PILOT:
                self._feed_turn += 1
                entry["turn"] = self._feed_turn
            elif key is not None:
                # so a resposta ligada ao pedido leva o turno dele; alerta e retorno ficam sem turno
                entry["turn"] = self._turn_by_reply_key.pop(key, None)
            if key == radio_feed.REPLAY_KEY:
                entry["replay"] = True
            if ftype == radio_feed.FEED_TYPE_SYSTEM:
                self._system_feed.append(entry)
            else:
                self._feed.append(entry)
            if kind != radio_feed.QUIET_SYSTEM_KIND:
                self._last_feed_ts = time.time()
        if audit:
            record = {"kind": kind, "type": ftype, "tag": tag, "text": text}
            if key:
                record["key"] = key  # so no arquivo, para diagnostico; a tela mostra a etiqueta
            self._append_radio_audit(record)
        return entry["turn"]

    def add_system_notice(self, tag: str, text: str, *, audit: bool = True) -> None:
        """Aviso de sistema que nao e acao do piloto nem do box: nao vira "ultima acao" dos overlays.

        Fica fora da conversa e da Direcao de Prova (interface/aviso-de-sistema-fora-da-conversa).
        """
        self._add_feed(radio_feed.QUIET_SYSTEM_KIND, tag, text, audit=audit)

    def replay_last_engineer(self) -> str:
        """Poe de novo na fila a ultima fala do engenheiro (interface/ouvir-de-novo).

        Devolve "ok", "empty" (nenhuma fala do engenheiro no feed) ou "busy" (a fila recusou:
        a repeticao ja esta na fila ou tocando, voz/chave-sem-repeticao).
        """
        last = radio_feed.last_engineer(self.get_recent_feed())
        if last is None:
            return "empty"
        accepted = self.audio.enqueue_tts(
            text=str(last["text"]),
            key=radio_feed.REPLAY_KEY,
            priority=AlertPriority.NORMAL,
            cooldown_sec=0.0,
            category="ai",  # pedido do piloto: nao espera o cooldown global
        )
        return "ok" if accepted else "busy"

    def get_voice_view(self, state: RaceState | None = None) -> dict[str, Any]:
        """Fase da voz e problema do microfone (voz/fases-da-voz); so memoria, serve ao laco da interface.

        Quem ja guardou o estado no comeco da operacao passa `state` (projeto/estado-lido-por-copia-unica).
        """
        return voice_view(
            self.voice,
            sim_connected=bool((state or self.latest_state).connected),
            speaking=bool(self.audio.is_speaking),
            thinking=self._thinking_count > 0,
            volume_pct=int(self.audio.volume_pct),
        )

    def get_apex_live_snapshot(self) -> dict[str, Any]:
        """Retorna snapshot ao vivo da voz, transcricao e ultima acao para o overlay OBS do Apex AI."""
        items = self.get_recent_feed()
        with self._feed_lock:
            last_ts = self._last_feed_ts

        def _pick(kind: str) -> dict[str, str] | None:
            for item in reversed(items):
                if item.get("kind") == kind:
                    return {
                        "tag": str(item.get("tag") or ""),
                        "text": str(item.get("text") or ""),
                        "time": str(item.get("time") or ""),
                        # interface/feed-etiqueta-por-tipo: o overlay distingue pergunta, resposta e alerta
                        "type": item.get("type"),
                        "id": item.get("id"),
                        "turn": item.get("turn"),
                    }
            return None

        voice = self.voice
        apex_ov = self._get_overlays_snapshot().get("apex_ai")
        show_cards = bool(apex_ov.get("show_context_cards", False)) if isinstance(apex_ov, dict) else False
        view = self.get_voice_view()
        return {
            "voice_enabled": bool(voice and voice.is_running),
            "voice_status": str(voice.status if voice is not None else "disabled"),
            "voice_phase": view["phase"],
            "voice_problem": view["problem"],
            "voice_rms": round(float(voice.last_rms), 4) if voice is not None else 0.0,
            "output_rms": round(float(self.audio.output_rms), 4),
            "is_speaking": bool(self.audio.is_speaking),
            "last_pilot": _pick("pilot"),
            "last_reply": _pick("radio"),
            "last_action": _pick("pit"),
            # overlays/legenda-por-turno: o que o overlay desenha ja vem decidido
            "caption": self._caption.update(
                items, speaking=bool(self.audio.is_speaking), thinking=view["phase"] == "thinking"
            ),
            "last_activity_ts": last_ts,
            "feed_count": len(items),
            "show_context_cards": show_cards,
        }

    def add_race_control_event(self, text: str) -> None:
        entry = {
            "text": text.upper(),
            "time": datetime.now().strftime("%H:%M:%S"),
        }
        with self._feed_lock:
            self._rc_log.append(entry)

    def get_recent_feed(self) -> list[dict[str, Any]]:
        """Conversa e avisos de sistema juntos, na ordem em que entraram."""
        with self._feed_lock:
            items = [*self._feed, *self._system_feed]
        return sorted(items, key=lambda it: it["id"])

    def get_race_control_log(self) -> list[dict[str, str]]:
        with self._feed_lock:
            return list(self._rc_log)

    def _on_radio_play(self, key: str, text: str) -> None:
        # alertas/nome-fora-do-disco: no app instalado a saida padrao e um arquivo de log
        print(f"\n[RADIO] ({key}) {scrub_driver_name(text)}", flush=True)
        if key and key.startswith(VOICE_TEST_KEY_PREFIX):
            return  # voz/teste-de-microfone: fala de teste nao e conversa, nem a "ultima fala" do ouvir de novo
        self._add_feed("radio", radio_feed.radio_tag(key), text, key=key)
        if key and not key.startswith(("ai_reply_", "voice_sample_", FEEDBACK_KEY_PREFIX, radio_feed.REPLAY_KEY)):
            self.strategist.record_radio_callout(self.latest_state, key, text)

    def _on_voice_barge_in(self) -> None:
        interrupted = self.audio.interrupt_speech(clear_pending=True)
        if interrupted:
            print("\n[RADIO] Fala interrompida pelo piloto (barge-in).", flush=True)

    def _clear_undo_stack(self) -> None:
        with self._undo_lock:
            self._undo_epoch += 1
            self._undo_stack.clear()

    def refuse_box_command(self, *, chat: bool = False) -> str | None:
        """box/lmu-recusa-com-fala: se o jogo ativo nao aceita, fala e registra a recusa, e a devolve."""
        refusal = self.pit.refusal(chat=chat)
        if refusal is not None:
            self.audio.enqueue_tts(text=refusal, key="box_refused", category="ai", cooldown_sec=3.0)
            self._add_feed("pit", "CHAT" if chat else "PIT", refusal)
        return refusal

    def run_direct_pit_change(self, change: Callable[[], _T]) -> _T:
        """Executa um ajuste de box feito por botao ou /pit; desfazer a ultima fala nao o apaga."""
        start = len(self.pit.history)
        try:
            return change()
        finally:
            self._keep_on_undo(self.pit.history[start:])

    def _keep_on_undo(self, records: list[PitCommandRecord]) -> None:
        with self._undo_lock:
            for entry in self._undo_stack:
                plan = entry["domains"].get("pit")
                if plan is not None:
                    plan["flags"], plan["fuel_l"], plan["tire_compound"] = plan_after_commands(
                        plan["flags"], plan["fuel_l"], plan["tire_compound"], records
                    )

    def _begin_reversible_action_batch(
        self,
        actions: list[CommandAction],
        state: RaceState,
    ) -> Callable[[list[str]], None] | None:
        domains = {REVERSIBLE_ACTION_DOMAINS[a.name] for a in actions if a.name in REVERSIBLE_ACTION_DOMAINS}
        if not domains:
            return None
        captured: dict[str, Any] = {}
        if "pit_menu" in domains:
            captured["pit_menu"] = next(a.params["rows"] for a in actions if a.name == "lmu_menu_changed")
        if "pit" in domains:
            captured["pit"] = {
                "flags": int(state.pit.pit_sv_flags),
                "fuel_l": float(state.pit.pit_sv_fuel_l),
                "tire_compound": state.pit.pit_sv_tire_compound,
            }
        if "overlays" in domains:
            ov = self._get_overlays_snapshot()
            captured["overlays"] = {
                "locked": bool(ov.get("locked", True)),
                "enabled": {
                    oid: bool((ov.get(oid) or {}).get("enabled", False))
                    for oid in _ALL_OVERLAY_IDS
                },
            }
        if "ui_nav" in domains:
            nav = self.get_ui_navigation_state()
            captured["ui_nav"] = {
                "tab": str(nav.get("tab") or "pitwall"),
                "sub_view": nav.get("sub_view"),
            }
        if "volume" in domains:
            captured["volume"] = int(self.audio.volume_pct)
        if "speech_speed" in domains:
            with self._settings_lock:
                audio_cfg = dict(self.settings.get("audio") or {})
            piper_spd = (
                float(self.tts.speed)
                if isinstance(self.tts, PiperTTSClient)
                else float(audio_cfg.get("piper_speed", 1.18))
            )
            edge_rate = (
                str(self.tts.rate or "+40%")
                if isinstance(self.tts, EdgeTTSClient)
                else str(audio_cfg.get("edge_rate") or "+40%")
            )
            captured["speech_speed"] = {"piper_speed": piper_spd, "edge_rate": edge_rate}
        if "voice" in domains:
            captured["voice"] = str(self.get_public_settings()["audio"]["active_voice_id"])

        with self._undo_lock:
            batch_epoch = getattr(self._turn_local, "undo_epoch", self._undo_epoch)

        def _commit(executed_descs: list[str]) -> None:
            if not executed_descs:
                return
            with self._undo_lock:
                if batch_epoch != self._undo_epoch:
                    return  # a sessao trocou desde o inicio da pergunta: o lote nao vale na nova
                self._undo_stack.append(
                    {
                        "domains": captured,
                        "actions_summary": list(executed_descs),
                    }
                )

        return _commit

    def _apply_revert_last_action(self, by_pilot: bool = True) -> tuple[bool, str]:
        with self._undo_lock:
            if not self._undo_stack:
                return False, spoken.nothing_to_undo(getattr(self, "_game", IRACING))
            if not by_pilot and "pit_menu" in self._undo_stack[-1]["domains"]:
                return False, spoken.LMU_UNDO_BY_PILOT
            entry = self._undo_stack.pop()
            epoch = self._undo_epoch

        domains: dict[str, Any] = entry.get("domains") or {}
        restored_parts: list[str] = []
        menu_failed = ""

        if "pit_menu" in domains:
            menu_ok, text = self._restore_lmu_menu(domains["pit_menu"])
            if menu_ok:
                restored_parts.append(text)
            else:
                menu_failed = f" {text}"
                with self._undo_lock:
                    if epoch == self._undo_epoch and text in lmu_box.CAN_RETRY:  # a parte do box ainda pode ser desfeita
                        self._undo_stack.append({**entry, "domains": {"pit_menu": domains["pit_menu"]}})
                if len(domains) == 1:
                    return False, text

        if "pit" in domains:
            p = domains["pit"]
            self.pit.restore_service_plan(
                int(p["flags"]),
                float(p["fuel_l"]),
                p.get("tire_compound"),
                announce=False,
            )
            restored_parts.append("plano de box restaurado")

        if "overlays" in domains:
            ov_prev = domains["overlays"]
            restore_patch: dict[str, Any] = {"locked": bool(ov_prev.get("locked", True))}
            for oid, en in (ov_prev.get("enabled") or {}).items():
                if oid in _ALL_OVERLAY_IDS:
                    restore_patch[oid] = {"enabled": bool(en)}
            self.apply_settings_update({"overlays": restore_patch, "_silent": True})
            restored_parts.append("overlays restaurados")

        if "ui_nav" in domains:
            nav = domains["ui_nav"]
            tab = str(nav.get("tab") or "pitwall")
            sub = nav.get("sub_view")
            self.request_ui_navigation(tab, str(sub) if sub else None)
            lbl = UI_TAB_LABELS.get(tab, tab)
            restored_parts.append(f"tela {lbl} restaurada")

        if "volume" in domains:
            prev_vol = int(domains["volume"])
            new_vol = self._apply_volume_action("set", prev_vol)
            restored_parts.append(f"volume de volta em {spoken.percent(new_vol)}")

        if "speech_speed" in domains:
            spd = domains["speech_speed"]
            self.apply_settings_update(
                {
                    "audio": {
                        "piper_speed": float(spd.get("piper_speed", 1.18)),
                        "edge_rate": str(spd.get("edge_rate") or "+40%"),
                    },
                    "_silent": True,
                }
            )
            restored_parts.append("velocidade de fala restaurada")

        if "voice" in domains:
            prev_voice_id = str(domains["voice"] or "")
            if prev_voice_id:
                try:
                    self.select_voice(prev_voice_id, download_if_missing=False, speak_sample=False)
                    restored_parts.append("voz anterior restaurada")
                except Exception:
                    restored_parts.append("voz anterior indisponível para restaurar")

        if not restored_parts:
            return False, spoken.nothing_to_undo(getattr(self, "_game", IRACING))
        return True, f"Desfeito: {spoken.join_and(restored_parts)}.{menu_failed}"

    def _restore_lmu_menu(self, rows: dict[str, tuple[int, int]]) -> tuple[bool, str]:
        """box/lmu-desfazer-menu"""
        editor = self.pit.menu_editor
        return editor.restore(rows) if editor is not None else (False, spoken.LMU_NO_BOX)

    def _say_feedback(self, phrase_key: str, cooldown_sec: float, **fields: str) -> str | None:
        """Retorno curto ao piloto, com limite de repeticao por chave. Devolve o texto aceito pela fila."""
        version = PHRASE_BOOK.pick(phrase_key)
        text = version.format(**fields)
        accepted = self.audio.enqueue_tts(
            text=text,
            key=f"{FEEDBACK_KEY_PREFIX}{phrase_key}",
            priority=AlertPriority.NORMAL,
            cooldown_sec=cooldown_sec,
            category="ai",  # resposta ao piloto: nao espera o cooldown global, so o da propria chave
        )
        if not accepted:
            return None
        PHRASE_BOOK.mark(phrase_key, version)
        return text

    def _apply_chatter(self, level: object) -> str:
        """alertas/nivel-de-falacao: quem fala (regras e coach) e de quanto em quanto tempo."""
        chatter = self.rules.set_chatter(level)
        self.audio.global_cooldown_sec = chatter_global_cooldown(chatter, self._base_global_cooldown_sec)
        self.lap_analyzer.min_callout_interval_sec = chatter_coach_interval(chatter, self._base_coach_interval_sec)
        return chatter

    def speak_alert_example(self, rule_id: object) -> str | None:
        """Botao "Ouvir" de um alerta: frase real do catalogo, na voz ativa, como as frases de teste.

        Devolve o texto posto na fila, ou None se a voz esta ocupada com o mesmo exemplo. Regra
        desconhecida: ValueError. A chave de teste deixa a fala fora do feed e do contexto da IA.
        """
        if not isinstance(rule_id, str) or rule_id not in ALERT_CATALOG:
            raise ValueError("Alerta desconhecido.")
        text = example_phrase(rule_id, PHRASE_BOOK.pick)
        accepted = self.audio.enqueue_tts(
            text=text,
            key=f"{VOICE_TEST_KEY_PREFIX}alert_{rule_id}",
            priority=AlertPriority.HIGH,
            cooldown_sec=0.0,
            category="ai",  # pedido do usuario: nao espera o cooldown global
        )
        if not accepted:
            return None
        self._voice_test_used = True
        return text

    def speak_slang_example(self, text: object) -> str | None:
        """interface/giria-ouvir: botao "Ouvir" de uma giria, na voz ativa, como as frases de teste.

        Devolve o texto posto na fila, ou None se a voz esta ocupada com o exemplo anterior. Texto que
        nao e uma linha valida: ValueError. A chave de teste deixa a fala fora do feed e do contexto da IA.
        """
        spoken_text = slang_example_text(text)
        accepted = self.audio.enqueue_tts(
            text=spoken_text,
            key=f"{VOICE_TEST_KEY_PREFIX}slang",
            priority=AlertPriority.HIGH,
            cooldown_sec=0.0,
            category="ai",  # pedido do usuario: nao espera o cooldown global
        )
        if not accepted:
            return None
        self._voice_test_used = True
        return spoken_text

    def speak_help_demo(self, text: str, demo_id: str) -> bool:
        """Ajuda da interface antiga: a frase ja resolvida do exemplo, na voz ativa.

        Entra em HIGH e com a chave de teste: nao fura a fila como alerta critico, nao sobrevive a uma
        interrupcao e fica fora do feed e do contexto da IA (interface/ajuda-antiga-mesma-fonte).
        """
        if self.tts is None or not getattr(self.tts, "is_configured", False):
            return False
        accepted = self.audio.enqueue_tts(
            text=text,
            key=f"{VOICE_TEST_KEY_PREFIX}help_{demo_id}",
            priority=AlertPriority.HIGH,
            cooldown_sec=0.0,
            category="ai",  # pedido do usuario: nao espera o cooldown global
        )
        if accepted:
            self._voice_test_used = True
        return bool(accepted)

    def get_settings_catalog(self) -> dict[str, Any]:
        """Padroes de fabrica e catalogo dos alertas para a tela.

        Le o arquivo de padroes uma vez: chame fora do laco do servidor (interface/disco-fora-do-laco).
        """
        if self._settings_defaults is None:
            store = SettingsStore.from_raw(read_settings_raw(get_resource_path("config", "settings.default.yaml")))
            self._settings_defaults = {gid: public_settings_defaults(store.view(gid)) for gid in GAMES}
        by_game = copy.deepcopy(self._settings_defaults)
        return {
            "defaults": by_game[self._game],
            "defaults_by_game": by_game,
            "groups": dict(PATH_GROUPS),
            "alerts": public_alert_catalog(),
        }

    def speak_voice_test(self, phrase_key: str = "voice_test") -> bool:
        """Poe na fila uma frase fixa de teste na voz ativa, sem baixar modelo (voz/troca-de-voz-na-pista)."""
        version = PHRASE_BOOK.pick(phrase_key)
        accepted = self.audio.enqueue_tts(
            text=version,
            key=f"{VOICE_TEST_KEY_PREFIX}{phrase_key}",
            priority=AlertPriority.HIGH,
            cooldown_sec=0.0,
            category="ai",  # pedido do usuario: nao espera o cooldown global
        )
        if accepted:
            PHRASE_BOOK.mark(phrase_key, version)
            self._voice_test_used = True
        return bool(accepted)

    def mic_test_problem(self) -> str | None:
        """Por que o teste nao consegue ouvir o microfone agora, em texto para a tela; None se consegue."""
        voice = self.voice
        if voice is None or not voice.is_available:
            return "Reconhecimento de voz indisponível neste computador."
        detail = str(voice.mic_error or "") if voice.is_running else str(self.mic_test.error or "")
        if not detail:
            return None
        return MIC_OPEN_ERROR.format(detail=detail.replace("Erro no microfone:", "").strip().rstrip("."))

    def open_mic_meter(self) -> dict[str, Any]:
        """interface/teste-de-microfone-e-voz: abre ou renova a janela do medidor; RuntimeError com o motivo."""
        voice = self.voice
        if voice is None or not voice.is_available:
            raise RuntimeError(str(self.mic_test_problem()))
        self.mic_test.open_meter()
        return {"ok": True, "listening": bool(voice.is_running), "error": self.mic_test_problem()}

    def run_mic_listen_test(self, *, reply: bool = False) -> dict[str, Any]:
        """voz/teste-de-microfone: grava, transcreve e devolve o texto a quem pediu.

        Nao passa por `handle_command`: nada vira comando, vai a IA, entra no feed ou e escrito em log.
        Com `reply` (pedido de teste do assistente) o engenheiro responde com uma frase fixa local.
        """
        voice = self.voice
        if voice is None or not voice.is_available:
            raise RuntimeError("Reconhecimento de voz indisponível neste computador.")
        self._voice_test_used = True
        audio = self.mic_test.record(MIC_LISTEN_SEC)
        if audio is None:
            raise RuntimeError("Já existe um teste de microfone em andamento.")
        if not audio:
            # Nenhum bloco chegou: o microfone nao abriu (ou a escuta esta reconectando); nao e "silencio".
            problem = self.mic_test_problem() or MIC_OPEN_ERROR.format(detail="nenhum áudio chegou")
            raise RuntimeError(problem)
        threshold = float(voice.energy_threshold)
        peak = peak_rms(audio, int(voice.sample_rate))
        text = ""
        if peak >= threshold:
            try:
                text = str(voice.transcribe(audio)[0] or "").strip()
            except Exception as exc:
                if type(exc).__name__ != "UnknownValueError":  # o Google ouviu e nao entendeu: nao e falha do motor
                    print(f"[VOZ] Teste de microfone: transcrição falhou ({type(exc).__name__}).", flush=True)
                    raise RuntimeError(
                        "O reconhecimento de voz falhou. Confira a internet ou o modelo de voz em Configurações e tente de novo."
                    ) from exc
        problem = None if text else ("silence" if peak < threshold else "not_understood")
        if reply:
            self.speak_voice_test("mic_test_ok" if text else "mic_test_empty")
        return {"ok": True, "text": text, "problem": problem, "peak": round(peak, 4)}

    def _on_voice_feedback(self, reason: str, heard: str) -> str | None:
        """A escuta avisa que o piloto falou e nada vai acontecer; devolve o que o engenheiro respondeu."""
        if not self.latest_state.connected:
            return None
        if reason == "wake_only":
            return self._say_feedback("wake_ack", WAKE_ACK_COOLDOWN_SEC, piloto=PHRASE_BOOK.driver_call)
        if reason == "not_understood":
            return self._say_feedback("not_understood", NOT_UNDERSTOOD_COOLDOWN_SEC)
        return None

    def _on_voice_command(self, command: str) -> None:
        if not self.latest_state.connected:
            return
        metrics = self.voice.consume_last_turn_metrics() if self.voice is not None else None
        print(f"\n[VOZ PILOTO] {command}", flush=True)
        turn = self._add_feed("pilot", "PILOTO (VOZ)", command)
        self.handle_command(command, turn_metrics=metrics, feed_turn=turn)

    def _on_ptt_press(self) -> None:
        if self.mic_test.recording:
            return  # voz/teste-de-microfone: o "fale algo" ja esta gravando; o botao nao fala por cima nem grava
        if not self.latest_state.connected:
            # voz/surdo-sem-simulador: nada e gravado, mas o aperto do botao ganha um aviso
            if self.voice is not None and self.voice.is_running:
                self._say_feedback("ptt_no_sim", PTT_NO_SIM_COOLDOWN_SEC)
            return
        if self.voice is not None and self.voice.is_running:
            self.voice.begin_ptt()

    def _on_ptt_release(self) -> None:
        if self.voice is not None:
            self.voice.end_ptt()

    @property
    def latest_state(self) -> RaceState:
        with self._state_lock:
            return self._latest_state

    def register_overlay_callback(self, cb: Any) -> None:
        self._overlay_callbacks.append(cb)

    def unregister_overlay_callback(self, cb: Any) -> None:
        try:
            self._overlay_callbacks.remove(cb)
        except ValueError:
            pass

    def set_companion_callback(self, cb: Any) -> None:
        self._companion_callback = cb

    @property
    def economy_mode(self) -> bool:
        return self._economy_mode

    def register_cache_trim_callback(self, cb: Any) -> None:
        self._cache_trim_callbacks.append(cb)

    def _run_cache_trim_callbacks(self) -> None:
        for cb in list(self._cache_trim_callbacks):
            try:
                cb()
            except Exception:
                pass

    def _warmup_local_voice_async(self) -> None:
        tts = self.tts
        if isinstance(tts, PiperTTSClient) and tts.is_configured and not getattr(tts, "_warmed_up", False):
            threading.Thread(
                target=tts.warmup,
                name="PiperWarmup",
                daemon=True,
            ).start()
        voice = self.voice
        if voice is not None and voice.is_running and voice.stt_provider == "whisper":
            threading.Thread(
                target=voice.warmup_local_models,
                name="WhisperWarmup",
                daemon=True,
            ).start()

    def _unload_idle_voice_models(self) -> bool:
        freed = False
        tts = self.tts
        if hasattr(tts, "unload") and not self.audio.is_speaking:
            try:
                freed = bool(tts.unload()) or freed
                freed = self.audio.unload_backup_tts() or freed
            except Exception:
                pass
        voice = self.voice
        if voice is not None and hasattr(voice, "unload_local_models"):
            try:
                freed = bool(voice.unload_local_models()) or freed
            except Exception:
                pass
        self._run_cache_trim_callbacks()
        if freed:
            _trim_process_working_set()
        return freed

    def get_companion_settings(self) -> dict[str, Any]:
        with self._settings_lock:
            raw = self.settings.get("companion")
            comp = dict(raw) if isinstance(raw, dict) else {}
        try:
            port = max(1024, min(65535, int(comp.get("port", 4780))))
        except (TypeError, ValueError):
            port = 4780
        raw_pin = str(comp.get("pin") or "").strip()
        pin = raw_pin if len(raw_pin) == 4 and raw_pin.isdigit() else ""
        return {
            "enabled": bool(comp.get("enabled", False)),
            "port": port,
            "allow_controls": bool(comp.get("allow_controls", False)),
            "pin": pin,
        }

    def regenerate_companion_pin(self) -> str:
        new_pin = f"{secrets.randbelow(10000):04d}"
        self.apply_settings_update({"companion": {"pin": new_pin}, "_silent": True})
        return new_pin

    def _other_game_settings(self, game: str) -> dict[str, Any]:
        """As secoes por jogo de um jogo que nao e o ativo, no formato de `get_public_settings`."""
        view = self._store.view(game)
        fuel = auto_fuel_config_of(view)
        overlays = view.get("overlays")
        return {
            "rules": {k: on for k, on in rules_config_of(view).enabled_rules.items() if rule_exists(k, game)},
            "overlays": overlays if isinstance(overlays, dict) else {},
            "auto_fuel": {
                "enabled": fuel.enabled,
                "safety_margin_laps": fuel.safety_margin_laps,
                "trigger_mode": fuel.trigger_mode,
                "manual_override": False,
            },
            "local_api": self._public_local_api(view),
        }

    @staticmethod
    def _public_local_api(view: dict[str, Any]) -> dict[str, Any]:
        enabled, port, write = local_api_config(view)
        return {"enabled": enabled, "port": port, "write": write}

    def get_public_settings(self, game: str | None = None) -> dict[str, Any]:
        """O contrato plano das telas; `game` pede as secoes por jogo de outro jogo que nao o ativo."""
        with self._settings_lock:
            active = self._game
            public = self._active_public_settings()
            if game is None or game == active or game not in GAMES:
                return public
            other = self._other_game_settings(game)
        public["game"] = game
        public["alerts"]["rules"] = other["rules"]
        public["overlays"] = other["overlays"]
        public["auto_fuel"] = other["auto_fuel"]
        public["local_api"] = other["local_api"]
        return public

    def _active_public_settings(self) -> dict[str, Any]:
        with self._settings_lock:
            ui_raw = dict(self.settings.get("ui") or {})
            audio_raw = dict(self.settings.get("audio") or {})
            ov_snap = self._get_overlays_snapshot()
        comp_snap = self.get_companion_settings()
        try:
            font_scale = max(85, min(135, int(round(float(ui_raw.get("font_scale", 100))))))
        except (TypeError, ValueError):
            font_scale = 100
        cur_tts_provider = "piper" if isinstance(self.tts, PiperTTSClient) else ("edge" if isinstance(self.tts, EdgeTTSClient) else str(audio_raw.get("tts_provider") or "piper"))
        cur_piper_voice = self.tts.voice_name if isinstance(self.tts, PiperTTSClient) else str(audio_raw.get("piper_voice") or DEFAULT_PIPER_VOICE)
        cur_edge_voice = self.tts.voice_name if isinstance(self.tts, EdgeTTSClient) else str(audio_raw.get("edge_voice") or "pt-BR-AntonioNeural")
        active_voice_id = f"{cur_tts_provider}:{cur_piper_voice if cur_tts_provider == 'piper' else cur_edge_voice}"
        return {
            "game": self._game,  # de quem sao as secoes por jogo deste retrato
            "telemetry": {
                "game": self._game_selector.choice,
                "active_game": self._game,
                "games": [{"id": g.id, "name": g.name} for g in available_games()],
                "all_games": [
                    {"id": gid, "name": game_name(gid), "box": "pit.commands" in game_profile(gid).capabilities} for gid in GAMES
                ],
            },
            "voice": {
                "enabled": bool(self.voice and self.voice.is_running),
                "mode": self.voice.mode if self.voice else "wake_word",
                "stt_provider": self.voice.stt_provider if self.voice else "whisper",
                "groq_whisper_auto": bool(self.voice.groq_whisper_auto) if self.voice else True,
                "active_stt_engine": self.voice.active_stt_engine if self.voice else "whisper_local",
                "groq_key_available": bool(self.strategist.get_provider_key("groq")),
                "whisper_model": self.voice.whisper_model if self.voice else DEFAULT_WHISPER_MODEL,
                "ptt_binding": self.ptt.binding,
                "ptt_formatted": format_ptt_binding(self.ptt.binding) if self.ptt.binding else "",
                "wake_words": list(self.voice.wake_words) if self.voice else [],
                "mic_device": self.voice.mic_device if self.voice else None,
                "energy_threshold": self.voice.energy_threshold if self.voice else 0.015,
                "silence_timeout_sec": self.voice.silence_timeout_sec if self.voice else 0.90,
            },
            "audio": {
                "radio_filter": self.audio.radio_filter,
                "volume": self.audio.volume_pct,
                "tts_provider": cur_tts_provider,
                "piper_voice": cur_piper_voice,
                "edge_voice": cur_edge_voice,
                "active_voice_id": active_voice_id,
                "piper_speed": self.tts.speed if isinstance(self.tts, PiperTTSClient) else float(audio_raw.get("piper_speed", 1.18)),
                "edge_rate": self.tts.rate if isinstance(self.tts, EdgeTTSClient) else str(audio_raw.get("edge_rate") or "+40%"),
                "output_device": self.audio.output_device,
                "engineer_style": PHRASE_BOOK.style,
                "engineer_slang": SLANG_BOOK.public(),
            },
            "alerts": {
                "rules": {k: on for k, on in self.rules.config.enabled_rules.items() if rule_exists(k, self._game)},
                "chatter": self.rules.chatter,
            },
            "overlays": ov_snap,
            "obs": {
                "enabled": self._obs_enabled,
                "running": self.obs_server.is_running,
                "port": self.obs_server.port,
                # overlays/obs-erro-no-estado: porta ocupada ou invalida, com o que fazer; None sem erro
                "error": self.obs_server.last_error,
            },
            "companion": comp_snap,
            "performance": {
                "economy_mode": self._economy_mode,
                "auto_unload_standby_sec": int(round(self._standby_unload_sec)),
            },
            "ui": {
                "theme": str(ui_raw.get("theme") or "dark") if str(ui_raw.get("theme") or "dark") in ("dark", "light") else "dark",
                "font_scale": font_scale,
                "v2_video_watched": bool(ui_raw.get("v2_video_watched", False)),
                "v2_tour_completed": bool(ui_raw.get("v2_tour_completed", False)),
                "first_run_wizard_seen": first_run_wizard_seen(ui_raw),
                "show_discord_card": bool(ui_raw.get("show_discord_card", True)),
                "minimize_to_tray": bool(ui_raw.get("minimize_to_tray", False)),
                "start_minimized_to_tray": bool(ui_raw.get("start_minimized_to_tray", False)),
                "all_in_one": _sanitize_all_in_one_ui(ui_raw.get("all_in_one")),
            },
            "auto_fuel": {
                "enabled": self.auto_fuel.config.enabled,
                "safety_margin_laps": self.auto_fuel.config.safety_margin_laps,
                "trigger_mode": self.auto_fuel.config.trigger_mode,
                "manual_override": self.auto_fuel.manual_override_active,
            },
            "local_api": self._public_local_api(self.settings),
            "ai": self.strategist.get_providers_public_state(),
        }

    def apply_settings_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Aplica alteracoes vindas das Configuracoes ao vivo e salva em config/settings.yaml.

        `_game` no pedido diz de que jogo sao as chaves por jogo dele; sem isso, do jogo ativo.
        """
        _check_settings_patch(patch)  # recusa com ValueError antes de mudar qualquer coisa
        requested_game = patch.get("_game")
        ov_snapshot: dict[str, Any] | None = None
        companion_changed = False
        should_trim_memory = False
        yaml_text: str | None = None
        ai_feed_msg: tuple[str, str, str] | None = None
        env_error: str | None = None
        self.last_settings_warning = None
        save_seq = 0

        # A fila (_settings_apply_lock) fica presa a aplicacao inteira; o _settings_lock e solto em volta
        # de cada operacao lenta (_settings_lock_released) para quem le a configuracao nao esperar.
        with self._settings_apply_lock, self._settings_lock:
            patch = self._keep_active_part(patch)
            if "_overlays_reset_done" in patch:
                self._overlays_reset_done = max(self._overlays_reset_done, int(float(patch["_overlays_reset_done"] or 0)))
            if "game" in patch.get("telemetry", {}):
                # A troca em si espera o app desconectar (_game_stage)
                self._game_selector.choice = patch["telemetry"]["game"]
                self.settings.setdefault("telemetry", {})["game"] = self._game_selector.choice
            local_patch = {k: v for k, v in patch.get("local_api", {}).items() if k in ("enabled", "port", "write")}
            if local_patch:
                self.settings["local_api"] = {**self._public_local_api(self.settings), **local_patch}
                reader = getattr(self.telemetry, "local_api", None)  # no simulado nao ha
                if reader is not None:
                    reader.configure(*local_api_config(self.settings))
            rules_patch = patch.get("alerts", {}).get("rules")
            if isinstance(rules_patch, dict):
                for rule_id, enabled in rules_patch.items():
                    self.rules.set_rule_enabled(rule_id, bool(enabled))
                self.lap_analyzer.enabled = self.rules.is_rule_enabled("corner_coaching")
                self.settings.setdefault("alerts", {})["rules"] = dict(self.rules.config.enabled_rules)
            if "chatter" in patch.get("alerts", {}):
                self.settings.setdefault("alerts", {})["chatter"] = self._apply_chatter(patch["alerts"]["chatter"])

            audio_patch = patch.get("audio", {})
            if "volume" in audio_patch:
                try:
                    vol_pct = self.audio.set_volume_pct(int(round(float(audio_patch["volume"]))))
                    self.settings.setdefault("audio", {})["volume"] = vol_pct
                except (TypeError, ValueError):
                    pass
            if "engineer_style" in audio_patch:
                PHRASE_BOOK.style = str(audio_patch["engineer_style"])
                self.settings.setdefault("audio", {})["engineer_style"] = PHRASE_BOOK.style
            if "engineer_slang" in audio_patch:
                SLANG_BOOK.entries = normalize_slang(audio_patch["engineer_slang"])
                self.settings.setdefault("audio", {})["engineer_slang"] = SLANG_BOOK.public()
            if "radio_filter" in audio_patch:
                self.audio.radio_filter = bool(audio_patch["radio_filter"])
                self.settings.setdefault("audio", {})["radio_filter"] = self.audio.radio_filter
            if "output_device" in audio_patch:
                self.audio.output_device = audio_patch["output_device"]
                self.settings.setdefault("audio", {})["output_device"] = self.audio.output_device
            if "edge_rate" in audio_patch:
                rate_str = str(audio_patch["edge_rate"]).strip()
                if rate_str:
                    self.settings.setdefault("audio", {})["edge_rate"] = rate_str
                    if isinstance(self.tts, EdgeTTSClient):
                        self.tts.rate = rate_str
            if "piper_speed" in audio_patch:
                try:
                    spd = max(0.6, min(2.0, float(audio_patch["piper_speed"])))
                except (TypeError, ValueError):
                    spd = 1.18
                self.settings.setdefault("audio", {})["piper_speed"] = spd
                if isinstance(self.tts, PiperTTSClient):
                    self.tts.speed = spd
            recreate_tts = False
            if "piper_voice" in audio_patch:
                pv = str(audio_patch["piper_voice"] or "").strip()
                if pv:
                    old_pv = str(self.settings.get("audio", {}).get("piper_voice") or "")
                    self.settings.setdefault("audio", {})["piper_voice"] = pv
                    if pv != old_pv or (isinstance(self.tts, PiperTTSClient) and self.tts.voice_name != pv):
                        recreate_tts = True
            if "edge_voice" in audio_patch:
                ev = str(audio_patch["edge_voice"] or "").strip()
                if ev:
                    old_ev = str(self.settings.get("audio", {}).get("edge_voice") or "")
                    self.settings.setdefault("audio", {})["edge_voice"] = ev
                    if ev != old_ev or (isinstance(self.tts, EdgeTTSClient) and self.tts.voice_name != ev):
                        recreate_tts = True
            if "tts_provider" in audio_patch:
                prov = str(audio_patch["tts_provider"]).strip().lower()
                if prov in ("piper", "edge", "gemini", "auto"):
                    self.settings.setdefault("audio", {})["tts_provider"] = prov
                    recreate_tts = True
            if recreate_tts:
                old_tts = self.tts
                eff_prov = str(self.settings.get("audio", {}).get("tts_provider") or "piper").strip().lower()
                new_tts = self._swap_tts_unlocked(old_tts, eff_prov)
                self.tts = new_tts
                self.audio.tts_client = new_tts
                if isinstance(new_tts, PiperTTSClient) and new_tts.is_configured and self.latest_state.connected:
                    threading.Thread(
                        target=new_tts.warmup,
                        name="PiperWarmup",
                        daemon=True,
                    ).start()

            voice_patch = patch.get("voice", {})
            if self.voice is not None and voice_patch:
                with self._settings_lock_released():
                    self.voice.update_config(
                        wake_words=voice_patch.get("wake_words"),
                        energy_threshold=voice_patch.get("energy_threshold"),
                        mic_device=voice_patch.get("mic_device", ...),
                        mode=voice_patch.get("mode"),
                        stt_provider=voice_patch.get("stt_provider"),
                        whisper_model=voice_patch.get("whisper_model"),
                        silence_timeout_sec=voice_patch.get("silence_timeout_sec"),
                        groq_whisper_auto=voice_patch.get("groq_whisper_auto"),
                    )
                    if "ptt_binding" in voice_patch:
                        self.ptt.set_binding(voice_patch.get("ptt_binding"))
                    if "enabled" in voice_patch:
                        want_on = bool(voice_patch["enabled"])
                        if want_on and not self.voice.is_running:
                            self.voice.start()
                        elif not want_on and self.voice.is_running:
                            self.voice.stop()
                    self._sync_ptt_running()
                v_cfg = self.settings.setdefault("voice", {})
                v_cfg["enabled"] = self.voice.is_running
                v_cfg["mode"] = self.voice.mode
                v_cfg["stt_provider"] = self.voice.stt_provider
                v_cfg["groq_whisper_auto"] = bool(self.voice.groq_whisper_auto)
                v_cfg["whisper_model"] = self.voice.whisper_model
                v_cfg["ptt_binding"] = self.ptt.binding
                v_cfg["wake_words"] = list(self.voice.wake_words)
                v_cfg["mic_device"] = self.voice.mic_device
                v_cfg["energy_threshold"] = self.voice.energy_threshold
                v_cfg["silence_timeout_sec"] = self.voice.silence_timeout_sec

            overlays_patch = patch.get("overlays")
            if isinstance(overlays_patch, dict):
                ov_cfg = self.settings.setdefault("overlays", {})
                for key, val in overlays_patch.items():
                    if isinstance(val, dict) and isinstance(ov_cfg.get(key), dict):
                        ov_cfg[key].update(val)
                    else:
                        ov_cfg[key] = val
                ov_snapshot = {k: (dict(v) if isinstance(v, dict) else v) for k, v in ov_cfg.items()}

            obs_patch = patch.get("obs")
            if isinstance(obs_patch, dict):
                want_obs = bool(obs_patch.get("enabled", self._obs_enabled))
                new_port = int(float(obs_patch.get("port", self.obs_server.port)))
                port_changed = new_port != self.obs_server.port
                with self._settings_lock_released():
                    if port_changed and self.obs_server.is_running:
                        self.obs_server.stop()
                    self.obs_server.port = new_port
                    self._obs_enabled = want_obs
                    # overlays/obs-nova-tentativa: servidor parado com o OBS ligado tenta de novo a cada aplicacao
                    if want_obs and not self.obs_server.is_running:
                        self._start_obs_server()
                    elif not want_obs:
                        self.obs_server.stop()
                obs_cfg = self.settings.setdefault("obs", {})
                obs_cfg["enabled"] = self._obs_enabled
                obs_cfg["port"] = self.obs_server.port

            ui_patch = patch.get("ui")
            if isinstance(ui_patch, dict):
                ui_cfg = self.settings.setdefault("ui", {})
                if "theme" in ui_patch:
                    t_val = str(ui_patch["theme"] or "dark").strip().lower()
                    if t_val in ("dark", "light"):
                        ui_cfg["theme"] = t_val
                if "font_scale" in ui_patch:
                    try:
                        ui_cfg["font_scale"] = max(85, min(135, int(round(float(ui_patch["font_scale"])))))
                    except (TypeError, ValueError):
                        pass
                if "v2_video_watched" in ui_patch:
                    ui_cfg["v2_video_watched"] = bool(ui_patch["v2_video_watched"])
                if "v2_tour_completed" in ui_patch:
                    ui_cfg["v2_tour_completed"] = bool(ui_patch["v2_tour_completed"])
                if "first_run_wizard_seen" in ui_patch:
                    ui_cfg["first_run_wizard_seen"] = bool(ui_patch["first_run_wizard_seen"])
                if "show_discord_card" in ui_patch:
                    ui_cfg["show_discord_card"] = bool(ui_patch["show_discord_card"])
                if "minimize_to_tray" in ui_patch:
                    ui_cfg["minimize_to_tray"] = bool(ui_patch["minimize_to_tray"])
                if "start_minimized_to_tray" in ui_patch:
                    ui_cfg["start_minimized_to_tray"] = bool(ui_patch["start_minimized_to_tray"])
                if "all_in_one" in ui_patch and isinstance(ui_patch["all_in_one"], dict):
                    aio_patch = ui_patch["all_in_one"]
                    cur_aio = _sanitize_all_in_one_ui(ui_cfg.get("all_in_one"))
                    merged_colors = dict(cur_aio["colors"])
                    if "colors" in aio_patch and isinstance(aio_patch["colors"], dict):
                        if len(aio_patch["colors"]) == 0:
                            merged_colors = {}
                        else:
                            for k, v in aio_patch["colors"].items():
                                if k in _AIO_COLOR_KEYS and isinstance(v, str) and _HEX_COLOR_RE.match(v.strip()):
                                    merged_colors[k] = v.strip().lower()
                    merged_aio = {
                        "preset": aio_patch.get("preset", cur_aio["preset"]),
                        "font_scale": aio_patch.get("font_scale", cur_aio["font_scale"]),
                        "density": aio_patch.get("density", cur_aio["density"]),
                        "colors": merged_colors,
                    }
                    ui_cfg["all_in_one"] = _sanitize_all_in_one_ui(merged_aio)

            comp_patch = patch.get("companion")
            if isinstance(comp_patch, dict):
                comp_cfg = self.settings.setdefault("companion", {})
                if "enabled" in comp_patch:
                    comp_cfg["enabled"] = bool(comp_patch["enabled"])
                    companion_changed = True
                if "port" in comp_patch:
                    try:
                        comp_cfg["port"] = max(1024, min(65535, int(comp_patch["port"])))
                        companion_changed = True
                    except (TypeError, ValueError):
                        pass
                if "allow_controls" in comp_patch:
                    comp_cfg["allow_controls"] = bool(comp_patch["allow_controls"])
                if "pin" in comp_patch:
                    raw_pin = str(comp_patch["pin"] or "").strip()
                    if len(raw_pin) == 4 and raw_pin.isdigit():
                        comp_cfg["pin"] = raw_pin
                    elif raw_pin == "":
                        comp_cfg["pin"] = ""
                if bool(comp_cfg.get("allow_controls", False)):
                    cur_pin = str(comp_cfg.get("pin") or "").strip()
                    if not (len(cur_pin) == 4 and cur_pin.isdigit()):
                        comp_cfg["pin"] = f"{secrets.randbelow(10000):04d}"

            af_patch = patch.get("auto_fuel")
            if isinstance(af_patch, dict):
                updated_af = self.auto_fuel.update_config(
                    enabled=af_patch.get("enabled"),
                    safety_margin_laps=af_patch.get("safety_margin_laps"),
                    trigger_mode=af_patch.get("trigger_mode"),
                )
                af_cfg = self.settings.setdefault("auto_fuel", {})
                af_cfg["enabled"] = updated_af.enabled
                af_cfg["safety_margin_laps"] = updated_af.safety_margin_laps
                af_cfg["trigger_mode"] = updated_af.trigger_mode

            perf_patch = patch.get("performance")
            if isinstance(perf_patch, dict):
                perf_cfg = self.settings.setdefault("performance", {})
                if "auto_unload_standby_sec" in perf_patch:
                    try:
                        self._standby_unload_sec = max(5.0, float(perf_patch["auto_unload_standby_sec"]))
                        perf_cfg["auto_unload_standby_sec"] = int(round(self._standby_unload_sec))
                    except (TypeError, ValueError):
                        pass
                if "economy_mode" in perf_patch:
                    want_eco = bool(perf_patch["economy_mode"])
                    if want_eco != self._economy_mode:
                        if want_eco:
                            cur_ov_cfg = self.settings.setdefault("overlays", {})
                            saved_games = self._economy_snapshot()
                            cur_tts_prov = (
                                "piper"
                                if isinstance(self.tts, PiperTTSClient)
                                else ("edge" if isinstance(self.tts, EdgeTTSClient) else str(self.settings.get("audio", {}).get("tts_provider") or "piper"))
                            )
                            cur_stt_prov = self.voice.stt_provider if self.voice is not None else str(self.settings.get("voice", {}).get("stt_provider") or "whisper")
                            perf_cfg["saved_before_economy"] = {
                                "stt_provider": cur_stt_prov,
                                "tts_provider": cur_tts_prov,
                                "obs_enabled": self._obs_enabled,
                                "companion_enabled": bool(self.settings.get("companion", {}).get("enabled", False)),
                                "games": saved_games,
                            }
                            if self.voice is not None:
                                with self._settings_lock_released():
                                    self.voice.update_config(stt_provider="google")
                                    self.voice.unload_local_models()
                                self.settings.setdefault("voice", {})["stt_provider"] = self.voice.stt_provider
                            if _is_edge_runtime_available():
                                old_tts = self.tts
                                self.settings.setdefault("audio", {})["tts_provider"] = "edge"
                                new_tts = self._swap_tts_unlocked(old_tts, "edge")
                                self.tts = new_tts
                                self.audio.tts_client = new_tts
                            self._obs_enabled = False
                            with self._settings_lock_released():
                                self.obs_server.stop()  # parado tambem: limpa o erro de porta de quem foi desligado
                            self.settings.setdefault("obs", {})["enabled"] = False
                            comp_cfg = self.settings.setdefault("companion", {})
                            if comp_cfg.get("enabled", False):
                                comp_cfg["enabled"] = False
                                companion_changed = True
                            self._economy_off_per_game()
                            ov_snapshot = {k: (dict(v) if isinstance(v, dict) else v) for k, v in cur_ov_cfg.items()}
                            self._economy_mode = True
                            perf_cfg["economy_mode"] = True
                            should_trim_memory = True
                            if not patch.get("_silent"):
                                ai_feed_msg = (
                                    "MODO ECONOMIA",
                                    "Modo Economia (PC Fraco) ativado: RAM reduzida, voz em nuvem leve e overlays/OBS/LAN desligados.",
                                    "MODO ECONOMIA ATIVADO",
                                )
                        else:
                            saved = perf_cfg.get("saved_before_economy") if isinstance(perf_cfg.get("saved_before_economy"), dict) else {}
                            restore_stt = str(saved.get("stt_provider") or "whisper").strip().lower()
                            restore_tts = str(saved.get("tts_provider") or "piper").strip().lower()
                            restore_obs = bool(saved.get("obs_enabled", False))
                            restore_comp = bool(saved.get("companion_enabled", False))

                            if self.voice is not None:
                                with self._settings_lock_released():
                                    self.voice.update_config(stt_provider=restore_stt)
                                self.settings.setdefault("voice", {})["stt_provider"] = self.voice.stt_provider
                            old_tts = self.tts
                            if restore_tts not in ("piper", "edge", "gemini", "auto"):
                                restore_tts = "piper"
                            self.settings.setdefault("audio", {})["tts_provider"] = restore_tts
                            new_tts = self._swap_tts_unlocked(old_tts, restore_tts)
                            self.tts = new_tts
                            self.audio.tts_client = new_tts
                            self._obs_enabled = restore_obs
                            with self._settings_lock_released():
                                if restore_obs and not self.obs_server.is_running:
                                    self._start_obs_server()
                                elif not restore_obs and self.obs_server.is_running:
                                    self.obs_server.stop()
                            self.settings.setdefault("obs", {})["enabled"] = restore_obs
                            comp_cfg = self.settings.setdefault("companion", {})
                            if bool(comp_cfg.get("enabled", False)) != restore_comp:
                                comp_cfg["enabled"] = restore_comp
                                companion_changed = True
                            self._economy_restore_per_game(saved)
                            cur_ov_cfg = self.settings.setdefault("overlays", {})
                            ov_snapshot = {k: (dict(v) if isinstance(v, dict) else v) for k, v in cur_ov_cfg.items()}
                            self._economy_mode = False
                            perf_cfg["economy_mode"] = False
                            perf_cfg["saved_before_economy"] = {}
                            if self.latest_state.connected:
                                self._warmup_local_voice_async()
                            if not patch.get("_silent"):
                                ai_feed_msg = (
                                    "MODO PADRÃO",
                                    "Modo Economia desativado: preferências anteriores restauradas.",
                                    "MODO PADRÃO RESTAURADO",
                                )

            ai_patch = patch.get("ai")
            if isinstance(ai_patch, dict):
                ai_cfg = self.settings.setdefault("ai", {})
                keys_changed = False
                new_priority: list[str] | None = None
                if "provider_priority" in ai_patch and isinstance(ai_patch.get("provider_priority"), list):
                    new_priority = normalize_provider_priority(ai_patch.get("provider_priority"))
                    ai_cfg["provider_priority"] = list(new_priority)

                new_prov_cfgs: dict[str, dict[str, Any]] = {}
                new_prov_keys: dict[str, str | list[str]] = {}

                def _update_keys(pid: str, key_patch: dict[str, Any]) -> None:
                    nonlocal keys_changed, env_error
                    new_keys = _apply_key_patch(self.strategist.get_provider_keys(pid), key_patch)
                    try:
                        new_prov_keys[pid] = save_env_api_keys(PROVIDER_MAP[pid].env_var, new_keys, self.env_path)
                    except (OSError, UnicodeError) as exc:
                        # Sem .env gravado a chave nao muda nem em memoria; o resto do pedido segue
                        env_error = f"{type(exc).__name__}: {exc}"
                        return
                    keys_changed = True

                if "api_key" in ai_patch:
                    _update_keys("gemini", {"api_key": ai_patch.get("api_key")})

                raw_provs = ai_patch.get("providers")
                if isinstance(raw_provs, dict):
                    saved_provs = ai_cfg.setdefault("providers", {})
                    if not isinstance(saved_provs, dict):
                        saved_provs = {}
                        ai_cfg["providers"] = saved_provs
                    for pid, p_patch in raw_provs.items():
                        pid_clean = str(pid or "").strip().lower()
                        spec = PROVIDER_MAP.get(pid_clean)
                        if spec is None or not isinstance(p_patch, dict):
                            continue
                        cur_entry = saved_provs.get(pid_clean)
                        if not isinstance(cur_entry, dict):
                            cur_entry = {}
                            saved_provs[pid_clean] = cur_entry
                        cfg_update: dict[str, Any] = {}
                        if "enabled" in p_patch:
                            enabled_val = bool(p_patch["enabled"])
                            cur_entry["enabled"] = enabled_val
                            cfg_update["enabled"] = enabled_val
                        if "model" in p_patch and str(p_patch.get("model") or "").strip():
                            model_val = str(p_patch["model"]).strip()
                            cur_entry["model"] = model_val
                            cfg_update["model"] = model_val
                            if pid_clean == "gemini":
                                ai_cfg["text_model"] = model_val
                        if pid_clean == "ollama" and "base_url" in p_patch:
                            url_val = validate_ollama_base_url(p_patch.get("base_url"))
                            cur_entry["base_url"] = url_val
                            cfg_update["base_url"] = url_val
                        if cfg_update:
                            new_prov_cfgs[pid_clean] = cfg_update
                        # SEGURANCA: chaves NUNCA entram em settings.yaml; apenas .env
                        if spec.env_var and any(f in p_patch for f in ("api_key", "add_keys", "remove_key_ids")):
                            _update_keys(pid_clean, p_patch)

                if new_priority is not None or new_prov_cfgs or new_prov_keys:
                    self.strategist.configure_providers(
                        provider_priority=new_priority,
                        providers_config=new_prov_cfgs or None,
                        provider_keys=new_prov_keys or None,
                    )
                if keys_changed and not patch.get("_silent"):
                    ai_state = self.strategist.get_providers_public_state()
                    if ai_state["configured"]:
                        active_lbl = ai_state.get("active_provider_label") or "IA"
                        cnt = int(ai_state.get("configured_count") or 1)
                        ai_feed_msg = (
                            f"IA · {active_lbl.upper()}",
                            f"Chave(s) salva(s) no .env — {cnt} provedor(es) ativo(s), prioridade #1: {active_lbl}.",
                            f"IA ATIVA · {active_lbl.upper()}",
                        )
                    else:
                        ai_feed_msg = (
                            "IA OFFLINE",
                            "Chave(s) de IA removida(s) — operando em modo offline (comandos locais ativos).",
                            "IA EM MODO OFFLINE",
                        )

            if env_error is not None:
                print(f"[AVISO] Falha ao gravar {self.env_path}: {env_error}")
                ai_feed_msg = (
                    "IA · ERRO",
                    # So o tipo do erro: o texto dele traz o caminho com o nome do usuario do Windows
                    f"Não foi possível gravar as chaves no .env ({env_error.split(':', 1)[0]}). "
                    "As demais configurações foram salvas.",
                    "FALHA AO GRAVAR O .ENV",
                )
                self.last_settings_warning = (
                    "As chaves de IA não foram gravadas: o arquivo .env não pôde ser escrito. "
                    "As demais configurações foram salvas."
                )

            try:
                yaml_text = self._settings_yaml()
                self._settings_save_seq += 1
                save_seq = self._settings_save_seq
            except Exception as exc:
                print(f"[AVISO] Falha ao serializar {self.config_path}: {exc}")

        if ov_snapshot is not None and not patch.get("_skip_overlay_callbacks"):
            self._notify_overlays(ov_snapshot)

        if companion_changed and self._companion_callback is not None:
            try:
                self._companion_callback()
            except Exception:
                pass

        if should_trim_memory:
            self._run_cache_trim_callbacks()
            _trim_process_working_set()

        if ai_feed_msg is not None:
            self._add_feed("pit", ai_feed_msg[0], ai_feed_msg[1])

        if yaml_text is not None:
            self._write_settings_in_order(save_seq, yaml_text)

        if not patch.get("_silent"):
            self._add_feed("pit", "CONFIG", "Configurações atualizadas e salvas.")
        return self.get_public_settings(requested_game)

    def _keep_active_part(self, patch: dict[str, Any]) -> dict[str, Any]:
        """O que do pedido vale para o jogo ativo; as chaves por jogo de outro vao direto para o grupo dele.

        Chame com a fila das aplicacoes presa: a troca de jogo usa a mesma, e o jogo ativo nao muda no meio.
        """
        game = patch.get("_game") or self._game
        if "auto_fuel" in patch and "pit.commands" not in game_profile(game).capabilities:
            raise ValueError(f"Configuração inválida: o combustível automático não existe no {game_name(game)}.")
        if "local_api" in patch and game != LMU:
            raise ValueError(f"Configuração inválida: a leitura do plano de box pela API local não existe no {game_name(game)}.")
        if game == self._game:
            return patch
        flags = {key: value for key, value in patch.items() if key.startswith("_") and key != "_game"}
        general, asked = split_settings({key: value for key, value in patch.items() if not key.startswith("_")})
        # Como no jogo ativo, so isto tem gravacao pela interface; o resto do pedido e ignorado
        mine: dict[str, Any] = {}
        if isinstance(asked.get("overlays"), dict):
            mine["overlays"] = asked["overlays"]
        rules = asked.get("alerts", {}).get("rules")
        if isinstance(rules, dict):
            mine["alerts"] = {"rules": {rule_id: bool(on) for rule_id, on in rules.items()}}
        local = asked.get("local_api")
        if isinstance(local, dict):
            mine["local_api"] = {k: v for k, v in local.items() if k in ("enabled", "port", "write")}
        fuel = asked.get("auto_fuel")
        if isinstance(fuel, dict):
            known = {k: v for k, v in fuel.items() if k in ("enabled", "safety_margin_laps", "trigger_mode") and v is not None}
            checked = AutoFuelController(self.pit, auto_fuel_config_of(self._store.view(game))).update_config(**known)
            mine["auto_fuel"] = {
                "enabled": checked.enabled,
                "safety_margin_laps": checked.safety_margin_laps,
                "trigger_mode": checked.trigger_mode,
            }
        self._store.update_game(game, mine)
        return {**general, **flags}

    def _game_parts(self) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
        """(jogo, overlays, regras de alerta) de cada jogo, editaveis: do ativo pela visao, dos outros pelo grupo."""
        parts = []
        for gid in GAMES:
            group = self.settings if gid == self._game else self._store.doc[gid]
            parts.append((gid, group.setdefault("overlays", {}), group.setdefault("alerts", {}).setdefault("rules", {})))
        return parts

    def _economy_snapshot(self) -> dict[str, Any]:
        """O que cada jogo tem ligado, para devolver depois."""
        return {
            gid: {
                "corner_coaching": bool(rules.get("corner_coaching", DEFAULT_ENABLED_RULES["corner_coaching"])),
                "enabled_overlays": [
                    oid for oid in _ALL_OVERLAY_IDS if isinstance(overlays.get(oid), dict) and overlays[oid].get("enabled")
                ],
            }
            for gid, overlays, rules in self._game_parts()
        }

    def _economy_off_per_game(self) -> None:
        """Desliga overlays e coach nos dois jogos."""
        for _gid, overlays, rules in self._game_parts():
            rules["corner_coaching"] = False
            for oid in _ALL_OVERLAY_IDS:
                entry = overlays.setdefault(oid, {})
                if isinstance(entry, dict):
                    entry["enabled"] = False
        self.rules.set_rule_enabled("corner_coaching", False)
        self.lap_analyzer.enabled = False

    def _economy_restore_per_game(self, saved: dict[str, Any]) -> None:
        """Devolve a cada jogo o que era dele. Lista guardada antes dos grupos vale para todos."""
        games = saved.get("games") if isinstance(saved.get("games"), dict) else {}
        for gid, overlays, rules in self._game_parts():
            mine = games.get(gid) if isinstance(games.get(gid), dict) else saved
            rules["corner_coaching"] = bool(mine.get("corner_coaching", True))
            for oid in mine.get("enabled_overlays") or []:
                if oid in _ALL_OVERLAY_IDS and isinstance(overlays.setdefault(oid, {}), dict):
                    overlays[oid]["enabled"] = True
            if gid == self._game:
                self.rules.set_rule_enabled("corner_coaching", rules["corner_coaching"])
                self.lap_analyzer.enabled = rules["corner_coaching"]

    def _notify_overlays(self, snapshot: dict[str, Any]) -> None:
        for cb in list(self._overlay_callbacks):
            try:
                cb(snapshot)
            except Exception:
                pass

    def _save_migrated_devices(self) -> None:
        """Grava o settings.yaml com os nomes no lugar dos indices; falha de disco nao impede o app de abrir."""
        try:
            yaml_text = self._settings_yaml()
            self._keep_flat_copy()
            self._write_config_atomic(self.config_path, yaml_text, self._config_file_lock)
        except Exception as exc:
            print(f"[AVISO] Falha ao gravar os nomes dos dispositivos de audio em {self.config_path}: {exc}")

    @contextmanager
    def _settings_lock_released(self) -> Iterator[None]:
        """Operacao lenta de apply_settings_update: roda sem o _settings_lock e o retoma na saida.

        So vale dentro da aplicacao, que segue presa na fila (_settings_apply_lock): outra aplicacao nao entra
        no meio, mas quem so le a configuracao (o estado enviado a interface) nao espera a operacao.
        """
        self._settings_lock.release()
        try:
            yield
        finally:
            self._settings_lock.acquire()

    def _swap_tts_unlocked(self, old_tts: Any, provider: str) -> Any:
        """Cria o TTS do provedor e descarrega o anterior, fora do _settings_lock; devolve o novo."""
        with self._settings_lock_released():
            new_tts = create_tts_client(self.settings, provider=provider)
            if old_tts is not new_tts and hasattr(old_tts, "unload"):
                try:
                    old_tts.unload()
                except Exception:
                    pass
        return new_tts

    def _write_settings_in_order(self, save_seq: int, yaml_text: str) -> None:
        """Grava o settings.yaml, a menos que um estado mais novo ja tenha sido gravado."""
        with self._config_file_lock:
            if save_seq <= self._settings_written_seq:
                return
            try:
                self._keep_flat_copy()
            except OSError as exc:
                # distribuicao/migracao-em-grupos: sem a copia, o arquivo antigo do usuario nao e trocado
                print(f"[AVISO] Configuracoes nao gravadas: falha ao guardar a copia de {self.config_path}: {exc}")
                return
            self._settings_written_seq = save_seq
            self._write_config_atomic(self.config_path, yaml_text)

    def _keep_flat_copy(self) -> None:
        """Antes da primeira gravacao em grupos, guarda o arquivo no formato antigo; depois nao faz nada."""
        if not self._store.migrated:
            return
        if self.config_path.exists() and not is_grouped(read_settings_raw(self.config_path)):
            backup_flat_file(self.config_path)
        self._store.migrated = False

    @staticmethod
    def _write_config_atomic(cfg_path: Path, yaml_text: str, lock: threading.Lock | None = None) -> bool:
        """Grava num temporario e troca; False se o disco recusou (o arquivo antigo fica)."""
        ctx = lock if lock is not None else threading.Lock()
        with ctx:
            tmp_cfg = cfg_path.with_name(
                f"{cfg_path.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp"
            )
            try:
                cfg_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_cfg.write_text(yaml_text, encoding="utf-8")
                last_exc: Exception | None = None
                for attempt in range(4):
                    try:
                        os.replace(tmp_cfg, cfg_path)
                        return True
                    except (PermissionError, OSError) as exc:
                        last_exc = exc
                        if attempt < 3:
                            time.sleep(0.04 * (attempt + 1))
                if last_exc is not None:
                    raise last_exc
            except Exception as exc:
                print(f"[AVISO] Falha ao salvar {cfg_path}: {exc}")
                try:
                    if tmp_cfg.exists():
                        tmp_cfg.unlink()
                except Exception:
                    pass
            return False

    def _sync_ptt_running(self) -> None:
        need_ptt = bool(
            self.voice is not None
            and self.voice.is_running
            and self.voice.mode in ("ptt", "both")
            and self.ptt.binding
        )
        if need_ptt and not self.ptt.is_running:
            self.ptt.start()
        elif not need_ptt and self.ptt.is_running:
            self.ptt.stop()

    def start(self, enable_hotkeys: bool = True) -> None:
        self.audio.start()
        self._stop_event.clear()
        self._loop_thread = threading.Thread(target=self._telemetry_loop, name="TelemetryLoop", daemon=True)
        self._loop_thread.start()
        self._hotkeys_wanted = enable_hotkeys
        if enable_hotkeys and self.hotkeys is not None:
            self.hotkeys.start()
        if self._voice_autostart and self.voice is not None:
            self.voice.start()
        self._sync_ptt_running()
        if self._obs_enabled:
            self._start_obs_server()

    def _start_obs_server(self) -> bool:
        """Abre o servidor do OBS e, se a porta nao abrir, avisa na lista de avisos.

        O erro fica em obs_server.last_error e vai para a tela por get_public_settings
        (interface/obs-erro-avisado-no-radio).
        """
        if self.obs_server.start():
            return True
        self.add_system_notice("OBS", self.obs_server.last_error or "O servidor do OBS não abriu.", audit=False)
        return False

    def stop(self) -> None:
        self.obs_server.stop()
        self.ptt.stop()
        if self.voice is not None:
            self.voice.stop()
        if self.hotkeys is not None:
            self.hotkeys.stop()
        self._stop_event.set()
        if self._loop_thread is not None:
            self._loop_thread.join(timeout=3.0)
            self._loop_thread = None
        self.audio.stop()
        self.telemetry.disconnect()

    def _telemetry_loop(self) -> None:
        loop = _TelemetryLoopState()
        while not self._stop_event.is_set():
            tick_start = time.monotonic()
            sleep_for = self._telemetry_tick(loop, tick_start) - (time.monotonic() - tick_start)
            if sleep_for > 0:
                time.sleep(sleep_for)

    def _telemetry_tick(self, loop: _TelemetryLoopState, now: float) -> float:
        """Uma leitura do simulador e tudo o que depende dela. Devolve o intervalo ate a proxima."""
        try:
            if loop.read_failures >= _READ_FAILURES_TO_DISCONNECT:
                self.telemetry.connect()
            state = self.telemetry.read_state()
            loop.read_failures = 0
        except Exception as exc:
            self._report_background_error(exc, "leitura")
            loop.read_failures += 1
            if loop.read_failures < _READ_FAILURES_TO_DISCONNECT:
                return _READ_RETRY_SEC
            # Leitura velha nao pode continuar valendo como ao vivo, nem o que o cliente acumulou dela
            self._run_stage("desconexao", self.telemetry.disconnect)
            state = RaceState()
        state.game = self._game

        if state.connected:
            self._run_stage("mapa", lambda: self._track_map_stage(state))
            self._run_stage("tela cheia", lambda: self._fullscreen_stage(loop, state, now))
            self._run_stage("api local", self._local_api_stage)
        else:
            loop.fullscreen.reset()
        with self._state_lock:
            self._latest_state = state
        # alertas/nome-do-piloto: o primeiro nome vem do jogo; sem sessao ou sem nome, fica ""
        # (o carro do jogador some da classificacao por instantes: conectado, vale o ultimo nome lido)
        PHRASE_BOOK.driver_name = player_first_name(state) or (PHRASE_BOOK.driver_name if state.connected else "") or ""
        self._run_stage("sessao", lambda: self._session_stage(loop, state, now))

        if not state.connected:
            self._run_stage("aviso", lambda: self._notice_stage(loop, state.notice))
            self._run_stage("jogo", self._game_stage)
            self._run_stage("espera", lambda: self._standby_stage(loop, now))
            return _READ_RETRY_SEC if loop.read_failures else 0.5

        self._run_stage("auto-fuel", lambda: self._auto_fuel_stage(state))
        if not self._economy_mode:
            self._run_stage("coach", lambda: self._coach_stage(state))
        if (now - loop.last_rules_eval) >= 1.0 / max(0.5, self.rules_hz):
            loop.last_rules_eval = now
            self._run_stage("alertas", lambda: self._rules_stage(state))
        capture_hz = max(1.0, self.capture_hz)
        return 1.0 / (min(30.0, capture_hz) if self._economy_mode else capture_hz)

    def _run_stage(self, name: str, stage: Callable[[], None]) -> None:
        """Isola uma etapa: o erro dela nao derruba a leitura nem as outras etapas."""
        try:
            stage()
        except Exception as exc:
            self._report_background_error(exc, name)

    def _report_background_error(self, exc: Exception, stage: str) -> None:
        try:
            self._warn_background_error(exc, stage)
        except Exception:
            pass  # sem para onde avisar (ex.: saida fechada), a leitura continua

    def _warn_background_error(self, exc: Exception, stage: str) -> None:
        last = traceback.extract_tb(exc.__traceback__)[-1]
        signature = (stage, type(exc).__name__, f"{last.filename}:{last.lineno}")
        now = time.monotonic()
        reported_at = self._background_errors.get(signature)
        if reported_at is not None and now - reported_at < _SAME_ERROR_QUIET_SEC:
            return
        self._background_errors[signature] = now
        if self.on_background_error is not None:
            self.on_background_error(exc, f"Telemetria/{stage}")
        else:
            traceback.print_exception(exc)

    def _notice_stage(self, loop: _TelemetryLoopState, notice: str) -> None:
        """O que impede o jogo aberto de conectar vira aviso de sistema, uma vez enquanto for o mesmo."""
        if notice and notice != loop.last_notice:
            self.add_system_notice("SIMULADOR", notice, audit=False)
        loop.last_notice = notice

    def _local_api_stage(self) -> None:
        reader = getattr(self.telemetry, "local_api", None)
        notice = reader.take_notice() if reader is not None else ""
        if notice:
            self.add_system_notice("LMU", notice, audit=False)

    def _fullscreen_stage(self, loop: _TelemetryLoopState, state: RaceState, now: float) -> None:
        """overlays/aviso-de-tela-cheia-exclusiva: a faixa dura enquanto o modo durar; a voz fala uma vez so."""
        overlays = self._get_overlays_snapshot().values()
        if self._game != LMU or not any(isinstance(o, dict) and o.get("enabled") for o in overlays):
            loop.fullscreen.reset()
            return
        if not loop.fullscreen.update(now, lambda: exe_in_exclusive_fullscreen(LMU_EXE)):
            return
        state.notice = FULLSCREEN_NOTICE
        if loop.fullscreen_told:
            return
        loop.fullscreen_told = self.audio.enqueue_tts(
            text=FULLSCREEN_SPEECH, key="feedback_fullscreen", category="general", cooldown_sec=5.0, one_shot=True
        )
        if loop.fullscreen_told:
            self.add_system_notice("OVERLAYS", f"{FULLSCREEN_NOTICE}. {FULLSCREEN_FIX}.", audit=False)

    def _track_map_stage(self, state: RaceState) -> None:
        self.track_map.ingest_state(state)
        proj = compute_pit_exit_projection(state, self.track_map.get_pit_loss_sec(state.track_name))
        state.pit_exit_projection = proj.to_dict() if proj is not None else None

    def _session_stage(self, loop: _TelemetryLoopState, state: RaceState, now: float) -> None:
        if state.connected and not loop.was_connected:
            loop.was_connected = True
            loop.disconnected_since = None
            loop.standby_unloaded = False
            self._reset_session_memory()
            self._warmup_local_voice_async()
            self.add_system_notice("SIMULADOR", f"Simulador conectado · {state.track_name}", audit=False)
            self._remember_last_game(state)
        elif not state.connected and loop.was_connected:
            loop.was_connected = False
            loop.disconnected_since = now
            loop.standby_unloaded = False
            loop.last_session_key = None
            self._reset_session_memory()
            self.lap_analyzer.reset()
            self.add_system_notice("SIMULADOR", "Simulador encerrado · aguardando a próxima sessão", audit=False)

        if state.connected:
            cur_key = (state.car_name, state.track_name, state.session_type, state.subsession_id)
            previous_key, loop.last_session_key = loop.last_session_key, cur_key
            if previous_key is not None and cur_key != previous_key:
                self._reset_session_memory()

    def _reset_session_memory(self) -> None:
        """Zera o que vale por sessao. Estado novo por sessao entra aqui."""
        self.rules.reset()
        self.auto_fuel.reset()
        self.track_map.reset()
        self.strategist.clear_history()
        self._clear_undo_stack()

    def _auto_fuel_stage(self, state: RaceState) -> None:
        liters = self.auto_fuel.evaluate(state)
        if liters is not None:
            self._keep_on_undo(self.pit.history[-1:])
            self._add_feed("pit", "AUTO-FUEL", f"Combustível automático enviado ao box: {liters:.0f} L.")

    def _coach_stage(self, state: RaceState) -> None:
        callout = self.lap_analyzer.record_frame(state, suppress_callout=self.audio.is_speaking)
        if callout is None or not self.rules.is_rule_enabled("corner_coaching"):
            return
        if not self.rules.speaks(AlertPriority.LOW):
            return  # alertas/nivel-de-falacao: em "pouco" a dica de curva fica calada
        self.audio.enqueue_tts(
            text=callout.message,
            key=f"coach_c{callout.corner_id}_{int(callout.timestamp_sec)}",
            priority=AlertPriority.LOW,
            cooldown_sec=30.0,
            category="coach",
            max_age_sec=2.5,
        )

    def _rules_stage(self, state: RaceState) -> None:
        for ev in self.rules.evaluate(state):
            # interface/direcao-de-prova-so-bandeira-e-penalidade: o resto se ve no feed, quando e falado
            if radio_feed.is_race_control_alert(ev.alert_id):
                self.add_race_control_event(ev.reason)

    def _standby_stage(self, loop: _TelemetryLoopState, now: float) -> None:
        if loop.disconnected_since is None:
            loop.disconnected_since = now
        if self._voice_test_used and not self.mic_test.active and not self.audio.is_speaking:
            # voz/modelos-em-espera: o teste de microfone ou de voz recarregou modelos; a espera conta de novo
            self._voice_test_used = False
            loop.disconnected_since = now
            loop.standby_unloaded = False
        idle_sec = now - loop.disconnected_since
        if not loop.standby_unloaded and idle_sec >= self._standby_unload_sec and not self.audio.is_speaking:
            self._unload_idle_voice_models()
            loop.standby_unloaded = True

    def handle_command(
        self, line: str, turn_metrics: dict[str, Any] | None = None, feed_turn: int | None = None
    ) -> bool:
        """Processa comandos /pit, /chat, /status ou perguntas/comandos livres ao Engenheiro.

        `feed_turn` e o turno que `_add_feed` deu a fala do piloto; a resposta falada leva o mesmo.
        """
        cmd = line.strip()
        if not cmd:
            return True

        low = cmd.lower()
        if low in ("/quit", "/exit", "sair"):
            return False

        if low in ("/help", "ajuda"):
            print(
                "\nComandos disponiveis:\n"
                "  <qualquer frase/comando> -> Ex: 'coloca 30 litros e troca os 4 pneus' ou 'como esta o combustivel?'\n"
                "  /status                  -> Exibe snapshot atual da telemetria\n"
                "  /pit fuel auto|<litros>  -> Ajusta combustivel no box\n"
                "  /pit tires all|left|right|none|lf rf -> Troca de pneus\n"
                "  /pit ws | /pit fr | /pit clear       -> Para-brisa, reparo rapido ou limpar tudo\n"
                "  /chat <1-15>             -> Enviar macro de chat do iRacing\n"
                "  /quit                    -> Encerrar o aplicativo\n"
            )
            return True

        state = self.latest_state

        if low == "/status":
            print("\n" + render_plain(state) + "\n")
            return True

        if not state.connected:
            msg = f"Simulador desconectado. Entre em uma sessão no {game_name(state.game)} para usar o Apex AI."
            print(f"[STANDBY] {msg}")
            self._add_feed("pit", "STANDBY", msg)
            return True

        if self.audio.is_speaking:
            self.audio.interrupt_speech(clear_pending=True)

        is_chat = low.startswith("/chat")
        if (is_chat or low.startswith("/pit")) and self.refuse_box_command(chat=is_chat) is not None:
            return True

        if low.startswith("/pit"):
            self.run_direct_pit_change(lambda: self._handle_pit_command(cmd, state))
            return True

        if low.startswith("/chat"):
            parts = cmd.split()
            if len(parts) == 2 and parts[1].isdigit():
                macro = int(parts[1])
                if 1 <= macro <= 15:
                    rec = self.pit.send_chat_macro(macro)
                    msg = f"Macro de chat {macro} {'enviada' if rec else 'ignorada (cooldown)'}."
                    print(f"[CHAT] {msg}")
                    self._add_feed("pit", "CHAT", msg)
                    return True
            print("Uso: /chat <1-15>")
            return True

        metrics = dict(turn_metrics) if turn_metrics else {}
        input_mode = str(metrics.get("input_mode") or "text")
        speech_end_ts = float(metrics.get("speech_end_ts") or time.monotonic())
        vad_wait_ms = int(metrics.get("vad_wait_ms") or 0)
        stt_ms = int(metrics["stt_ms"]) if metrics.get("stt_ms") is not None else None

        audio_running = self.audio._worker is not None and self.audio._worker.is_alive()
        audit_written = threading.Event()
        resp_holder: list[Any] = []

        def _write_audit(tts_ms: int | None) -> None:
            if audit_written.is_set() or not resp_holder:
                return
            audit_written.set()
            r = resp_holder[0]
            e2e_ms = int(round((time.monotonic() - speech_end_ts) * 1000))
            self._append_radio_audit(
                {
                    "kind": "qa_audit",
                    "question": cmd,
                    "reply": r.text,
                    "source": r.source,
                    "input_mode": input_mode,
                    "latency_ms": r.latency_ms,
                    "vad_wait_ms": vad_wait_ms,
                    "stt_ms": stt_ms,
                    "ai_ms": r.latency_ms,
                    "tts_ms": tts_ms,
                    "total_e2e_ms": e2e_ms,
                    "executed_actions": r.executed_actions,
                    "lap": state.timing.current_lap,
                    "pos": state.player_position,
                    "fuel_l": round(state.fuel.level_l, 2),
                }
            )
            if tts_ms is not None:
                stt_s = f" | STT {stt_ms} ms" if stt_ms is not None else ""
                print(
                    f"[LATENCIA | {input_mode} | VAD {vad_wait_ms} ms{stt_s} | IA {r.latency_ms} ms | TTS {tts_ms} ms | E2E {e2e_ms} ms]",
                    flush=True,
                )

        ready_ready = threading.Event()
        deferred_tts_ms: list[int] = []

        def _on_audio_ready(tts_ms: int) -> None:
            if resp_holder:
                _write_audit(tts_ms)
            else:
                deferred_tts_ms.append(tts_ms)
                ready_ready.set()

        with self._undo_lock:
            self._turn_local.undo_epoch = self._undo_epoch
        self._turn_local.feed_turn = feed_turn
        with self._thinking_lock:
            self._thinking_count += 1
        try:
            resp = self.strategist.ask(cmd, state, speak=True, on_audio_ready=_on_audio_ready if audio_running else None)
        finally:
            del self._turn_local.undo_epoch
            del self._turn_local.feed_turn
            with self._thinking_lock:
                self._thinking_count -= 1
        resp_holder.append(resp)
        print(f"[ENGENHEIRO | {resp.source} | {resp.latency_ms} ms | {resp.context_bytes} B]: {scrub_driver_name(resp.text)}")
        if not audio_running:
            _write_audit(None)
        elif ready_ready.is_set() and deferred_tts_ms:
            _write_audit(deferred_tts_ms[0])
        # O sinal vem da execucao; o texto das acoes muda com o estilo e nao decide a pausa
        if resp.pauses_auto_fuel:
            self.auto_fuel.notify_manual_override()
        if resp.executed_actions:
            summary = ", ".join(resp.executed_actions)
            self._add_feed("pit", f"PIT ({resp.source.upper()})", summary)
        return True

    def _handle_pit_command(self, cmd: str, state: RaceState) -> None:
        parts = cmd.lower().split()
        if len(parts) < 2:
            print("Uso: /pit <fuel|tires|ws|fr|clear> ...")
            return

        sub = parts[1]
        msg = ""
        if sub == "clear":
            self.pit.clear_all()
            self.auto_fuel.notify_manual_override()
            msg = "Todos os serviços de box limpos."
        elif sub == "ws":
            self.pit.tearoff_windshield()
            msg = "Limpeza de para-brisa ativada."
        elif sub == "fr":
            self.pit.fast_repair()
            msg = "Reparo rápido marcado."  # interface/vocabulario-fora-do-react
        elif sub == "fuel":
            if len(parts) < 3 or parts[2] == "auto":
                liters = self.pit.set_fuel_to_finish(state)
                if liters is not None:
                    self.auto_fuel.notify_manual_override()
                msg = (
                    "Tanque já suficiente até o fim — abastecimento desmarcado."
                    if (liters is not None and liters <= 0.0)
                    else (
                        f"Combustível ajustado automaticamente para {liters:.1f} L."
                        if liters is not None
                        else "Ainda sem média por volta para cálculo automático."
                    )
                )
            else:
                try:
                    liters_val = float(parts[2])
                except ValueError:
                    liters_val = float("nan")
                if liters_val != liters_val or liters_val in (float("inf"), float("-inf")):
                    print("Uso: /pit fuel <litros|auto>")
                    return
                self.pit.set_fuel(liters_val)
                self.auto_fuel.notify_manual_override()
                msg = f"Combustível ajustado para {liters_val:.1f} L."
        elif sub == "tires":
            args = parts[2:]
            if not args or args == ["all"]:
                self.pit.change_all_tires()
                msg = "Troca dos 4 pneus ativada."
            elif args == ["left"]:
                self.pit.change_left_tires()
                msg = "Troca dos pneus esquerdos (LF/LR) ativada."
            elif args == ["right"]:
                self.pit.change_right_tires()
                msg = "Troca dos pneus direitos (RF/RR) ativada."
            elif args == ["none"]:
                self.pit.change_tires(lf=False, rf=False, lr=False, rr=False)
                msg = "Troca de pneus desmarcada."
            else:
                wheels = set(args)
                self.pit.change_tires(
                    lf="lf" in wheels,
                    rf="rf" in wheels,
                    lr="lr" in wheels,
                    rr="rr" in wheels,
                )
                sel = ", ".join(sorted(wheels & {"lf", "rf", "lr", "rr"})) or "nenhum"
                msg = f"Troca de pneus configurada: {sel}."
        else:
            print("Subcomando desconhecido. Use: /pit <fuel|tires|ws|fr|clear>")
            return

        print(f"[PIT] {msg}")
        self._add_feed("pit", "PIT", msg)


def _show_fatal_crash_dialog(report) -> None:
    try:
        from PySide6.QtWidgets import QApplication
        from src.ui.desktop.assets import load_app_fonts
        from src.ui.desktop.dialogs import CrashReportDialog

        qt_app = QApplication.instance() or QApplication([])
        load_app_fonts()
        dlg = CrashReportDialog(report)
        dlg.exec()
    except Exception:
        pass


def _resolve_runtime_paths(requested_config: Path | None) -> tuple[Path, Path]:
    if not is_frozen():
        cfg_path = requested_config or Path("config/settings.yaml")
        env_path = Path(".env") if cfg_path == Path("config/settings.yaml") else (cfg_path.parent / ".env")
        ensure_settings_file(cfg_path)
        return cfg_path, env_path

    user_dir = get_user_data_dir()
    cfg_path = requested_config or (user_dir / "config" / "settings.yaml")
    ensure_settings_file(cfg_path)
    env_path = user_dir / ".env"
    return cfg_path, env_path


def _ensure_std_streams() -> None:
    """Em executavel --windowed (PyInstaller), sys.stdout/stderr sao None; redireciona para log gravavel."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        log_dir = get_user_data_dir() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = (log_dir / "apex_ai_runtime.log").open("a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = fh
        if sys.stderr is None:
            sys.stderr = fh
    except Exception:
        devnull = open(os.devnull, "w", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = devnull
        if sys.stderr is None:
            sys.stderr = devnull


_FAULTHANDLER_FH = None


def _enable_native_faulthandler() -> None:
    """Registra stack traces nativos (ex: access violation) em logs/apex_ai_native_crash.log."""
    global _FAULTHANDLER_FH
    try:
        log_dir = get_user_data_dir() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        _FAULTHANDLER_FH = (log_dir / "apex_ai_native_crash.log").open("a", encoding="utf-8", buffering=1)
        faulthandler.enable(file=_FAULTHANDLER_FH, all_threads=True)
    except Exception:
        pass


def main() -> None:
    _ensure_std_streams()
    _enable_native_faulthandler()
    parser = argparse.ArgumentParser(description="Engenheiro de Corrida Hibrido para iRacing e Le Mans Ultimate (App Desktop Nativo)")
    parser.add_argument("--mode", choices=SOURCE_MODES, default=None, help="Fonte de telemetria")
    parser.add_argument("--game", choices=(AUTO, *GAMES), default=None, help="Jogo so desta abertura")
    parser.add_argument("--config", type=Path, default=None, help="Arquivo settings.yaml")
    parser.add_argument("--dry-run-audio", action="store_true", help="Executa sem reproduzir audio no dispositivo")
    parser.add_argument("--no-ui", action="store_true", help="Executa apenas no terminal (sem janela desktop)")
    parser.add_argument("--ui", choices=("auto", "v2", "legacy"), default="auto", help="Motor de interface (v2=React/WebView2, legacy=PySide6)")
    parser.add_argument("--ui-dev", type=str, default=None, help="URL do Vite dev server para desenvolvimento da UI v2")
    parser.add_argument("--no-voice", action="store_true", help="Nao inicia a escuta continua do microfone")
    parser.add_argument("--ask", type=str, default=None, help="Executa uma pergunta/comando unico e encerra")
    parser.add_argument("--overlay-host", type=str, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--parent-pid", type=int, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if is_frozen():
        # Antes de qualquer modo, inclusive o host de overlays: todo processo do .exe prende arquivos de app\.
        hold_app_running_mutex()

    if args.overlay_host:
        from src.ui.overlay_host import run_overlay_host

        run_overlay_host(args.overlay_host, parent_pid=args.parent_pid)
        return

    cfg_path, env_path = _resolve_runtime_paths(args.config)
    load_dotenv(env_path)
    if not is_frozen():
        load_dotenv()

    one_shot = bool(args.ask)
    effective_mode = args.mode or ("real" if is_frozen() else "auto")
    crash_manager = GlobalCrashManager(
        mode=effective_mode,
        log_dir=get_user_data_dir() / "logs" / "crashes",
    )
    crash_manager.install()
    single_instance: SingleInstanceGuard | None = None
    app: RaceEngineerApp | None = None
    failed = False

    try:
        if not one_shot:
            single_instance = SingleInstanceGuard(lock_file=get_user_data_dir() / "apex_ai.instance.json")
            replaced_pids = single_instance.acquire_and_replace_previous(mode=effective_mode)
            if replaced_pids:
                print(f"[INSTANCIA] Instancia anterior do Apex AI encerrada (PIDs: {replaced_pids}).", flush=True)

        store, migration_notice = open_settings_store(cfg_path)
        app = RaceEngineerApp(
            settings=store.view(preferred_game(store.general)),
            store=store,
            config_path=cfg_path,
            env_path=env_path,
            mode=args.mode or ("real" if is_frozen() else None),
            game=args.game,
            dry_run_audio=args.dry_run_audio,
            enable_voice=False if (one_shot or args.no_voice) else None,
        )
        announce_settings_recovery(app)
        if migration_notice:
            app.add_system_notice("CONFIG", migration_notice, audit=False)
        app.on_background_error = lambda exc, context: crash_manager.handle_exception(
            type(exc), exc, exc.__traceback__, context=context
        )

        if not one_shot and not args.no_ui:
            use_v2 = False
            if args.ui == "v2":
                use_v2 = True
            elif args.ui == "auto":
                has_dist = get_resource_path("frontend", "dist", "index.html").is_file()
                if has_dist or args.ui_dev:
                    try:
                        import webview  # noqa: F401
                        use_v2 = True
                    except ImportError:
                        use_v2 = False

            if use_v2:
                from src.ui.desktop_v2 import run_desktop_v2_app

                print("Abrindo Apex AI v2 (React + Edge WebView2)...", flush=True)
                run_desktop_v2_app(
                    app,
                    on_ready=lambda: app.start(enable_hotkeys=True),
                    dev_url=args.ui_dev,
                    crash_manager=crash_manager,
                    single_instance=single_instance,
                )
                return

            try:
                from src.ui.desktop.window import run_desktop_app
            except ModuleNotFoundError as exc:
                print(
                    f"[ERRO] Dependencia nao encontrada ({exc}).\n"
                    "Use o Python do ambiente virtual: .\\.venv\\Scripts\\python.exe -m src.main --mode auto\n"
                    "Ou abra clicando duas vezes em abrir_engenheiro.bat"
                )
                failed = True
                return

            print("Abrindo Painel Secundario do Engenheiro (App Desktop Nativo)...", flush=True)
            run_desktop_app(
                app,
                on_ready=lambda: app.start(enable_hotkeys=True),
                crash_manager=crash_manager,
                single_instance=single_instance,
            )
            return

        app.start(enable_hotkeys=not one_shot)
        time.sleep(0.25)

        if args.ask:
            app.handle_command(args.ask)
            app.audio.wait_until_idle(timeout=20.0)
            return

        voice_info = (
            f"ON (wake: {', '.join(app.voice.wake_words)})"
            if (app.voice and app.voice.is_running)
            else "OFF"
        )
        print(
            "=== Engenheiro de Corrida Hibrido (Terminal) ===\n"
            f"Telemetria: {app.latest_state.source.upper()} | Voz: {type(app.tts).__name__} ({app.tts.voice_name}) | "
            f"Radio FX: {'ON' if app.audio.radio_filter else 'OFF'} | Microfone: {voice_info}\n"
        )
        while True:
            try:
                line = input("Piloto > ")
            except EOFError:
                break
            if not app.handle_command(line):
                break
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        failed = True
        report = crash_manager.handle_exception(type(exc), exc, exc.__traceback__, context="main")
        if report is not None and not args.no_ui and not one_shot:
            _show_fatal_crash_dialog(report)
    finally:
        crash_manager.uninstall()
        if app is not None:
            app.stop()
        if single_instance is not None:
            single_instance.release()
        if failed:
            sys.exit(1)  # no finally: vale tambem para as saidas por return acima


if __name__ == "__main__":
    main()
