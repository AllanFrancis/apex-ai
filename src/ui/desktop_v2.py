from __future__ import annotations

from collections.abc import Callable
import logging
import os
import subprocess
import sys
from typing import TYPE_CHECKING

from src.diagnostics.crash_reporter import GlobalCrashManager
from src.diagnostics.single_instance import SingleInstanceGuard
from src.ui.web_bridge import WebUIBridge
from src.version import __version__, is_frozen

if TYPE_CHECKING:
    from src.main import RaceEngineerApp

logger = logging.getLogger(__name__)


def _spawn_overlay_host(bridge_url: str) -> subprocess.Popen[bytes] | None:
    if is_frozen():
        cmd = [sys.executable, "--overlay-host", bridge_url, "--parent-pid", str(os.getpid())]
    else:
        cmd = [sys.executable, "-m", "src.main", "--overlay-host", bridge_url, "--parent-pid", str(os.getpid())]
    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.Popen(cmd, **kwargs)  # type: ignore[arg-type]
    except Exception as exc:
        logger.warning("Nao foi possivel iniciar o host de overlays: %s", exc)
        return None


def _stop_overlay_host(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=1.5)
    except Exception:
        pass


def run_desktop_v2_app(
    app: RaceEngineerApp,
    *,
    on_ready: Callable[[], None] | None = None,
    dev_url: str | None = None,
    crash_manager: GlobalCrashManager | None = None,
    single_instance: SingleInstanceGuard | None = None,
) -> None:
    """Inicia a nova interface desktop React + Tailwind via Edge WebView2 nativo (pywebview)."""
    import webview

    _ = crash_manager  # Mantido na assinatura para paridade com run_desktop_app
    bridge = WebUIBridge(app, host="127.0.0.1", port=4780 if dev_url else 0)
    target_url = dev_url or bridge.start()
    if dev_url:
        bridge.start()

    if on_ready is not None:
        on_ready()

    overlay_proc = _spawn_overlay_host(bridge.url)

    window = webview.create_window(
        title=f"Apex AI v{__version__} — Engenheiro de Corrida",
        url=target_url,
        width=1440,
        height=860,
        min_size=(1120, 660),
        background_color="#090C10",
    )

    if single_instance is not None:
        def _request_close() -> None:
            try:
                window.destroy()
            except Exception:
                pass

        single_instance.set_quit_callback(_request_close)

    try:
        webview.start(gui="edgechromium", debug=bool(dev_url))
    finally:
        _stop_overlay_host(overlay_proc)
        bridge.stop()
        app.stop()
