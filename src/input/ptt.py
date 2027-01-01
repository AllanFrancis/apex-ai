from __future__ import annotations

from collections.abc import Callable, Iterable
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import logging
import re
import sys
import threading
import time
from typing import Any

try:
    from pynput import keyboard as pynput_kb
except ImportError:  # pragma: no cover
    pynput_kb = None

logger = logging.getLogger(__name__)

_JOY_RETURNALL = 0x000000FF
_JOYCAPS_HASPOV = 0x0010
_MAX_JOYSTICKS = 16
_MAX_XINPUT = 4

_POV_LABELS = {
    "up": "D-Pad ↑",
    "right": "D-Pad →",
    "down": "D-Pad ↓",
    "left": "D-Pad ←",
}

_XINPUT_BUTTON_MASKS: tuple[tuple[str, int, str], ...] = (
    ("dpad_up", 0x0001, "D-Pad ↑"),
    ("dpad_down", 0x0002, "D-Pad ↓"),
    ("dpad_left", 0x0004, "D-Pad ←"),
    ("dpad_right", 0x0008, "D-Pad →"),
    ("start", 0x0010, "Start"),
    ("back", 0x0020, "Back"),
    ("lsb", 0x0040, "LSB"),
    ("rsb", 0x0080, "RSB"),
    ("lb", 0x0100, "LB"),
    ("rb", 0x0200, "RB"),
    ("a", 0x1000, "A"),
    ("b", 0x2000, "B"),
    ("x", 0x4000, "X"),
    ("y", 0x8000, "Y"),
)
_XINPUT_BY_NAME: dict[str, tuple[int, str]] = {name: (mask, label) for name, mask, label in _XINPUT_BUTTON_MASKS}

_WM_INPUT = 0x00FF
_WM_CLOSE = 0x0010
_WM_DESTROY = 0x0002
_WM_QUIT = 0x0012
_RIM_TYPEHID = 2
_RID_INPUT = 0x10000003
_RIDI_PREPARSEDDATA = 0x20000005
_RIDI_DEVICENAME = 0x20000007
_RIDI_DEVICEINFO = 0x2000000B
_RIDEV_INPUTSINK = 0x00000100
# Chegada e remocao de dispositivo. Valores do winuser.h, conferidos na documentacao da Microsoft:
# learn.microsoft.com/windows/win32/api/winuser/ns-winuser-rawinputdevice (RIDEV_DEVNOTIFY) e
# learn.microsoft.com/windows/win32/inputdev/wm-input-device-change (wParam GIDC_*, lParam = HANDLE do dispositivo).
_RIDEV_DEVNOTIFY = 0x00002000
_RAW_INPUT_FLAGS = _RIDEV_INPUTSINK | _RIDEV_DEVNOTIFY
_WM_INPUT_DEVICE_CHANGE = 0x00FE
_GIDC_ARRIVAL = 1
_GIDC_REMOVAL = 2
_HANDLE_MASK = (1 << (8 * ctypes.sizeof(ctypes.c_void_p))) - 1
_HIDP_INPUT = 0
_HID_PAGE_GENERIC_DESKTOP = 0x01
_HID_PAGE_BUTTON = 0x09
_HID_USAGE_HATSWITCH = 0x39
_HID_GAME_USAGES = (0x04, 0x05, 0x08)  # Joystick, Gamepad, Multi-axis / Wheel
_HWND_MESSAGE = wintypes.HWND(-3)
_GENERIC_INVALID_HANDLE = wintypes.HANDLE(-1).value

_KNOWN_VENDORS: dict[str, str] = {
    "046d": "Logitech",
    "044f": "Thrustmaster",
    "0eb7": "Fanatec",
    "346e": "Moza",
    "3670": "Simagic",
    "16d0": "Simucube",
    "045e": "Xbox/Microsoft",
    "1209": "DIY/HID",
    "2341": "Arduino",
    "1dd2": "Leo Bodnar",
    "1038": "SteelSeries",
}


class _JOYINFOEX(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("dwXpos", wintypes.DWORD),
        ("dwYpos", wintypes.DWORD),
        ("dwZpos", wintypes.DWORD),
        ("dwRpos", wintypes.DWORD),
        ("dwUpos", wintypes.DWORD),
        ("dwVpos", wintypes.DWORD),
        ("dwButtons", wintypes.DWORD),
        ("dwButtonNumber", wintypes.DWORD),
        ("dwPOV", wintypes.DWORD),
        ("dwReserved1", wintypes.DWORD),
        ("dwReserved2", wintypes.DWORD),
    ]


class _JOYCAPSW(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("wMid", wintypes.WORD),
        ("wPid", wintypes.WORD),
        ("szPname", wintypes.WCHAR * 32),
        ("wXmin", wintypes.UINT),
        ("wXmax", wintypes.UINT),
        ("wYmin", wintypes.UINT),
        ("wYmax", wintypes.UINT),
        ("wZmin", wintypes.UINT),
        ("wZmax", wintypes.UINT),
        ("wNumButtons", wintypes.UINT),
        ("wPeriodMin", wintypes.UINT),
        ("wPeriodMax", wintypes.UINT),
        ("wRmin", wintypes.UINT),
        ("wRmax", wintypes.UINT),
        ("wUmin", wintypes.UINT),
        ("wUmax", wintypes.UINT),
        ("wVmin", wintypes.UINT),
        ("wVmax", wintypes.UINT),
        ("wCaps", wintypes.UINT),
        ("wMaxAxes", wintypes.UINT),
        ("wNumAxes", wintypes.UINT),
        ("wMaxButtons", wintypes.UINT),
        ("szRegKey", wintypes.WCHAR * 32),
        ("szOEMVxD", wintypes.WCHAR * 260),
    ]


class _XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", wintypes.DWORD),
        ("Gamepad", _XINPUT_GAMEPAD),
    ]


class _RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wintypes.HANDLE), ("dwType", wintypes.DWORD)]


class _RID_DEVICE_INFO_MOUSE(ctypes.Structure):
    _fields_ = [
        ("dwId", wintypes.DWORD),
        ("dwNumberOfButtons", wintypes.DWORD),
        ("dwSampleRate", wintypes.DWORD),
        ("fHasHorizontalWheel", wintypes.BOOL),
    ]


class _RID_DEVICE_INFO_KEYBOARD(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSubType", wintypes.DWORD),
        ("dwKeyboardMode", wintypes.DWORD),
        ("dwNumberOfFunctionKeys", wintypes.DWORD),
        ("dwNumberOfIndicators", wintypes.DWORD),
        ("dwNumberOfKeysTotal", wintypes.DWORD),
    ]


class _RID_DEVICE_INFO_HID(ctypes.Structure):
    _fields_ = [
        ("dwVendorId", wintypes.DWORD),
        ("dwProductId", wintypes.DWORD),
        ("dwVersionNumber", wintypes.DWORD),
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
    ]


class _RID_DEVICE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("mouse", _RID_DEVICE_INFO_MOUSE),
        ("keyboard", _RID_DEVICE_INFO_KEYBOARD),
        ("hid", _RID_DEVICE_INFO_HID),
    ]


class _HIDP_RANGE(ctypes.Structure):
    _fields_ = [
        ("UsageMin", wintypes.USHORT),
        ("UsageMax", wintypes.USHORT),
        ("StringMin", wintypes.USHORT),
        ("StringMax", wintypes.USHORT),
        ("DesignatorMin", wintypes.USHORT),
        ("DesignatorMax", wintypes.USHORT),
        ("DataIndexMin", wintypes.USHORT),
        ("DataIndexMax", wintypes.USHORT),
    ]


class _HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wintypes.USHORT),
        ("ReportID", ctypes.c_ubyte),
        ("IsAlias", ctypes.c_ubyte),
        ("BitField", wintypes.USHORT),
        ("LinkCollection", wintypes.USHORT),
        ("LinkUsage", wintypes.USHORT),
        ("LinkUsagePage", wintypes.USHORT),
        ("IsRange", ctypes.c_ubyte),
        ("IsStringRange", ctypes.c_ubyte),
        ("IsDesignatorRange", ctypes.c_ubyte),
        ("IsAbsolute", ctypes.c_ubyte),
        ("HasNull", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte),
        ("BitSize", wintypes.USHORT),
        ("ReportCount", wintypes.USHORT),
        ("Reserved2", wintypes.USHORT * 5),
        ("UnitsExp", wintypes.ULONG),
        ("Units", wintypes.ULONG),
        ("LogicalMin", ctypes.c_long),
        ("LogicalMax", ctypes.c_long),
        ("PhysicalMin", ctypes.c_long),
        ("PhysicalMax", ctypes.c_long),
        ("Range", _HIDP_RANGE),
    ]


class _RID_DEVICE_INFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("u", _RID_DEVICE_INFO_UNION),
    ]


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSize", wintypes.DWORD),
        ("hDevice", wintypes.HANDLE),
        ("wParam", wintypes.WPARAM),
    ]


class _RAWHID_HEADER(ctypes.Structure):
    _fields_ = [
        ("dwSizeHid", wintypes.DWORD),
        ("dwCount", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class PttInput:
    """Um botao ou tecla individual dentro de um atalho/combo Push-to-Talk."""

    kind: str  # 'joy_btn' | 'joy_pov' | 'xinput_btn' | 'hid_btn' | 'hid_pov' | 'key'
    device_id: int | str  # joy_id (0..15), xinput slot (0..3), 'vid:pid' para HID, 0 para teclado
    code: int | str  # btn 1..128, direcao pov, nome xinput ou nome da tecla

    def to_token(self) -> str:
        if self.kind == "joy_btn":
            return f"joy:{self.device_id}:btn:{self.code}"
        if self.kind == "joy_pov":
            return f"joy:{self.device_id}:pov:{self.code}"
        if self.kind == "xinput_btn":
            return f"xinput:{self.device_id}:btn:{self.code}"
        if self.kind == "hid_btn":
            return f"hid:{self.device_id}:btn:{self.code}"
        if self.kind == "hid_pov":
            return f"hid:{self.device_id}:pov:{self.code}"
        return f"key:{self.code}"


def _get_winmm():
    if sys.platform != "win32":
        return None
    try:
        return ctypes.windll.winmm
    except Exception:
        return None


def _get_xinput():
    if sys.platform != "win32":
        return None
    for dll_name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
        try:
            return ctypes.windll.LoadLibrary(dll_name)
        except Exception:
            continue
    return None


def _read_xinput_state(xinput, slot: int) -> int | None:
    if xinput is None or not (0 <= slot < _MAX_XINPUT):
        return None
    st = _XINPUT_STATE()
    try:
        if xinput.XInputGetState(int(slot), ctypes.byref(st)) == 0:
            return int(st.Gamepad.wButtons)
    except Exception:
        return None
    return None


def _decode_pov_direction(pov: int) -> str | None:
    if pov >= 36000 or pov == 0xFFFF:
        return None
    if pov <= 2250 or pov >= 33750:
        return "up"
    if 6750 <= pov <= 11250:
        return "right"
    if 15750 <= pov <= 20250:
        return "down"
    if 24750 <= pov <= 29250:
        return "left"
    return None


def _read_joy_caps(winmm, joy_id: int) -> tuple[str, int, bool] | None:
    try:
        caps = _JOYCAPSW()
        if winmm.joyGetDevCapsW(int(joy_id), ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            name = str(caps.szPname or f"Volante #{joy_id + 1}").strip()
            num_btns = int(caps.wNumButtons or 0)
            has_pov = bool(int(caps.wCaps or 0) & _JOYCAPS_HASPOV)
            return name, num_btns, has_pov
    except Exception:
        pass
    return None


def _read_joy_state(winmm, joy_id: int) -> tuple[int, str | None] | None:
    info = _JOYINFOEX()
    info.dwSize = ctypes.sizeof(_JOYINFOEX)
    info.dwFlags = _JOY_RETURNALL
    if winmm.joyGetPosEx(int(joy_id), ctypes.byref(info)) == 0:
        return int(info.dwButtons), _decode_pov_direction(int(info.dwPOV))
    return None


def _decode_hid_hat_direction(val: int, log_min: int, log_max: int) -> str | None:
    if val < log_min or val > log_max:
        return None
    span = log_max - log_min + 1
    pos = val - log_min
    if span == 8:
        return {0: "up", 2: "right", 4: "down", 6: "left"}.get(pos)
    if span == 4:
        return {0: "up", 1: "right", 2: "down", 3: "left"}.get(pos)
    return None


def _format_hid_vendor(dev_key: str) -> str:
    vid = dev_key.split(":", 1)[0].lower()
    return _KNOWN_VENDORS.get(vid, "HID")


def _merge_hid_button_reads(reads: Iterable[frozenset[int] | None]) -> frozenset[int] | None:
    """Junta os botoes dos relatorios de um lote; None quando nenhum deles pode ser lido."""
    ok = [r for r in reads if r is not None]
    return frozenset().union(*ok) if ok else None


class _RawHidReader:
    """Escuta botoes e D-Pad (Hat Switch) de qualquer volante/button-box HID via Windows Raw Input."""

    def __init__(
        self,
        on_change: Callable[[str, frozenset[int]], None] | None = None,
        on_pov_change: Callable[[str, str | None], None] | None = None,
    ) -> None:
        self._on_change = on_change
        self._on_pov_change = on_pov_change
        self._stop_event = threading.Event()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._hwnd: int | None = None
        self._lock = threading.Lock()
        self._pressed: dict[str, frozenset[int]] = {}
        self._povs: dict[str, str | None] = {}
        # voz/ptt-hid-estado-por-dispositivo: o estado e de cada hDevice; _pressed e _povs publicam a uniao por vid:pid
        self._by_handle: dict[int, tuple[str, frozenset[int]]] = {}
        self._pov_by_handle: dict[int, tuple[str, str | None]] = {}
        self._dev_cache: dict[int, tuple[str, ctypes.Array[ctypes.c_char] | None, tuple[int, int] | None]] = {}
        self._available = False

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def get_pressed(self, dev_key: str) -> frozenset[int]:
        with self._lock:
            return self._pressed.get(dev_key, frozenset())

    def get_all_pressed(self) -> dict[str, frozenset[int]]:
        with self._lock:
            return dict(self._pressed)

    def get_all_povs(self) -> dict[str, str | None]:
        with self._lock:
            return dict(self._povs)

    def _set_buttons(self, dev_key: str, btns: frozenset[int] | None, hdev: int = 0) -> bool:
        """Grava os botoes lidos de um hDevice e avisa se a uniao mudou; leitura que falhou (None) nao muda nada."""
        if btns is None:
            return False
        with self._lock:
            self._by_handle[hdev & _HANDLE_MASK] = (dev_key, btns)
            changed, merged = self._publish_buttons_locked(dev_key)
        if changed:
            self._notify_buttons(dev_key, merged)
        return changed

    def _set_pov(self, dev_key: str, pov_dir: str | None, hdev: int = 0) -> bool:
        """Grava a direcao do D-Pad de um hDevice e avisa se a direcao publicada mudou."""
        with self._lock:
            self._pov_by_handle[hdev & _HANDLE_MASK] = (dev_key, pov_dir)
            changed, merged = self._publish_pov_locked(dev_key, pov_dir)
        if changed:
            self._notify_pov(dev_key, merged)
        return changed

    def _publish_buttons_locked(self, dev_key: str) -> tuple[bool, frozenset[int]]:
        merged = frozenset().union(*(btns for key, btns in self._by_handle.values() if key == dev_key))
        if self._pressed.get(dev_key) == merged:
            return False, merged
        self._pressed[dev_key] = merged
        return True, merged

    def _publish_pov_locked(self, dev_key: str, prefer: str | None = None) -> tuple[bool, str | None]:
        """Vale a direcao de quem acabou de mexer; sem ela, a de qualquer hDevice do mesmo vid:pid."""
        merged = prefer
        if merged is None:
            merged = next((p for key, p in self._pov_by_handle.values() if key == dev_key and p is not None), None)
        if self._povs.get(dev_key) == merged:
            return False, merged
        self._povs[dev_key] = merged
        return True, merged

    def _notify_buttons(self, dev_key: str, btns: frozenset[int]) -> None:
        if self._on_change is not None:
            try:
                self._on_change(dev_key, btns)
            except Exception:
                pass

    def _notify_pov(self, dev_key: str, pov_dir: str | None) -> None:
        if self._on_pov_change is not None:
            try:
                self._on_pov_change(dev_key, pov_dir)
            except Exception:
                pass

    def _handle_device_change(self, wparam: int, lparam: int) -> None:
        """WM_INPUT_DEVICE_CHANGE: wParam diz se chegou ou saiu, lParam e o hDevice."""
        hdev = int(lparam) & _HANDLE_MASK
        self._dev_cache.pop(hdev, None)  # o handle pode voltar para outro aparelho: os dados dele sao relidos
        if int(wparam) == _GIDC_REMOVAL:
            self._forget_device(hdev)

    def _forget_device(self, hdev: int) -> None:
        """voz/ptt-hid-dispositivo-removido: quem saiu com o botao apertado nao manda mais o relatorio de soltura."""
        btn_changed = pov_changed = False
        btns: frozenset[int] = frozenset()
        pov_dir: str | None = None
        with self._lock:
            btn_entry = self._by_handle.pop(hdev, None)
            pov_entry = self._pov_by_handle.pop(hdev, None)
            if btn_entry is not None:
                btn_changed, btns = self._publish_buttons_locked(btn_entry[0])
            if pov_entry is not None:
                pov_changed, pov_dir = self._publish_pov_locked(pov_entry[0])
        if btn_entry is not None and btn_changed:
            self._notify_buttons(btn_entry[0], btns)
        if pov_entry is not None and pov_changed:
            self._notify_pov(pov_entry[0], pov_dir)

    def start(self) -> bool:
        if sys.platform != "win32":
            return False
        if self.is_running:
            return self._available
        self._stop_event.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="PTTRawHID", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.5)
        return self._available

    def stop(self) -> None:
        self._stop_event.set()
        hwnd = self._hwnd
        if hwnd and sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                user32.PostMessageW(wintypes.HWND(hwnd), _WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        self._hwnd = None

    def _run(self) -> None:
        try:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            hid = ctypes.windll.hid
        except Exception:
            self._available = False
            self._ready.set()
            return

        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class _WNDCLASSW(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.PostQuitMessage.argtypes = [ctypes.c_int]
        user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
        user32.RegisterClassW.restype = wintypes.ATOM
        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.GetRawInputData.argtypes = [
            wintypes.HANDLE,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.UINT),
            wintypes.UINT,
        ]
        user32.GetRawInputData.restype = wintypes.UINT
        user32.GetRawInputDeviceInfoW.argtypes = [
            wintypes.HANDLE,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.UINT),
        ]
        user32.GetRawInputDeviceInfoW.restype = wintypes.UINT
        user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
        user32.RegisterRawInputDevices.restype = wintypes.BOOL
        hid.HidP_GetUsages.argtypes = [
            ctypes.c_int,
            wintypes.USHORT,
            wintypes.USHORT,
            ctypes.POINTER(wintypes.USHORT),
            ctypes.POINTER(wintypes.ULONG),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.ULONG,
        ]
        hid.HidP_GetUsages.restype = ctypes.c_long
        hid.HidP_GetSpecificValueCaps.argtypes = [
            ctypes.c_int,
            wintypes.USHORT,
            wintypes.USHORT,
            wintypes.USHORT,
            ctypes.POINTER(_HIDP_VALUE_CAPS),
            ctypes.POINTER(wintypes.USHORT),
            ctypes.c_void_p,
        ]
        hid.HidP_GetSpecificValueCaps.restype = ctypes.c_long
        hid.HidP_GetUsageValue.argtypes = [
            ctypes.c_int,
            wintypes.USHORT,
            wintypes.USHORT,
            wintypes.USHORT,
            ctypes.POINTER(wintypes.ULONG),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.ULONG,
        ]
        hid.HidP_GetUsageValue.restype = ctypes.c_long

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = f"ApexRawHidPtt_{id(self)}_{threading.get_ident()}"

        dev_cache = self._dev_cache

        def _get_device_meta(
            hdev: int,
        ) -> tuple[str, ctypes.Array[ctypes.c_char] | None, tuple[int, int] | None] | None:
            if hdev in dev_cache:
                return dev_cache[hdev]
            info = _RID_DEVICE_INFO()
            info.cbSize = ctypes.sizeof(_RID_DEVICE_INFO)
            sz = wintypes.UINT(ctypes.sizeof(_RID_DEVICE_INFO))
            rc = user32.GetRawInputDeviceInfoW(wintypes.HANDLE(hdev), _RIDI_DEVICEINFO, ctypes.byref(info), ctypes.byref(sz))
            if rc == 0xFFFFFFFF or info.dwType != _RIM_TYPEHID:
                return None
            if info.u.hid.usUsagePage != _HID_PAGE_GENERIC_DESKTOP or info.u.hid.usUsage not in _HID_GAME_USAGES:
                return None
            dev_key = f"{int(info.u.hid.dwVendorId) & 0xFFFF:04x}:{int(info.u.hid.dwProductId) & 0xFFFF:04x}"

            psz = wintypes.UINT(0)
            user32.GetRawInputDeviceInfoW(wintypes.HANDLE(hdev), _RIDI_PREPARSEDDATA, None, ctypes.byref(psz))
            preparsed = None
            hat_range: tuple[int, int] | None = None
            if psz.value > 0:
                buf = ctypes.create_string_buffer(psz.value)
                rc2 = user32.GetRawInputDeviceInfoW(wintypes.HANDLE(hdev), _RIDI_PREPARSEDDATA, buf, ctypes.byref(psz))
                if rc2 != 0xFFFFFFFF:
                    preparsed = buf
                    vc_len = wintypes.USHORT(4)
                    vcs = (_HIDP_VALUE_CAPS * 4)()
                    vc_st = hid.HidP_GetSpecificValueCaps(
                        _HIDP_INPUT,
                        _HID_PAGE_GENERIC_DESKTOP,
                        0,
                        _HID_USAGE_HATSWITCH,
                        vcs,
                        ctypes.byref(vc_len),
                        preparsed,
                    )
                    if (vc_st & 0xFFFFFFFF) == 0x00110000 and vc_len.value > 0:
                        hat_range = (int(vcs[0].LogicalMin), int(vcs[0].LogicalMax))
            meta = (dev_key, preparsed, hat_range)
            dev_cache[hdev] = meta
            return meta

        def _handle_raw_input(lparam: int) -> None:
            sz = wintypes.UINT(0)
            hdr_size = ctypes.sizeof(_RAWINPUTHEADER)
            user32.GetRawInputData(wintypes.HANDLE(lparam), _RID_INPUT, None, ctypes.byref(sz), hdr_size)
            if sz.value < hdr_size:
                return
            raw_buf = ctypes.create_string_buffer(sz.value)
            got = user32.GetRawInputData(wintypes.HANDLE(lparam), _RID_INPUT, raw_buf, ctypes.byref(sz), hdr_size)
            if got == 0xFFFFFFFF or got < hdr_size:
                return
            hdr = _RAWINPUTHEADER.from_buffer(raw_buf, 0)
            if hdr.dwType != _RIM_TYPEHID or not hdr.hDevice:
                return
            hdev = int(hdr.hDevice) & _HANDLE_MASK
            meta = _get_device_meta(hdev)
            if meta is None or meta[1] is None:
                return
            dev_key, preparsed, hat_range = meta
            raw_hid_off = hdr_size
            if raw_hid_off + ctypes.sizeof(_RAWHID_HEADER) > got:
                return
            rh = _RAWHID_HEADER.from_buffer(raw_buf, raw_hid_off)
            if rh.dwSizeHid == 0 or rh.dwCount == 0:
                return
            rep_off = raw_hid_off + ctypes.sizeof(_RAWHID_HEADER)
            total_rep_bytes = rh.dwSizeHid * rh.dwCount
            if rep_off + total_rep_bytes > got:
                return

            btn_reads: list[frozenset[int] | None] = []
            pov_dir: str | None = None
            has_pov_sample = False
            usages = (wintypes.USHORT * 128)()
            base_addr = ctypes.addressof(raw_buf)
            for idx in range(min(int(rh.dwCount), 4)):
                usage_len = wintypes.ULONG(128)
                rep_ptr = ctypes.c_void_p(base_addr + rep_off + idx * int(rh.dwSizeHid))
                status = hid.HidP_GetUsages(
                    _HIDP_INPUT,
                    _HID_PAGE_BUTTON,
                    0,
                    usages,
                    ctypes.byref(usage_len),
                    preparsed,
                    rep_ptr,
                    int(rh.dwSizeHid),
                )
                if (status & 0xFFFFFFFF) == 0x00110000:  # HIDP_STATUS_SUCCESS
                    found = (int(usages[u_i]) for u_i in range(int(usage_len.value)))
                    btn_reads.append(frozenset(b for b in found if 1 <= b <= 128))
                else:
                    btn_reads.append(None)  # ex.: relatorio de outro report ID, sem botoes
                if hat_range is not None:
                    hat_val = wintypes.ULONG(0)
                    hat_st = hid.HidP_GetUsageValue(
                        _HIDP_INPUT,
                        _HID_PAGE_GENERIC_DESKTOP,
                        0,
                        _HID_USAGE_HATSWITCH,
                        ctypes.byref(hat_val),
                        preparsed,
                        rep_ptr,
                        int(rh.dwSizeHid),
                    )
                    if (hat_st & 0xFFFFFFFF) == 0x00110000:
                        has_pov_sample = True
                        pov_dir = _decode_hid_hat_direction(int(hat_val.value), hat_range[0], hat_range[1])

            self._set_buttons(dev_key, _merge_hid_button_reads(btn_reads), hdev)
            if has_pov_sample:
                self._set_pov(dev_key, pov_dir, hdev)

        def _wndproc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == _WM_INPUT:
                try:
                    _handle_raw_input(lparam)
                except Exception:
                    pass
                return 0
            if msg == _WM_INPUT_DEVICE_CHANGE:
                try:
                    self._handle_device_change(wparam, lparam)
                except Exception:
                    pass
                return 0
            if msg == _WM_CLOSE:
                user32.DestroyWindow(wintypes.HWND(hwnd))
                return 0
            if msg == _WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return int(user32.DefWindowProcW(wintypes.HWND(hwnd), msg, wparam, lparam))

        wndproc_cb = WNDPROC(_wndproc)
        wc = _WNDCLASSW()
        wc.lpfnWndProc = wndproc_cb
        wc.hInstance = hinstance
        wc.lpszClassName = class_name
        atom = user32.RegisterClassW(ctypes.byref(wc))
        if not atom:
            self._available = False
            self._ready.set()
            return

        hwnd = user32.CreateWindowExW(
            0, class_name, class_name, 0, 0, 0, 0, 0, _HWND_MESSAGE, None, hinstance, None
        )
        if not hwnd:
            user32.UnregisterClassW(class_name, hinstance)
            self._available = False
            self._ready.set()
            return

        self._hwnd = int(hwnd)
        rids = (_RAWINPUTDEVICE * len(_HID_GAME_USAGES))()
        for i, usage in enumerate(_HID_GAME_USAGES):
            rids[i].usUsagePage = _HID_PAGE_GENERIC_DESKTOP
            rids[i].usUsage = usage
            rids[i].dwFlags = _RAW_INPUT_FLAGS
            rids[i].hwndTarget = hwnd

        ok = bool(user32.RegisterRawInputDevices(rids, len(_HID_GAME_USAGES), ctypes.sizeof(_RAWINPUTDEVICE)))
        if not ok:
            # Sem o aviso de remocao ainda ha Push-to-Talk; o limite de 12 s cobre o botao que ficar preso.
            for i in range(len(_HID_GAME_USAGES)):
                rids[i].dwFlags = _RIDEV_INPUTSINK
            ok = bool(user32.RegisterRawInputDevices(rids, len(_HID_GAME_USAGES), ctypes.sizeof(_RAWINPUTDEVICE)))
        self._available = ok
        self._ready.set()
        if not ok:
            user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(class_name, hinstance)
            self._hwnd = None
            return

        msg = wintypes.MSG()
        while not self._stop_event.is_set():
            res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if res <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        try:
            user32.UnregisterClassW(class_name, hinstance)
        except Exception:
            pass
        self._hwnd = None


def list_ptt_controllers() -> list[dict[str, Any]]:
    """Lista volantes/controles detectados via XInput, WinMM e Raw Input HID no Windows."""
    if sys.platform != "win32":
        return []
    found: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    xinput = _get_xinput()
    if xinput is not None:
        for slot in range(_MAX_XINPUT):
            if _read_xinput_state(xinput, slot) is not None:
                key = f"xinput:{slot}"
                seen_keys.add(key)
                found.append(
                    {
                        "id": key,
                        "backend": "XInput",
                        "name": f"Controle/Volante Xbox #{slot + 1}",
                        "buttons": 14,
                    }
                )

    winmm = _get_winmm()
    if winmm is not None:
        try:
            num = min(_MAX_JOYSTICKS, int(winmm.joyGetNumDevs()))
            for jid in range(num):
                if _read_joy_state(winmm, jid) is None:
                    continue
                caps = _read_joy_caps(winmm, jid)
                if caps is None:
                    continue
                name, num_btns, has_pov = caps
                if num_btns <= 0 and not has_pov:
                    continue
                key = f"winmm:{jid}"
                seen_keys.add(key)
                found.append(
                    {
                        "id": key,
                        "backend": "WinMM",
                        "name": name,
                        "buttons": num_btns,
                    }
                )
        except Exception:
            pass

    try:
        user32 = ctypes.windll.user32
        hid = ctypes.windll.hid
        kernel32 = ctypes.windll.kernel32
        user32.GetRawInputDeviceList.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
        user32.GetRawInputDeviceList.restype = wintypes.UINT
        user32.GetRawInputDeviceInfoW.argtypes = [
            wintypes.HANDLE,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.UINT),
        ]
        user32.GetRawInputDeviceInfoW.restype = wintypes.UINT
        hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
        hid.HidD_GetProductString.restype = wintypes.BOOLEAN
        hid.HidP_MaxUsageListLength.argtypes = [ctypes.c_int, wintypes.USHORT, ctypes.c_void_p]
        hid.HidP_MaxUsageListLength.restype = wintypes.ULONG
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        n = wintypes.UINT(0)
        user32.GetRawInputDeviceList(None, ctypes.byref(n), ctypes.sizeof(_RAWINPUTDEVICELIST))
        if n.value > 0:
            arr = (_RAWINPUTDEVICELIST * n.value)()
            user32.GetRawInputDeviceList(arr, ctypes.byref(n), ctypes.sizeof(_RAWINPUTDEVICELIST))
            for d in arr:
                if d.dwType != _RIM_TYPEHID:
                    continue
                info = _RID_DEVICE_INFO()
                info.cbSize = ctypes.sizeof(_RID_DEVICE_INFO)
                sz = wintypes.UINT(ctypes.sizeof(_RID_DEVICE_INFO))
                rc = user32.GetRawInputDeviceInfoW(d.hDevice, _RIDI_DEVICEINFO, ctypes.byref(info), ctypes.byref(sz))
                if rc == 0xFFFFFFFF:
                    continue
                if info.u.hid.usUsagePage != _HID_PAGE_GENERIC_DESKTOP or info.u.hid.usUsage not in _HID_GAME_USAGES:
                    continue
                vid = int(info.u.hid.dwVendorId) & 0xFFFF
                pid = int(info.u.hid.dwProductId) & 0xFFFF
                key = f"hid:{vid:04x}:{pid:04x}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                vendor = _KNOWN_VENDORS.get(f"{vid:04x}", "Dispositivo HID")
                disp_name = f"{vendor} ({vid:04X}:{pid:04X})"
                nsz = wintypes.UINT(0)
                user32.GetRawInputDeviceInfoW(d.hDevice, _RIDI_DEVICENAME, None, ctypes.byref(nsz))
                if nsz.value > 0:
                    nbuf = ctypes.create_unicode_buffer(nsz.value + 1)
                    if user32.GetRawInputDeviceInfoW(d.hDevice, _RIDI_DEVICENAME, nbuf, ctypes.byref(nsz)) != 0xFFFFFFFF:
                        fh = kernel32.CreateFileW(nbuf.value, 0, 3, None, 3, 0, None)
                        if fh and fh != _GENERIC_INVALID_HANDLE and fh != -1:
                            try:
                                pbuf = ctypes.create_unicode_buffer(128)
                                if hid.HidD_GetProductString(fh, pbuf, ctypes.sizeof(pbuf)):
                                    prod = pbuf.value.strip()
                                    if prod:
                                        disp_name = prod
                            finally:
                                kernel32.CloseHandle(fh)

                btn_count = 0
                psz = wintypes.UINT(0)
                user32.GetRawInputDeviceInfoW(d.hDevice, _RIDI_PREPARSEDDATA, None, ctypes.byref(psz))
                if psz.value > 0:
                    pp = ctypes.create_string_buffer(psz.value)
                    if user32.GetRawInputDeviceInfoW(d.hDevice, _RIDI_PREPARSEDDATA, pp, ctypes.byref(psz)) != 0xFFFFFFFF:
                        btn_count = int(hid.HidP_MaxUsageListLength(_HIDP_INPUT, _HID_PAGE_BUTTON, pp))

                found.append(
                    {
                        "id": key,
                        "backend": "HID",
                        "name": disp_name,
                        "buttons": btn_count,
                    }
                )
    except Exception:
        pass

    return found


def _normalize_pynput_key(key) -> str | None:
    name = getattr(key, "name", None)
    if name:
        return str(name).lower()
    vk = getattr(key, "vk", None)
    if isinstance(vk, int):
        if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
            return chr(vk).lower()
    if hasattr(key, "char") and key.char:
        ch = key.char.lower()
        if ch.isprintable() and not ch.isspace():
            return ch
    if vk is not None:
        return f"vk_{vk}"
    return None


def _is_hex4(val: str) -> bool:
    if len(val) != 4:
        return False
    try:
        int(val, 16)
        return True
    except ValueError:
        return False


def _parse_single_token(token: str) -> PttInput | None:
    raw = token.strip().lower()
    if not raw:
        return None
    if raw.startswith("joy:"):
        parts = raw.split(":")
        if len(parts) == 4 and parts[2] == "btn":
            try:
                jid = int(parts[1])
                btn = int(parts[3])
                if 0 <= jid < _MAX_JOYSTICKS and 1 <= btn <= 32:
                    return PttInput("joy_btn", jid, btn)
            except ValueError:
                return None
        if len(parts) == 4 and parts[2] == "pov":
            try:
                jid = int(parts[1])
                direction = parts[3]
                if 0 <= jid < _MAX_JOYSTICKS and direction in _POV_LABELS:
                    return PttInput("joy_pov", jid, direction)
            except ValueError:
                return None
        return None
    if raw.startswith("xinput:"):
        parts = raw.split(":")
        if len(parts) == 4 and parts[2] == "btn":
            try:
                slot = int(parts[1])
                bname = parts[3]
                if 0 <= slot < _MAX_XINPUT and bname in _XINPUT_BY_NAME:
                    return PttInput("xinput_btn", slot, bname)
            except ValueError:
                return None
        return None
    if raw.startswith("hid:"):
        parts = raw.split(":")
        if len(parts) == 5 and parts[3] == "btn":
            vid, pid = parts[1], parts[2]
            if _is_hex4(vid) and _is_hex4(pid):
                try:
                    btn = int(parts[4])
                    if 1 <= btn <= 128:
                        return PttInput("hid_btn", f"{vid}:{pid}", btn)
                except ValueError:
                    return None
        if len(parts) == 5 and parts[3] == "pov":
            vid, pid, direction = parts[1], parts[2], parts[4]
            if _is_hex4(vid) and _is_hex4(pid) and direction in _POV_LABELS:
                return PttInput("hid_pov", f"{vid}:{pid}", direction)
        return None
    if raw.startswith("key:"):
        kname = raw[4:].strip()
        return PttInput("key", 0, kname) if kname else None
    return PttInput("key", 0, raw)


def parse_ptt_combo(binding: str | None) -> tuple[PttInput, ...]:
    """Interpreta atalho unico ou combinado separado por '+' (ex: 'xinput:0:btn:rsb+xinput:0:btn:a')."""
    raw = (binding or "").strip()
    if not raw:
        return ()
    tokens: list[PttInput] = []
    seen: set[PttInput] = set()
    for part in re.split(r"(?<!key:)\+", raw):  # em "key:+" o sinal e a propria tecla
        parsed = _parse_single_token(part)
        if parsed is None:
            return ()
        if parsed not in seen:
            seen.add(parsed)
            tokens.append(parsed)
    return tuple(tokens)


def parse_ptt_binding(binding: str | None) -> tuple[str, int | str, int]:
    """Compatibilidade para atalhos simples; combos e novos backends retornam ('combo', binding, count)."""
    combo = parse_ptt_combo(binding)
    if not combo:
        return "none", "", 0
    if len(combo) == 1:
        item = combo[0]
        if item.kind == "joy_btn":
            return "joy", int(item.device_id), int(item.code)
        if item.kind == "key":
            return "key", str(item.code), 0
    return "combo", "+".join(item.to_token() for item in combo), len(combo)


def _format_part_short(item: PttInput, include_device: bool) -> str:
    if item.kind == "joy_btn":
        if include_device:
            return f"Volante #{int(item.device_id) + 1} B{item.code}"
        return f"Botão {item.code}"
    if item.kind == "joy_pov":
        label = _POV_LABELS.get(str(item.code), str(item.code).upper())
        if include_device:
            return f"Volante #{int(item.device_id) + 1} {label}"
        return label
    if item.kind == "xinput_btn":
        label = _XINPUT_BY_NAME.get(str(item.code), (0, str(item.code).upper()))[1]
        if include_device:
            return f"Volante Xbox #{int(item.device_id) + 1} {label}"
        return label
    if item.kind == "hid_btn":
        vendor = _format_hid_vendor(str(item.device_id))
        if include_device:
            return f"Volante {vendor} B{item.code}"
        return f"Botão {item.code}"
    if item.kind == "hid_pov":
        vendor = _format_hid_vendor(str(item.device_id))
        label = _POV_LABELS.get(str(item.code), str(item.code).upper())
        if include_device:
            return f"Volante {vendor} {label}"
        return label
    pretty = str(item.code).replace("_", " ").upper()
    return f"Tecla {pretty}" if include_device else pretty


def format_ptt_binding(binding: str | None) -> str:
    combo = parse_ptt_combo(binding)
    if not combo:
        return "Nenhum botão configurado"

    if len(combo) == 1:
        item = combo[0]
        if item.kind == "joy_btn":
            return f"Volante #{int(item.device_id) + 1} · Botão {item.code}"
        if item.kind == "joy_pov":
            return f"Volante #{int(item.device_id) + 1} · {_POV_LABELS[str(item.code)]}"
        if item.kind == "xinput_btn":
            label = _XINPUT_BY_NAME[str(item.code)][1]
            return f"Volante Xbox #{int(item.device_id) + 1} · {label}"
        if item.kind == "hid_btn":
            vendor = _format_hid_vendor(str(item.device_id))
            prefix = f"Volante {vendor}" if vendor != "HID" else "Volante HID"
            return f"{prefix} · Botão {item.code}"
        if item.kind == "hid_pov":
            vendor = _format_hid_vendor(str(item.device_id))
            prefix = f"Volante {vendor}" if vendor != "HID" else "Volante HID"
            return f"{prefix} · {_POV_LABELS[str(item.code)]}"
        return f"Tecla {str(item.code).replace('_', ' ').upper()}"

    if all(item.kind in ("joy_btn", "joy_pov") for item in combo):
        devices = {item.device_id for item in combo}
        if len(devices) == 1:
            dev_id = int(next(iter(devices)))
            parts = " + ".join(_format_part_short(item, include_device=False) for item in combo)
            return f"Volante #{dev_id + 1} · {parts}"

    if all(item.kind == "xinput_btn" for item in combo):
        devices = {item.device_id for item in combo}
        if len(devices) == 1:
            dev_id = int(next(iter(devices)))
            parts = " + ".join(_format_part_short(item, include_device=False) for item in combo)
            return f"Volante Xbox #{dev_id + 1} · {parts}"

    if all(item.kind in ("hid_btn", "hid_pov") for item in combo):
        devices = {item.device_id for item in combo}
        if len(devices) == 1:
            dev_key = str(next(iter(devices)))
            vendor = _format_hid_vendor(dev_key)
            prefix = f"Volante {vendor}" if vendor != "HID" else "Volante HID"
            parts = " + ".join(_format_part_short(item, include_device=False) for item in combo)
            return f"{prefix} · {parts}"

    if all(item.kind == "key" for item in combo):
        parts = " + ".join(_format_part_short(item, include_device=False) for item in combo)
        return f"Teclas {parts}"

    return " + ".join(_format_part_short(item, include_device=True) for item in combo)


def _select_deduped_capture(captured: list[PttInput]) -> list[PttInput]:
    """Evita duplicar um mesmo aperto fisico entre XInput, WinMM e Raw Input HID."""
    has_xinput = any(i.kind == "xinput_btn" for i in captured)
    has_joy = any(i.kind in ("joy_btn", "joy_pov") for i in captured)
    has_joy_pov = any(i.kind == "joy_pov" for i in captured)
    result: list[PttInput] = []
    for item in captured:
        if item.kind == "hid_btn":
            if has_xinput:
                continue
            if has_joy and int(item.code) <= 32:
                continue
        elif item.kind == "hid_pov":
            if has_xinput or has_joy_pov:
                continue
        elif item.kind in ("joy_btn", "joy_pov") and has_xinput:
            continue
        result.append(item)
    return result


def capture_next_ptt_binding(
    timeout_sec: float = 10.0,
    on_progress: Callable[[str], None] | None = None,
) -> str | None:
    """Captura 1 botao ou combinacao simultanea (ex: RSB + A) no volante (XInput/WinMM/HID) ou teclado."""
    lock = threading.Lock()
    captured: list[PttInput] = []
    kb_held: set[str] = set()
    cancelled = False
    last_reported = ""
    done = threading.Event()

    def _notify_progress() -> None:
        nonlocal last_reported
        if on_progress is None:
            return
        with lock:
            deduped = _select_deduped_capture(captured)
            token = "+".join(item.to_token() for item in deduped)
            if not token or token == last_reported:
                return
            last_reported = token
        try:
            on_progress(token)
        except Exception:
            pass

    def _register_input(item: PttInput) -> None:
        added = False
        with lock:
            if item not in captured:
                captured.append(item)
                added = True
        if added:
            _notify_progress()

    def _on_key_press(key) -> bool | None:
        nonlocal cancelled
        kname = _normalize_pynput_key(key)
        if not kname:
            return None
        if kname == "esc":
            with lock:
                cancelled = True
            done.set()
            return False
        with lock:
            kb_held.add(kname)
        _register_input(PttInput("key", 0, kname))
        return None

    def _on_key_release(key) -> None:
        kname = _normalize_pynput_key(key)
        if not kname:
            return
        with lock:
            kb_held.discard(kname)

    kb_listener = None
    if pynput_kb is not None:
        try:
            kb_listener = pynput_kb.Listener(on_press=_on_key_press, on_release=_on_key_release)
            kb_listener.start()
        except Exception as exc:
            logger.warning("Nao foi possivel escutar teclado na captura PTT: %s", exc)

    winmm = _get_winmm()
    joy_baseline: dict[int, tuple[int, str | None]] = {}
    joy_has_pov: dict[int, bool] = {}

    xinput = _get_xinput()
    xi_baseline: dict[int, int] = {}

    hid_reader = _RawHidReader()
    hid_started = hid_reader.start()
    hid_baseline: dict[str, frozenset[int]] = hid_reader.get_all_pressed() if hid_started else {}
    hid_pov_baseline: dict[str, str | None] = (
        hid_reader.get_all_povs() if (hid_started and hasattr(hid_reader, "get_all_povs")) else {}
    )

    def _poll_device_discovery() -> None:
        if winmm is not None:
            try:
                num = min(_MAX_JOYSTICKS, int(winmm.joyGetNumDevs()))
            except Exception:
                num = 0
            for jid in range(num):
                if jid in joy_baseline:
                    continue
                st = _read_joy_state(winmm, jid)
                if st is None:
                    continue
                caps = _read_joy_caps(winmm, jid)
                if caps is not None and caps[1] <= 0 and not caps[2]:
                    continue
                joy_has_pov[jid] = True if caps is None else caps[2]
                joy_baseline[jid] = (st[0], st[1] if joy_has_pov[jid] else None)
        if xinput is not None:
            for slot in range(_MAX_XINPUT):
                if slot in xi_baseline:
                    continue
                mask = _read_xinput_state(xinput, slot)
                if mask is not None:
                    xi_baseline[slot] = mask

    _poll_device_discovery()

    deadline = time.monotonic() + max(1.5, timeout_sec)
    first_release_at: float | None = None
    last_discovery = time.monotonic()
    try:
        while not done.is_set() and time.monotonic() < deadline:
            if time.monotonic() - last_discovery >= 0.45:
                _poll_device_discovery()
                last_discovery = time.monotonic()

            joy_now: dict[int, tuple[int, str | None]] = {}
            if winmm is not None and joy_baseline:
                for jid, (base_mask, base_pov) in list(joy_baseline.items()):
                    cur = _read_joy_state(winmm, jid)
                    if cur is None:
                        continue
                    cur_mask, raw_pov = cur
                    cur_pov = raw_pov if joy_has_pov.get(jid, True) else None
                    joy_now[jid] = (cur_mask, cur_pov)
                    newly_pressed = cur_mask & ~base_mask
                    if newly_pressed:
                        for bit_idx in range(32):
                            if newly_pressed & (1 << bit_idx):
                                _register_input(PttInput("joy_btn", jid, bit_idx + 1))
                    if cur_pov is not None and cur_pov != base_pov:
                        _register_input(PttInput("joy_pov", jid, cur_pov))

            xi_now: dict[int, int] = {}
            if xinput is not None and xi_baseline:
                for slot, base_mask in list(xi_baseline.items()):
                    cur_mask = _read_xinput_state(xinput, slot)
                    if cur_mask is None:
                        continue
                    xi_now[slot] = cur_mask
                    newly_pressed = cur_mask & ~base_mask
                    if newly_pressed:
                        for bname, bmask, _lbl in _XINPUT_BUTTON_MASKS:
                            if newly_pressed & bmask:
                                _register_input(PttInput("xinput_btn", slot, bname))

            hid_now = hid_reader.get_all_pressed() if hid_started else {}
            hid_pov_now = (
                hid_reader.get_all_povs() if (hid_started and hasattr(hid_reader, "get_all_povs")) else {}
            )
            if hid_started:
                for dev_key, cur_btns in hid_now.items():
                    base_btns = hid_baseline.get(dev_key, frozenset())
                    for btn_num in sorted(cur_btns - base_btns):
                        _register_input(PttInput("hid_btn", dev_key, btn_num))
                for dev_key, cur_pov in hid_pov_now.items():
                    base_pov = hid_pov_baseline.get(dev_key)
                    if cur_pov is not None and cur_pov != base_pov:
                        _register_input(PttInput("hid_pov", dev_key, cur_pov))

            with lock:
                if cancelled:
                    return None
                if captured:
                    still_down = 0
                    for item in captured:
                        if item.kind == "key":
                            if str(item.code) in kb_held:
                                still_down += 1
                        elif item.kind == "joy_btn":
                            cur_mask = joy_now.get(int(item.device_id), (0, None))[0]
                            if cur_mask & (1 << (int(item.code) - 1)):
                                still_down += 1
                        elif item.kind == "joy_pov":
                            cur_pov = joy_now.get(int(item.device_id), (0, None))[1]
                            if cur_pov == item.code:
                                still_down += 1
                        elif item.kind == "xinput_btn":
                            cur_mask = xi_now.get(int(item.device_id), 0)
                            bmask = _XINPUT_BY_NAME.get(str(item.code), (0, ""))[0]
                            if cur_mask & bmask:
                                still_down += 1
                        elif item.kind == "hid_btn":
                            if int(item.code) in hid_now.get(str(item.device_id), frozenset()):
                                still_down += 1
                        elif item.kind == "hid_pov":
                            if hid_pov_now.get(str(item.device_id)) == item.code:
                                still_down += 1

                    if still_down == 0:
                        done.set()
                        break
                    if still_down < len(captured):
                        if first_release_at is None:
                            first_release_at = time.monotonic()
                        elif time.monotonic() - first_release_at >= 2.0:
                            done.set()
                            break
                    else:
                        first_release_at = None

            time.sleep(0.015)
    finally:
        if hid_started:
            hid_reader.stop()
        if kb_listener is not None:
            try:
                kb_listener.stop()
            except Exception:
                pass

    with lock:
        if cancelled or not captured:
            return None
        deduped = _select_deduped_capture(captured)
        return "+".join(item.to_token() for item in deduped) if deduped else None


def capture_ptt_binding_paused(
    monitor: Any,
    timeout_sec: float = 10.0,
    on_progress: Callable[[str], None] | None = None,
) -> str | None:
    """voz/captura-pausa-o-monitor: captura um atalho com o monitor parado e o religa ao terminar.

    O Windows entrega o Raw Input de uma classe de dispositivo a uma so janela por processo, a do ultimo
    RegisterRawInputDevices (learn.microsoft.com/windows/win32/api/winuser/nf-winuser-registerrawinputdevices):
    o leitor da captura tira os botoes HID do leitor do monitor, que so volta a recebe-los ao se registrar de novo.
    """
    was_running = bool(monitor is not None and monitor.is_running)
    if was_running:
        monitor.stop()
    try:
        return capture_next_ptt_binding(timeout_sec=timeout_sec, on_progress=on_progress)
    finally:
        if was_running and not monitor.is_running and monitor.binding:
            monitor.start()


class PushToTalkMonitor:
    """Monitora botao unico ou combo Push-to-Talk via WinMM, XInput, Raw Input HID e/ou teclado."""

    def __init__(
        self,
        binding: str | None = None,
        on_press: Callable[[], None] | None = None,
        on_release: Callable[[], None] | None = None,
    ) -> None:
        self._binding: str | None = binding
        self._on_press = on_press
        self._on_release = on_release
        self._stop_event = threading.Event()
        self._joy_thread: threading.Thread | None = None
        self._xi_thread: threading.Thread | None = None
        self._hid_reader: _RawHidReader | None = None
        self._kb_listener = None
        self._required: frozenset[PttInput] = frozenset()
        self._active: set[PttInput] = set()
        self._is_held = False
        self._lock = threading.Lock()
        # voz/atalho-combinado: cada origem (teclado, WinMM, XInput, HID) chama de uma thread; este lock poe em fila
        # o calculo do estado junto com o aviso, e e reentrante porque o aviso pode parar o proprio monitor.
        self._dispatch_lock = threading.RLock()

    @property
    def binding(self) -> str | None:
        return self._binding

    @property
    def is_held(self) -> bool:
        return self._is_held

    @property
    def is_running(self) -> bool:
        return (
            (self._joy_thread is not None and self._joy_thread.is_alive())
            or (self._xi_thread is not None and self._xi_thread.is_alive())
            or (self._hid_reader is not None and self._hid_reader.is_running)
            or (self._kb_listener is not None)
        )

    def set_binding(self, binding: str | None) -> None:
        was_running = self.is_running
        if was_running:
            self.stop()
        self._binding = (binding or "").strip() or None
        if was_running and self._binding:
            self.start()

    def start(self) -> bool:
        self.stop()
        combo = parse_ptt_combo(self._binding)
        if not combo:
            return False

        self._stop_event.clear()
        with self._lock:
            self._required = frozenset(combo)
            self._active.clear()
            self._is_held = False

        joy_items = tuple(item for item in combo if item.kind in ("joy_btn", "joy_pov"))
        xi_items = tuple(item for item in combo if item.kind == "xinput_btn")
        hid_items = tuple(item for item in combo if item.kind in ("hid_btn", "hid_pov"))
        key_items = {str(item.code): item for item in combo if item.kind == "key"}

        started_any = False

        if joy_items:
            winmm = _get_winmm()
            if winmm is None:
                logger.warning("Push-to-Talk via volante (WinMM) disponivel apenas no Windows.")
                return False
            self._joy_thread = threading.Thread(
                target=self._poll_joysticks,
                args=(winmm, joy_items),
                name="PTTJoystick",
                daemon=True,
            )
            self._joy_thread.start()
            started_any = True

        if xi_items:
            xinput = _get_xinput()
            if xinput is None:
                logger.warning("Push-to-Talk via XInput indisponivel neste sistema.")
                self.stop()
                return False
            self._xi_thread = threading.Thread(
                target=self._poll_xinput,
                args=(xinput, xi_items),
                name="PTTXInput",
                daemon=True,
            )
            self._xi_thread.start()
            started_any = True

        if hid_items:
            hid_btn_by_dev: dict[str, list[PttInput]] = {}
            hid_pov_by_dev: dict[str, list[PttInput]] = {}
            for item in hid_items:
                if item.kind == "hid_btn":
                    hid_btn_by_dev.setdefault(str(item.device_id), []).append(item)
                else:
                    hid_pov_by_dev.setdefault(str(item.device_id), []).append(item)

            def _on_hid_change(dev_key: str, btns: frozenset[int]) -> None:
                targets = hid_btn_by_dev.get(dev_key)
                if not targets:
                    return
                updates = [(it, int(it.code) in btns) for it in targets]
                self._apply_batch_states(updates)

            def _on_hid_pov_change(dev_key: str, pov_dir: str | None) -> None:
                targets = hid_pov_by_dev.get(dev_key)
                if not targets:
                    return
                updates = [(it, pov_dir == it.code) for it in targets]
                self._apply_batch_states(updates)

            reader = (
                _RawHidReader(on_change=_on_hid_change, on_pov_change=_on_hid_pov_change)
                if hid_pov_by_dev
                else _RawHidReader(on_change=_on_hid_change)
            )
            if not reader.start():
                logger.warning("Push-to-Talk via Raw Input HID indisponivel neste sistema.")
                self.stop()
                return False
            self._hid_reader = reader
            started_any = True

        if key_items:
            if pynput_kb is None:
                logger.warning("Pacote pynput indisponivel para Push-to-Talk via teclado.")
                self.stop()
                return False

            # Shift solto antes muda o nome da tecla ("+" vira "="); o codigo fisico nao muda.
            held_by_vk: dict[int, PttInput] = {}

            def _press(key) -> None:
                kname = _normalize_pynput_key(key)
                item = key_items.get(kname or "")
                if item is not None:
                    if (vk := getattr(key, "vk", None)) is not None:
                        held_by_vk[vk] = item
                    self._set_input_state(item, True)

            def _release(key) -> None:
                kname = _normalize_pynput_key(key)
                item = held_by_vk.pop(getattr(key, "vk", None), None) or key_items.get(kname or "")
                if item is not None:
                    self._set_input_state(item, False)

            try:
                self._kb_listener = pynput_kb.Listener(on_press=_press, on_release=_release)
                self._kb_listener.start()
                started_any = True
            except Exception as exc:
                logger.warning("Erro ao iniciar listener PTT de teclado: %s", exc)
                self._kb_listener = None
                self.stop()
                return False

        return started_any

    def stop(self) -> None:
        self._stop_event.set()
        if self._kb_listener is not None:
            try:
                self._kb_listener.stop()
            except Exception:
                pass
            self._kb_listener = None
        if self._hid_reader is not None:
            self._hid_reader.stop()
            self._hid_reader = None
        if self._joy_thread is not None:
            self._joy_thread.join(timeout=1.0)
            self._joy_thread = None
        if self._xi_thread is not None:
            self._xi_thread.join(timeout=1.0)
            self._xi_thread = None
        with self._lock:
            self._active.clear()
        self._trigger_state(False)

    def _poll_joysticks(self, winmm, joy_items: tuple[PttInput, ...]) -> None:
        joy_ids = sorted({int(item.device_id) for item in joy_items})
        while not self._stop_event.is_set():
            states = {jid: _read_joy_state(winmm, jid) for jid in joy_ids}
            updates: list[tuple[PttInput, bool]] = []
            for item in joy_items:
                st = states.get(int(item.device_id))
                if st is None:
                    pressed = False
                elif item.kind == "joy_btn":
                    pressed = bool(st[0] & (1 << (int(item.code) - 1)))
                else:
                    pressed = st[1] == item.code
                updates.append((item, pressed))
            self._apply_batch_states(updates)
            time.sleep(0.015)

    def _poll_xinput(self, xinput, xi_items: tuple[PttInput, ...]) -> None:
        slots = sorted({int(item.device_id) for item in xi_items})
        while not self._stop_event.is_set():
            states = {slot: _read_xinput_state(xinput, slot) for slot in slots}
            updates: list[tuple[PttInput, bool]] = []
            for item in xi_items:
                mask = states.get(int(item.device_id))
                bmask = _XINPUT_BY_NAME.get(str(item.code), (0, ""))[0]
                pressed = bool(mask is not None and (mask & bmask))
                updates.append((item, pressed))
            self._apply_batch_states(updates)
            time.sleep(0.015)

    def _set_input_state(self, item: PttInput, pressed: bool) -> None:
        self._apply_batch_states(((item, pressed),))

    def _apply_batch_states(self, updates: list[tuple[PttInput, bool]] | tuple[tuple[PttInput, bool], ...]) -> None:
        with self._dispatch_lock:
            with self._lock:
                for item, pressed in updates:
                    if pressed:
                        self._active.add(item)
                    else:
                        self._active.discard(item)
                all_down = bool(self._required) and self._required.issubset(self._active)
            self._trigger_state(all_down)

    def _trigger_state(self, pressed: bool) -> None:
        with self._dispatch_lock:
            with self._lock:
                if pressed == self._is_held:
                    return
                self._is_held = pressed
                cb = self._on_press if pressed else self._on_release
            if cb is not None:
                try:
                    cb()
                except Exception as exc:
                    logger.warning("Erro no callback PTT: %s", exc)
