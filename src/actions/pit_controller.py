from __future__ import annotations

from collections.abc import Iterable
import ctypes
from dataclasses import dataclass
import logging
import math
import sys
import threading
import time
from typing import Any

from src.actions import spoken
from src.actions.lmu_box import LmuBoxEditor
from src.audio.player import AudioPlayer
from src.telemetry.base import TelemetryClient
from src.telemetry.game import IRACING, LMU, game_profile
from src.telemetry.state import RaceState, compute_fuel_strategy

try:
    import irsdk  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    irsdk = None

logger = logging.getLogger(__name__)


def _is_iracing_foreground() -> bool:
    """Confirma se a janela em foco e o simulador iRacing antes de digitar chat livre."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return False
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return "iracing" in buf.value.lower()
    except Exception:
        return False


def _send_unicode_text_and_enter(text: str) -> bool:
    """Envia texto Unicode e Enter via Win32 SendInput (apenas com iRacing em foco)."""
    if sys.platform != "win32" or not text:
        return False
    try:
        ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

        class _KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", ctypes.c_uint16),
                ("wScan", ctypes.c_uint16),
                ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32),
                ("dwExtraInfo", ULONG_PTR),
            ]

        class _MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", ctypes.c_int32),
                ("dy", ctypes.c_int32),
                ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32),
                ("dwExtraInfo", ULONG_PTR),
            ]

        class _HARDWAREINPUT(ctypes.Structure):
            _fields_ = [
                ("uMsg", ctypes.c_uint32),
                ("wParamL", ctypes.c_uint16),
                ("wParamH", ctypes.c_uint16),
            ]

        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]

        class _INPUT(ctypes.Structure):
            _anonymous_ = ("u",)
            _fields_ = [("type", ctypes.c_uint32), ("u", _INPUT_UNION)]

        INPUT_KEYBOARD = 1
        KEYEVENTF_KEYUP = 0x0002
        KEYEVENTF_UNICODE = 0x0004
        VK_RETURN = 0x0D

        events: list[_INPUT] = []
        for ch in text:
            code = ord(ch)
            ev_down = _INPUT(type=INPUT_KEYBOARD)
            ev_down.ki = _KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)
            ev_up = _INPUT(type=INPUT_KEYBOARD)
            ev_up.ki = _KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)
            events.extend((ev_down, ev_up))

        ret_down = _INPUT(type=INPUT_KEYBOARD)
        ret_down.ki = _KEYBDINPUT(VK_RETURN, 0, 0, 0, 0)
        ret_up = _INPUT(type=INPUT_KEYBOARD)
        ret_up.ki = _KEYBDINPUT(VK_RETURN, 0, KEYEVENTF_KEYUP, 0, 0)
        events.extend((ret_down, ret_up))

        arr = (_INPUT * len(events))(*events)
        sent = ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT))
        return sent == len(events)
    except Exception:
        return False


@dataclass(frozen=True, slots=True)
class PitCommandRecord:
    timestamp_sec: float
    command_type: str  # "pit" | "chat_macro"
    action: str
    value: int
    sent_to_sim: bool


_PLAN_FLAGS = {"lf": 0x01, "rf": 0x02, "lr": 0x04, "rr": 0x08, "fuel": 0x10, "ws": 0x20, "fr": 0x40}


def plan_after_commands(
    flags: int, fuel_l: float, tire_compound: int | None, records: Iterable[PitCommandRecord]
) -> tuple[int, float, int | None]:
    """Plano de box que resulta de aplicar os comandos enviados sobre um plano anterior."""
    for rec in records:
        if rec.command_type != "pit":
            continue
        if rec.action == "clear":
            flags, fuel_l = 0, 0.0
        elif rec.action == "clear_tires":
            flags &= ~0x0F
        elif rec.action.startswith("clear_"):
            flags &= ~_PLAN_FLAGS[rec.action.removeprefix("clear_")]
        elif rec.action == "tc":
            tire_compound = rec.value
        else:
            flags |= _PLAN_FLAGS[rec.action]
            if rec.action == "fuel":
                fuel_l = float(rec.value)
    return flags, fuel_l, tire_compound


class CommandsNotSupported(RuntimeError):
    """O jogo ativo nao aceita comando do app; o texto e a recusa pronta para falar."""


class PitController:
    """Controlador de comandos oficiais de box e chat via irsdk_BroadcastMsg.

    Utiliza exclusivamente PitCommand e ChatCommand da SDK oficial do iRacing.
    No modo mock (ou desconectado), registra todos os comandos em historico para teste seguro.
    """

    def __init__(
        self,
        telemetry_client: TelemetryClient,
        audio_player: AudioPlayer | None = None,
        chat_cooldown_sec: float = 3.0,
        announce_confirmations: bool = True,
    ) -> None:
        self._client = telemetry_client
        self._audio = audio_player
        self._chat_cooldown_sec = max(0.5, chat_cooldown_sec)
        self._announce_confirmations = announce_confirmations
        self._last_chat_time: float = 0.0
        self._lock = threading.Lock()
        self._history: list[PitCommandRecord] = []

    @property
    def history(self) -> list[PitCommandRecord]:
        with self._lock:
            return list(self._history)

    def _get_live_sdk(self) -> Any | None:
        return self._client.raw_sdk if self._client.is_connected else None

    def refusal(self, *, chat: bool = False) -> str | None:
        """box/lmu-recusa-com-fala: o que dizer quando o jogo ativo nao aceita comando de box (ou de chat)."""
        profile = game_profile(getattr(self._client, "game", IRACING))
        if ("pit.chat" if chat else "pit.commands") in profile.capabilities:
            return None
        if chat:
            return spoken.LMU_NO_CHAT
        return spoken.LMU_ASK_DIRECT if self.menu_editor is not None else spoken.LMU_NO_BOX

    @property
    def menu_editor(self) -> LmuBoxEditor | None:
        """box/lmu-altera-o-menu: quem altera o menu do LMU, com as duas chaves ligadas. So o pedido direto do piloto o usa."""
        if getattr(self._client, "game", IRACING) != LMU:
            return None
        api = getattr(self._client, "local_api", None)  # no simulado nao ha
        return LmuBoxEditor(api) if api is not None and api.can_change else None

    def _require_support(self, *, chat: bool = False) -> None:
        """Ultima porta: nenhum caminho registra como enviado o que o jogo nao recebe."""
        refusal = self.refusal(chat=chat)
        if refusal is not None:
            raise CommandsNotSupported(refusal)

    def set_client(self, client: TelemetryClient) -> None:
        """Passa a comandar outro leitor, depois de uma troca de jogo."""
        with self._lock:
            self._client = client

    def _send_pit_command(self, mode_name: str, value: int = 0) -> PitCommandRecord:
        self._require_support()
        with self._lock:
            sdk = self._get_live_sdk()
            sent = False
            if sdk is not None and irsdk is not None:
                mode = getattr(irsdk.PitCommandMode, mode_name)
                sdk.pit_command(mode, int(value))
                sent = True
            else:
                if hasattr(self._client, "apply_mock_pit_command"):
                    self._client.apply_mock_pit_command(mode_name, int(value))
                logger.info("[MOCK PIT] pit_command(%s, %d)", mode_name, value)

            rec = PitCommandRecord(
                timestamp_sec=time.time(),
                command_type="pit",
                action=mode_name,
                value=int(value),
                sent_to_sim=sent,
            )
            self._history.append(rec)
            return rec

    def _announce(self, alert_id: str, announce: bool | None = None, fields: dict[str, str] | None = None) -> None:
        should = self._announce_confirmations if announce is None else bool(announce)
        if should and self._audio is not None:
            self._audio.enqueue_alert(alert_id, fields=fields)

    def clear_all(self, *, announce: bool | None = None) -> PitCommandRecord:
        """Limpa todas as selecoes de servico de box (combustivel, pneus, WS, FR)."""
        rec = self._send_pit_command("clear", 0)
        self._announce("pit_cleared", announce=announce)
        return rec

    def clear_tires(self) -> PitCommandRecord:
        """Desmarca todas as trocas de pneus."""
        return self._send_pit_command("clear_tires", 0)

    def clear_fuel(self) -> PitCommandRecord:
        """Desmarca o reabastecimento."""
        return self._send_pit_command("clear_fuel", 0)

    def set_fuel(self, liters: float, *, announce: bool | None = None, say_liters: bool = False) -> PitCommandRecord:
        """Define a quantidade de combustivel a abastecer em litros (inteiro).

        Com `say_liters` (Auto-Fuel), o aviso diz os litros marcados, ou que nao precisa abastecer.

        Valor que nao e numero finito (NaN, infinito, texto) e recusado: nada e enviado e o registro volta
        com `command_type="refused"`, fora do historico.
        """
        if isinstance(liters, bool) or not isinstance(liters, (int, float)) or not math.isfinite(liters):
            logger.warning("Combustivel invalido recusado: %r", liters)
            return PitCommandRecord(timestamp_sec=time.time(), command_type="refused", action="fuel", value=0, sent_to_sim=False)
        clamped = max(0, min(200, int(math.ceil(liters))))
        if clamped == 0:
            rec = self.clear_fuel()
        else:
            rec = self._send_pit_command("fuel", clamped)
        if not say_liters:
            self._announce("pit_confirmed", announce=announce)
        elif clamped == 0:
            self._announce("auto_fuel_none", announce=announce)
        else:
            self._announce("auto_fuel_set", announce=announce, fields={"litros": spoken.qty(clamped, "litro", "litros")})
        return rec

    def calculate_fuel_to_finish(
        self,
        state: RaceState,
        extra_laps_margin: float = 0.8,
    ) -> float | None:
        """Calcula litros necessarios para terminar a corrida com margem de seguranca."""
        return compute_fuel_strategy(state, extra_laps_margin=extra_laps_margin)["fuel_to_add_l"]

    def set_fuel_to_finish(self, state: RaceState, extra_laps_margin: float = 0.8) -> float | None:
        """Calcula e envia automaticamente o abastecimento necessario ate o fim da corrida."""
        liters = self.calculate_fuel_to_finish(state, extra_laps_margin=extra_laps_margin)
        if liters is None:
            return None
        self.set_fuel(liters)
        return liters

    def change_tires(
        self,
        *,
        lf: bool = False,
        rf: bool = False,
        lr: bool = False,
        rr: bool = False,
        clear_first: bool = True,
        pressure_kpa: dict[str, int] | None = None,
    ) -> list[PitCommandRecord]:
        """Seleciona troca de pneus individual ou completa (LF, RF, LR, RR).

        pressao em kPa e opcional (0 mantem a pressao atual configurada no carro).
        """
        records: list[PitCommandRecord] = []
        if clear_first:
            records.append(self.clear_tires())

        pressures = pressure_kpa or {}
        selected = [("lf", lf), ("rf", rf), ("lr", lr), ("rr", rr)]
        for wheel, enabled in selected:
            if enabled:
                val = max(0, int(pressures.get(wheel, 0)))
                records.append(self._send_pit_command(wheel, val))

        if any(enabled for _, enabled in selected):
            self._announce("pit_confirmed")
        else:
            self._announce("pit_cleared")
        return records

    def change_all_tires(self, pressure_kpa: dict[str, int] | None = None) -> list[PitCommandRecord]:
        return self.change_tires(lf=True, rf=True, lr=True, rr=True, clear_first=True, pressure_kpa=pressure_kpa)

    def change_left_tires(self) -> list[PitCommandRecord]:
        return self.change_tires(lf=True, lr=True, clear_first=True)

    def change_right_tires(self) -> list[PitCommandRecord]:
        return self.change_tires(rf=True, rr=True, clear_first=True)

    def set_tire_compound(self, compound: str | int) -> PitCommandRecord:
        """Seleciona o composto de pneu no box via irsdk_PitCommand_TC (0=Dry/Slick, 1=Wet/Chuva)."""
        if isinstance(compound, int):
            idx = max(0, min(5, compound))
        else:
            key = str(compound).strip().lower()
            compound_map = {
                "dry": 0,
                "seco": 0,
                "slick": 0,
                "soft": 0,
                "wet": 1,
                "chuva": 1,
                "rain": 1,
                "medium": 1,
                "hard": 2,
            }
            idx = compound_map.get(key, 0)
        rec = self._send_pit_command("tc", idx)
        self._announce("pit_confirmed")
        return rec

    def tearoff_windshield(self) -> PitCommandRecord:
        """Ativa limpeza do para-brisa (tearoff)."""
        rec = self._send_pit_command("ws", 0)
        self._announce("pit_confirmed")
        return rec

    def clear_windshield(self) -> PitCommandRecord:
        """Desmarca a limpeza do para-brisa."""
        return self._send_pit_command("clear_ws", 0)

    def clear_fast_repair(self) -> PitCommandRecord:
        """Desmarca o reparo rapido."""
        return self._send_pit_command("clear_fr", 0)

    def fast_repair(self) -> PitCommandRecord:
        """Ativa reparo rapido (Fast Repair), se disponivel na sessao."""
        rec = self._send_pit_command("fr", 0)
        self._announce("pit_confirmed")
        return rec

    def restore_service_plan(
        self,
        flags: int,
        fuel_l: float,
        tire_compound: int | None = None,
        *,
        announce: bool = False,
    ) -> list[PitCommandRecord]:
        """Restaura um plano completo de servicos de box (usado pelo comando reverter)."""
        records: list[PitCommandRecord] = []
        prev_announce = self._announce_confirmations
        self._announce_confirmations = bool(announce)
        try:
            records.append(self.clear_all(announce=False))
            if (flags & 0x10) and fuel_l > 0:
                records.append(self.set_fuel(fuel_l, announce=False))
            if tire_compound is not None:
                records.append(self.set_tire_compound(int(tire_compound)))
            lf = bool(flags & 0x01)
            rf = bool(flags & 0x02)
            lr = bool(flags & 0x04)
            rr = bool(flags & 0x08)
            if lf or rf or lr or rr:
                records.extend(self.change_tires(lf=lf, rf=rf, lr=lr, rr=rr, clear_first=False))
            if flags & 0x20:
                records.append(self.tearoff_windshield())
            if flags & 0x40:
                records.append(self.fast_repair())
        finally:
            self._announce_confirmations = prev_announce
        return records

    def send_chat_macro(self, macro_index: int) -> PitCommandRecord | None:
        """Dispara uma macro de chat pre-configurada no iRacing (1 a 15) com protecao anti-spam."""
        if not 1 <= macro_index <= 15:
            raise ValueError("macro_index deve estar entre 1 e 15.")
        self._require_support(chat=True)

        now = time.monotonic()
        with self._lock:
            if (now - self._last_chat_time) < self._chat_cooldown_sec:
                return None
            self._last_chat_time = now

            sdk = self._get_live_sdk()
            sent = False
            if sdk is not None and irsdk is not None:
                sdk.chat_command_macro(int(macro_index))
                sent = True
            else:
                logger.info("[MOCK CHAT] chat_command_macro(%d)", macro_index)

            rec = PitCommandRecord(
                timestamp_sec=time.time(),
                command_type="chat_macro",
                action=f"macro_{macro_index}",
                value=int(macro_index),
                sent_to_sim=sent,
            )
            self._history.append(rec)
            return rec

    def send_chat_text(self, message: str) -> PitCommandRecord | None:
        """Envia mensagem de texto livre no chat do iRacing (sanitizada e segura contra foco externo)."""
        self._require_support(chat=True)
        raw = str(message or "")
        cleaned = "".join(ch if ch.isprintable() and ch not in "\r\n\t" else " " for ch in raw)
        cleaned = " ".join(cleaned.split())[:80].strip()
        if not cleaned:
            return None

        now = time.monotonic()
        with self._lock:
            if (now - self._last_chat_time) < self._chat_cooldown_sec:
                return None
            self._last_chat_time = now

            sdk = self._get_live_sdk()
            sent = False
            if sdk is not None and irsdk is not None:
                if _is_iracing_foreground():
                    try:
                        sdk.chat_command(irsdk.ChatCommandMode.begin_chat)
                        time.sleep(0.06)
                        sent = _send_unicode_text_and_enter(cleaned)
                    except Exception as exc:
                        logger.warning("Falha ao enviar chat livre via SDK/SendInput: %s", exc)
                        sent = False
                else:
                    logger.info("[CHAT BLOQUEADO] Janela iRacing fora de foco; texto ignorado: %s", cleaned)
            else:
                logger.info("[MOCK CHAT TEXT] %s", cleaned)

            rec = PitCommandRecord(
                timestamp_sec=time.time(),
                command_type="chat_text",
                action=cleaned,
                value=0,
                sent_to_sim=sent,
            )
            self._history.append(rec)
            return rec
