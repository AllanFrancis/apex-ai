from __future__ import annotations

from collections.abc import Callable
import logging
import os
import subprocess
import sys
import threading
from typing import TYPE_CHECKING, Any

from src.diagnostics.crash_reporter import GlobalCrashManager
from src.diagnostics.single_instance import SingleInstanceGuard
from src.ui.web_bridge import WebUIBridge
from src.version import __version__, get_resource_path, is_frozen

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


class _DesktopV2TrayController:
    """Controlador da bandeja nativa do Windows (WinForms NotifyIcon) para a UI v2."""

    def __init__(self, app: RaceEngineerApp, *, start_minimized: bool = False) -> None:
        self.app = app
        self.start_minimized = bool(start_minimized)
        self.force_quit = False
        self.tray_available = False
        self.hint_shown = False
        self._window: Any = None
        self._form: Any = None
        self._tray: Any = None
        self._menu: Any = None
        self._icon: Any = None
        self._winforms: Any = None
        self._action_cls: Any = None
        self._mi_mic: Any = None
        self._disposed = False
        self._lock = threading.Lock()
        self._refs: list[Any] = []

    def should_minimize_on_close(self) -> bool:
        if self.force_quit or not self.tray_available:
            return False
        ui_cfg = (self.app.get_public_settings().get("ui") or {})
        return bool(ui_cfg.get("minimize_to_tray", False))

    def _invoke_ui(self, fn: Callable[[], None]) -> None:
        form = self._form
        if form is None:
            return
        try:
            if form.IsDisposed:
                return
            if form.InvokeRequired and self._action_cls is not None:
                form.BeginInvoke(self._action_cls(fn))
            else:
                fn()
        except Exception as exc:
            logger.debug("Falha ao despachar acao para thread UI WinForms: %s", exc)

    def _mic_label(self) -> str:
        voice = getattr(self.app, "voice", None)
        if voice is None:
            return "Microfone (Indisponível)"
        return "Microfone: ON (Desativar)" if bool(getattr(voice, "is_running", False)) else "Microfone: OFF (Ativar)"

    def _toggle_mic_async(self) -> None:
        voice = getattr(self.app, "voice", None)
        if voice is None:
            return
        want_on = not bool(getattr(voice, "is_running", False))

        def _worker() -> None:
            try:
                self.app.apply_settings_update({"voice": {"enabled": want_on}, "_silent": True})
            except Exception as exc:
                logger.warning("Falha ao alternar microfone pela bandeja: %s", exc)

        threading.Thread(target=_worker, daemon=True).start()

    def _show_balloon(self, message: str, timeout_ms: int = 3500) -> None:
        tray = self._tray
        winforms = self._winforms
        if tray is None or winforms is None:
            return
        try:
            tray.ShowBalloonTip(timeout_ms, "Apex AI", message, winforms.ToolTipIcon.Info)
        except Exception:
            pass

    def setup_on_ui_thread(self, window) -> None:
        self._window = window
        self._form = getattr(window, "native", None)
        if self._form is None or os.name != "nt":
            self.tray_available = False
            return

        try:
            import clr

            clr.AddReference("System.Windows.Forms")
            clr.AddReference("System.Drawing")
            import System
            import System.Windows.Forms as WinForms
            from System.Drawing import Font, FontStyle, Icon

            self._winforms = WinForms
            self._action_cls = System.Action

            ico_path = get_resource_path("assets", "branding", "apex_ai.ico")
            if ico_path.is_file():
                self._icon = Icon(str(ico_path))
            else:
                self._icon = self._form.Icon

            tray = WinForms.NotifyIcon()
            tray.Icon = self._icon
            tray.Text = f"Apex AI v{__version__} — Engenheiro de Corrida"[:63]

            menu = WinForms.ContextMenuStrip()
            mi_open = WinForms.ToolStripMenuItem("Abrir Painel (Pit Wall)")
            mi_open.Font = Font(mi_open.Font, FontStyle.Bold)
            mi_hide = WinForms.ToolStripMenuItem("Ocultar para a Bandeja")
            mi_mic = WinForms.ToolStripMenuItem(self._mic_label())
            mi_sep = WinForms.ToolStripSeparator()
            mi_quit = WinForms.ToolStripMenuItem("Sair do Apex AI")

            def _on_open(_sender, _args) -> None:
                self.restore_window()

            def _on_hide(_sender, _args) -> None:
                self.hide_to_tray()

            def _on_mic(_sender, _args) -> None:
                self._toggle_mic_async()

            def _on_quit(_sender, _args) -> None:
                self.request_quit()

            def _on_opening(_sender, _args) -> None:
                voice = getattr(self.app, "voice", None)
                mi_mic.Enabled = voice is not None
                mi_mic.Text = self._mic_label()
                mi_hide.Enabled = bool(
                    self._form is not None
                    and not getattr(self._form, "IsDisposed", False)
                    and getattr(self._form, "Visible", False)
                )

            def _on_mouse_click(_sender, args) -> None:
                if args.Button == WinForms.MouseButtons.Left:
                    self.restore_window()

            def _on_double_click(_sender, _args) -> None:
                self.restore_window()

            mi_open.Click += _on_open
            mi_hide.Click += _on_hide
            mi_mic.Click += _on_mic
            mi_quit.Click += _on_quit
            menu.Opening += _on_opening
            tray.MouseClick += _on_mouse_click
            tray.MouseDoubleClick += _on_double_click

            menu.Items.Add(mi_open)
            menu.Items.Add(mi_hide)
            menu.Items.Add(mi_mic)
            menu.Items.Add(mi_sep)
            menu.Items.Add(mi_quit)

            tray.ContextMenuStrip = menu
            tray.Visible = True

            self._tray = tray
            self._menu = menu
            self._mi_mic = mi_mic
            self._refs.extend([mi_open, mi_hide, mi_mic, mi_sep, mi_quit, _on_open, _on_hide, _on_mic, _on_quit, _on_opening, _on_mouse_click, _on_double_click])
            self.tray_available = True

            if self.start_minimized:
                self.hint_shown = True
                self._show_balloon("Iniciado na bandeja do Windows. Clique no ícone para abrir o painel.")
        except Exception as exc:
            logger.warning("Nao foi possivel inicializar icone da bandeja WinForms: %s", exc)
            self.tray_available = False

    def restore_window(self) -> None:
        def _do_restore() -> None:
            form = self._form
            winforms = self._winforms
            if form is None or form.IsDisposed:
                return
            if not getattr(form, "Visible", True):
                form.Show()
            if winforms is not None and form.WindowState == winforms.FormWindowState.Minimized:
                form.WindowState = winforms.FormWindowState.Normal
            try:
                form.TopMost = True
                form.TopMost = False
            except Exception:
                pass
            form.BringToFront()
            form.Activate()

        self._invoke_ui(_do_restore)

    def _hide_form_now(self) -> None:
        form = self._form
        if form is None or form.IsDisposed:
            return
        form.Hide()
        if not self.hint_shown:
            self.hint_shown = True
            self._show_balloon(
                "Continua rodando na bandeja do Windows (canto inferior direito). Clique no ícone para reabrir ou sair."
            )

    def hide_to_tray(self) -> None:
        self._invoke_ui(self._hide_form_now)

    def on_closing(self) -> bool:
        if self.should_minimize_on_close():
            form = self._form
            if (
                form is not None
                and self._action_cls is not None
                and not getattr(form, "IsDisposed", False)
                and hasattr(form, "BeginInvoke")
            ):
                try:
                    form.BeginInvoke(self._action_cls(self._hide_form_now))
                except Exception as exc:
                    logger.debug("Falha ao agendar ocultacao na bandeja via BeginInvoke: %s", exc)
                    self.hide_to_tray()
            else:
                self.hide_to_tray()
            return False
        self.dispose()
        return True

    def request_quit(self) -> None:
        self.force_quit = True
        self.dispose()
        form = self._form
        if form is not None:
            def _do_close() -> None:
                if not form.IsDisposed:
                    form.Close()

            self._invoke_ui(_do_close)
            return
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass

    def dispose(self) -> None:
        with self._lock:
            if self._disposed:
                return
            self._disposed = True
            self.tray_available = False

            tray = self._tray
            menu = self._menu
            icon = self._icon
            self._tray = None
            self._menu = None
            self._icon = None

        def _cleanup() -> None:
            if tray is not None:
                try:
                    tray.Visible = False
                except Exception:
                    pass
                try:
                    tray.Dispose()
                except Exception:
                    pass
            if menu is not None:
                try:
                    menu.Dispose()
                except Exception:
                    pass
            if icon is not None:
                form_icon = getattr(self._form, "Icon", None) if self._form is not None else None
                if icon is not form_icon:
                    try:
                        icon.Dispose()
                    except Exception:
                        pass

        if self._form is not None:
            try:
                if not self._form.IsDisposed and self._form.InvokeRequired and self._action_cls is not None:
                    self._form.BeginInvoke(self._action_cls(_cleanup))
                    return
            except Exception:
                pass
        _cleanup()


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

    _ = crash_manager
    bridge = WebUIBridge(app, host="127.0.0.1", port=4780 if dev_url else 0)
    target_url = dev_url or bridge.start()
    if dev_url:
        bridge.start()

    if on_ready is not None:
        on_ready()

    overlay_proc = _spawn_overlay_host(bridge.url)

    start_minimized = bool((app.get_public_settings().get("ui") or {}).get("start_minimized_to_tray", False))
    tray_ctrl = _DesktopV2TrayController(app, start_minimized=start_minimized)
    ico_path = get_resource_path("assets", "branding", "apex_ai.ico")

    window = webview.create_window(
        title=f"Apex AI v{__version__} — Engenheiro de Corrida",
        url=target_url,
        width=1440,
        height=860,
        min_size=(1120, 660),
        hidden=start_minimized,
        background_color="#090C10",
    )
    window.events.before_show += tray_ctrl.setup_on_ui_thread
    window.events.closing += tray_ctrl.on_closing

    if single_instance is not None:
        single_instance.set_quit_callback(tray_ctrl.request_quit)

    try:
        start_kwargs: dict[str, Any] = {"gui": "edgechromium", "debug": bool(dev_url)}
        if ico_path.is_file():
            start_kwargs["icon"] = str(ico_path)
        webview.start(**start_kwargs)
    finally:
        tray_ctrl.dispose()
        if single_instance is not None:
            single_instance.set_quit_callback(None)
        _stop_overlay_host(overlay_proc)
        bridge.stop()
        app.stop()
