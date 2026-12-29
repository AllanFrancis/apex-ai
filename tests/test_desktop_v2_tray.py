from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.ui.desktop_v2 import _DesktopV2TrayController
from src.version import __version__, get_resource_path


def _fake_app(minimize_to_tray: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        get_public_settings=lambda: {"ui": {"minimize_to_tray": minimize_to_tray}},
        voice=SimpleNamespace(is_running=False),
        apply_settings_update=MagicMock(),
    )


def test_should_minimize_on_close_matrix() -> None:
    ctrl = _DesktopV2TrayController(_fake_app(minimize_to_tray=True))
    assert ctrl.should_minimize_on_close() is False

    ctrl.tray_available = True
    assert ctrl.should_minimize_on_close() is True

    ctrl.force_quit = True
    assert ctrl.should_minimize_on_close() is False

    ctrl2 = _DesktopV2TrayController(_fake_app(minimize_to_tray=False))
    ctrl2.tray_available = True
    assert ctrl2.should_minimize_on_close() is False


def test_on_closing_cancels_when_minimizing_to_tray_and_disposes_on_quit() -> None:
    ctrl = _DesktopV2TrayController(_fake_app(minimize_to_tray=True))
    ctrl.tray_available = True
    hidden = []
    ctrl.hide_to_tray = lambda: hidden.append(True)  # type: ignore[method-assign]

    assert ctrl.on_closing() is False
    assert hidden == [True]

    ctrl.force_quit = True
    assert ctrl.on_closing() is True
    assert ctrl.tray_available is False


def test_restore_and_hide_form_behavior() -> None:
    events: list[str] = []

    class _FakeForm:
        IsDisposed = False
        InvokeRequired = False
        Visible = True
        WindowState = 1  # Minimized
        _top_most = False

        @property
        def TopMost(self) -> bool:
            return self._top_most

        @TopMost.setter
        def TopMost(self, value: bool) -> None:
            self._top_most = bool(value)
            events.append(f"topmost:{self._top_most}")

        def Hide(self) -> None:
            self.Visible = False
            events.append("hide")

        def Show(self) -> None:
            self.Visible = True
            events.append("show")

        def BringToFront(self) -> None:
            events.append("front")

        def Activate(self) -> None:
            events.append("activate")

    fake_form = _FakeForm()
    fake_winforms = SimpleNamespace(FormWindowState=SimpleNamespace(Normal=0, Minimized=1))
    ctrl = _DesktopV2TrayController(_fake_app(minimize_to_tray=True))
    ctrl._form = fake_form
    ctrl._winforms = fake_winforms
    balloons: list[str] = []
    ctrl._show_balloon = lambda msg, timeout_ms=3500: balloons.append(msg)  # type: ignore[method-assign]

    ctrl.hide_to_tray()
    assert fake_form.Visible is False
    assert ctrl.hint_shown is True
    assert len(balloons) == 1

    ctrl.hide_to_tray()
    assert len(balloons) == 1

    fake_form.WindowState = fake_winforms.FormWindowState.Minimized
    ctrl.restore_window()
    assert fake_form.Visible is True
    assert fake_form.WindowState == fake_winforms.FormWindowState.Normal
    assert fake_form.TopMost is False
    assert events == [
        "hide",
        "hide",
        "show",
        "topmost:True",
        "topmost:False",
        "front",
        "activate",
    ]


def test_request_quit_sets_force_quit_and_closes_window() -> None:
    ctrl = _DesktopV2TrayController(_fake_app(minimize_to_tray=True))
    ctrl.tray_available = True
    fake_win = MagicMock()
    ctrl._window = fake_win

    ctrl.request_quit()
    assert ctrl.force_quit is True
    assert ctrl.tray_available is False
    fake_win.destroy.assert_called_once()


@pytest.mark.skipif(os.name != "nt", reason="WinForms NotifyIcon test runs on Windows only")
def test_winforms_tray_setup_and_dispose() -> None:
    assert get_resource_path("assets", "branding", "apex_ai.ico").is_file()
    fake_form = SimpleNamespace(IsDisposed=False, InvokeRequired=False, Icon=None, Visible=True)
    fake_window = SimpleNamespace(native=fake_form)
    ctrl = _DesktopV2TrayController(_fake_app(minimize_to_tray=True))

    ctrl.setup_on_ui_thread(fake_window)
    try:
        assert ctrl.tray_available is True
        assert ctrl._tray is not None
        assert len(ctrl._tray.Text) <= 63
        assert f"v{__version__}" in ctrl._tray.Text
        assert ctrl._menu is not None and ctrl._menu.Items.Count == 5
    finally:
        ctrl.dispose()

    assert ctrl.tray_available is False
    assert ctrl._tray is None
    assert ctrl._menu is None

    ctrl_min = _DesktopV2TrayController(_fake_app(minimize_to_tray=True), start_minimized=True)
    ctrl_min.setup_on_ui_thread(fake_window)
    try:
        assert ctrl_min.tray_available is True
        assert ctrl_min.hint_shown is True
    finally:
        ctrl_min.dispose()
    assert ctrl_min.tray_available is False
