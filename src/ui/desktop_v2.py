from __future__ import annotations

from collections.abc import Callable
import logging
import os
import subprocess
import sys
import threading
import time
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


OVERLAY_IDS: tuple[str, ...] = (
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


def has_any_enabled_overlay(overlays_cfg: dict[str, Any] | None) -> bool:
    if not isinstance(overlays_cfg, dict):
        return False
    for oid in OVERLAY_IDS:
        entry = overlays_cfg.get(oid)
        if isinstance(entry, dict) and bool(entry.get("enabled", False)):
            return True
    return False


def needs_overlay_host(overlays_cfg: dict[str, Any] | None, connected: bool) -> bool:
    if not has_any_enabled_overlay(overlays_cfg):
        return False
    if not bool((overlays_cfg or {}).get("locked", True)):
        return True
    return bool(connected)


class _OverlayHostSupervisor:
    """Inicia e encerra o processo auxiliar Qt (overlay_host) sob demanda para economizar RAM."""

    def __init__(
        self,
        app: RaceEngineerApp,
        bridge_url: str,
        *,
        spawn_fn: Callable[[str], Any] = _spawn_overlay_host,
        stop_fn: Callable[[Any], None] = _stop_overlay_host,
        idle_stop_sec: float = 15.0,
        poll_interval_sec: float = 1.0,
    ) -> None:
        self.app = app
        self.bridge_url = bridge_url
        self._spawn_fn = spawn_fn
        self._stop_fn = stop_fn
        self._idle_stop_sec = max(0.0, float(idle_stop_sec))
        self._poll_interval_sec = max(0.1, float(poll_interval_sec))
        self._proc: Any = None
        self._idle_since: float | None = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _notify(self, _ov_snapshot: Any = None) -> None:
        self._wake.set()

    def _is_proc_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def sync_once(self, now: float | None = None) -> None:
        cur_now = time.monotonic() if now is None else float(now)
        ov_cfg = self.app.get_public_settings().get("overlays") or {}
        connected = bool(self.app.latest_state.connected)
        any_enabled = has_any_enabled_overlay(ov_cfg)
        need_now = needs_overlay_host(ov_cfg, connected)

        to_stop: Any = None
        with self._lock:
            if need_now:
                self._idle_since = None
                if not self._is_proc_alive():
                    self._proc = self._spawn_fn(self.bridge_url)
            else:
                if self._proc is not None:
                    if not any_enabled:
                        to_stop = self._proc
                        self._proc = None
                        self._idle_since = None
                    else:
                        if self._idle_since is None:
                            self._idle_since = cur_now
                        if (cur_now - self._idle_since) >= self._idle_stop_sec:
                            to_stop = self._proc
                            self._proc = None
                            self._idle_since = None
        if to_stop is not None:
            self._stop_fn(to_stop)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.sync_once()
            except Exception as exc:
                logger.debug("Erro no supervisor de overlays: %s", exc)
            self._wake.wait(timeout=self._poll_interval_sec)
            self._wake.clear()

    def start(self) -> None:
        self._stop_event.clear()
        self._wake.clear()
        if hasattr(self.app, "register_overlay_callback"):
            self.app.register_overlay_callback(self._notify)
        self.sync_once()
        self._thread = threading.Thread(target=self._loop, name="OverlayHostSupervisor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake.set()
        if hasattr(self.app, "unregister_overlay_callback"):
            self.app.unregister_overlay_callback(self._notify)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        with self._lock:
            proc = self._proc
            self._proc = None
            self._idle_since = None
        if proc is not None:
            self._stop_fn(proc)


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
            self._show_window_without_tray()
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
            self._show_window_without_tray()

    def _show_window_without_tray(self) -> None:
        """Sem icone na bandeja nao ha por onde reabrir: a janela que nasceria escondida aparece."""
        if not self.start_minimized:
            return
        window = self._window
        # O pywebview le `hidden` logo depois do before_show para decidir se mostra a janela
        try:
            window.hidden = False
        except Exception as exc:
            logger.debug("Falha ao desmarcar janela escondida: %s", exc)
        form = self._form
        try:
            if form is not None and not form.IsDisposed and not form.Visible:
                form.Show()
        except Exception as exc:
            logger.debug("Falha ao mostrar janela sem bandeja: %s", exc)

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


class _AllInOneWindowController:
    """Gerencia a janela secundaria independente do Painel All-in-One (Monitor Superior)."""

    def __init__(self, *, dev_url: str | None = None) -> None:
        self._lock = threading.Lock()
        self._window: Any = None
        self._dev_url = dev_url

    def open_or_focus(self, url: str) -> bool:
        import webview

        target = f"{self._dev_url.rstrip('/')}/allinone" if self._dev_url else url
        with self._lock:
            existing = self._window
        if existing is not None:
            try:
                existing.restore()
                return True
            except Exception:
                with self._lock:
                    if self._window is existing:
                        self._window = None
        try:
            win = webview.create_window(
                title=f"Apex AI v{__version__} — Painel All-in-One",
                url=target,
                width=1380,
                height=780,
                min_size=(960, 560),
                background_color="#000000",
            )
            if win is None:
                return False

            def _on_closed() -> None:
                with self._lock:
                    if self._window is win:
                        self._window = None

            win.events.closed += _on_closed
            with self._lock:
                self._window = win
            return True
        except Exception as exc:
            logger.warning("Nao foi possivel abrir janela nativa All-in-One: %s", exc)
            return False

    def close(self) -> None:
        with self._lock:
            win = self._window
            self._window = None
        if win is not None:
            try:
                win.destroy()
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

    bridge = WebUIBridge(app, host="127.0.0.1", port=4780 if dev_url else 0)
    if crash_manager is not None:
        crash_manager.set_ui_handler(bridge.show_crash)
    target_url = dev_url or bridge.start()
    if dev_url:
        bridge.start()

    if on_ready is not None:
        on_ready()

    aio_ctrl = _AllInOneWindowController(dev_url=dev_url)
    bridge.set_allinone_window_callback(aio_ctrl.open_or_focus)

    overlay_supervisor = _OverlayHostSupervisor(app, bridge.url)
    overlay_supervisor.start()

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
    bridge.set_quit_callback(tray_ctrl.request_quit)
    window.events.before_show += tray_ctrl.setup_on_ui_thread
    window.events.closing += tray_ctrl.on_closing
    # O pywebview so termina quando a ultima janela fecha
    window.events.closed += aio_ctrl.close

    if single_instance is not None:
        single_instance.set_quit_callback(tray_ctrl.request_quit)

    try:
        start_kwargs: dict[str, Any] = {"gui": "edgechromium", "debug": bool(dev_url)}
        if ico_path.is_file():
            start_kwargs["icon"] = str(ico_path)
        webview.start(**start_kwargs)
    finally:
        if crash_manager is not None:
            crash_manager.set_ui_handler(None)
        aio_ctrl.close()
        tray_ctrl.dispose()
        if single_instance is not None:
            single_instance.set_quit_callback(None)
        overlay_supervisor.stop()
        bridge.stop()
        app.stop()
