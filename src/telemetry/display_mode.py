"""O jogo esta em tela cheia exclusiva? So perguntas ao Windows: nenhum processo e aberto, nenhum arquivo e lido.

Nesse modo o jogo toma o monitor, e janela nenhuma de outro programa aparece por cima dele.
"""

from __future__ import annotations

from collections.abc import Callable
import ctypes
import sys

from src.telemetry.named_mapping import process_ids

_RUNNING_D3D_FULL_SCREEN = 3  # QUNS_RUNNING_D3D_FULL_SCREEN; janela sem borda do tamanho da tela da 2 (QUNS_BUSY)
CHECK_EVERY_SEC = 2.0
NOTICE_AFTER_SEC = 5.0

FULLSCREEN_NOTICE = "Overlays atrás do jogo: o Le Mans Ultimate está em tela cheia exclusiva"
FULLSCREEN_FIX = "Nas opções de vídeo do jogo, troque para Borderless"
FULLSCREEN_SPEECH = (
    "Os overlays estão atrás do jogo, porque o Le Mans Ultimate está em tela cheia exclusiva. "
    "Nas opções de vídeo dele, troque para borderless."
)


def _notification_state() -> int:
    """SHQueryUserNotificationState, ou 0 se o Windows nao respondeu."""
    if sys.platform != "win32":
        return 0
    state = ctypes.c_int(0)
    failed = ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state))
    return 0 if failed else state.value


def _foreground_pid() -> int:
    if sys.platform != "win32":
        return 0
    from ctypes import wintypes as wt

    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wt.HWND
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value


def exe_in_exclusive_fullscreen(exe_name: str) -> bool:
    """O Windows diz que ha tela cheia exclusiva, mas nao de quem: o dono e o processo da janela em foco."""
    if _notification_state() != _RUNNING_D3D_FULL_SCREEN:
        return False
    pid = _foreground_pid()
    return pid != 0 and pid in process_ids(exe_name)


class FullscreenWatch:
    """Diz se a tela cheia exclusiva ja dura o bastante para avisar, consultando o Windows de tempos em tempos."""

    def __init__(self) -> None:
        self._since: float | None = None
        self._next_check = 0.0

    def reset(self) -> None:
        self._since = None
        self._next_check = 0.0

    def update(self, now: float, probe: Callable[[], bool]) -> bool:
        if now >= self._next_check:
            self._next_check = now + CHECK_EVERY_SEC
            if not probe():
                self._since = None
            elif self._since is None:
                self._since = now
        return self._since is not None and now - self._since >= NOTICE_AFTER_SEC
