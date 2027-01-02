"""overlays/aviso-de-tela-cheia-exclusiva: no LMU em tela cheia exclusiva os overlays ficam atras do jogo."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from src import main
from src.main import RaceEngineerApp, _TelemetryLoopState
from src.telemetry import display_mode
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui.web_bridge import _build_banner

DEFAULTS = Path(__file__).resolve().parents[1] / "config" / "settings.default.yaml"


class Screen:
    """O Windows de mentira: o modo de tela e quantas vezes perguntaram por ele."""

    def __init__(self) -> None:
        self.exclusive = True
        self.asked: list[str] = []

    def __call__(self, exe: str) -> bool:
        self.asked.append(exe)
        return self.exclusive


@pytest.fixture
def screen(monkeypatch: pytest.MonkeyPatch) -> Screen:
    fake = Screen()
    monkeypatch.setattr(main, "exe_in_exclusive_fullscreen", fake)
    return fake


@pytest.fixture
def make_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(game: str, overlay: bool = True) -> RaceEngineerApp:
        app = RaceEngineerApp(
            load_settings(DEFAULTS), config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock",
            game=game, dry_run_audio=True, enable_voice=False,
        )
        app.said, app.voice_free = [], True

        def enqueue(text: str = "", **_k: object) -> bool:
            if app.voice_free:
                app.said.append(text)
            return app.voice_free

        monkeypatch.setattr(app.audio, "enqueue_tts", enqueue)
        for cfg in app.settings["overlays"].values():
            if isinstance(cfg, dict):
                cfg["enabled"] = False
        app.settings["overlays"]["standings"]["enabled"] = overlay
        apps.append(app)
        return app

    yield build
    for a in apps:
        a.stop()


def _notice_at(app: RaceEngineerApp, loop: _TelemetryLoopState, now: float) -> str:
    state = RaceState(connected=True, game=app.active_game)
    app._fullscreen_stage(loop, state, now)
    return state.notice


def _system(app: RaceEngineerApp) -> list[str]:
    return [n["text"] for n in app._system_feed if n["tag"] == "OVERLAYS"]


def test_avisa_na_tela_e_por_voz_depois_de_5_s(make_app: Callable[..., RaceEngineerApp], screen: Screen) -> None:
    """overlays/aviso-de-tela-cheia-exclusiva: a faixa dura enquanto o modo durar; a fala sai uma vez por abertura."""
    app, loop = make_app("lmu"), _TelemetryLoopState()
    assert [_notice_at(app, loop, t) for t in (100.0, 104.9)] == ["", ""]
    assert app.said == [] and _system(app) == []
    assert _notice_at(app, loop, 105.0) == _notice_at(app, loop, 106.0) == display_mode.FULLSCREEN_NOTICE
    assert app.said == [display_mode.FULLSCREEN_SPEECH]
    assert len(_system(app)) == 1 and "Borderless" in _system(app)[0]

    screen.exclusive = False
    assert _notice_at(app, loop, 110.0) == ""
    screen.exclusive = True
    assert [bool(_notice_at(app, loop, t)) for t in (120.0, 124.0, 125.0)] == [False, False, True]
    assert len(app.said) == 1 and len(_system(app)) == 1


def test_voz_ocupada_tenta_de_novo(make_app: Callable[..., RaceEngineerApp], screen: Screen) -> None:
    """overlays/aviso-de-tela-cheia-exclusiva"""
    app, loop = make_app("lmu"), _TelemetryLoopState()
    app.voice_free = False
    _notice_at(app, loop, 100.0)
    assert _notice_at(app, loop, 105.0) and app.said == [] and _system(app) == []
    app.voice_free = True
    _notice_at(app, loop, 105.1)
    assert len(app.said) == 1 and len(_system(app)) == 1


@pytest.mark.parametrize(("game", "overlay"), [("iracing", True), ("lmu", False)])
def test_iracing_ou_sem_overlay_nem_pergunta(
    make_app: Callable[..., RaceEngineerApp], screen: Screen, game: str, overlay: bool
) -> None:
    """overlays/aviso-de-tela-cheia-exclusiva"""
    app, loop = make_app(game, overlay), _TelemetryLoopState()
    assert [_notice_at(app, loop, t) for t in (100.0, 110.0, 120.0)] == ["", "", ""]
    assert screen.asked == [] and app.said == [] and _system(app) == []


def test_o_ciclo_publica_o_aviso_e_a_queda_recomeca_a_conta(
    make_app: Callable[..., RaceEngineerApp], screen: Screen, monkeypatch: pytest.MonkeyPatch
) -> None:
    """overlays/aviso-de-tela-cheia-exclusiva"""
    app, loop = make_app("lmu"), _TelemetryLoopState()
    for now in (100.0, 105.0):
        app._telemetry_tick(loop, now)
    assert app.latest_state.notice == display_mode.FULLSCREEN_NOTICE
    with monkeypatch.context() as m:
        m.setattr(app.telemetry, "read_state", RaceState)
        app._telemetry_tick(loop, 106.0)
    app._telemetry_tick(loop, 107.0)
    assert app.latest_state.connected and app.latest_state.notice == ""


def test_confere_a_cada_2_s() -> None:
    """overlays/aviso-de-tela-cheia-exclusiva"""
    watch, asked = display_mode.FullscreenWatch(), []
    for now in (10.0, 11.9, 12.0, 13.9, 14.0):
        watch.update(now, lambda at=now: bool(asked.append(at)))
    assert asked == [10.0, 12.0, 14.0]


def test_faixa_fica_abaixo_das_bandeiras() -> None:
    """overlays/aviso-de-tela-cheia-exclusiva"""
    state = RaceState(connected=True, game="lmu", notice=display_mode.FULLSCREEN_NOTICE)
    assert _build_banner(state) == {
        "level": "warning", "text": display_mode.FULLSCREEN_NOTICE, "sub": display_mode.FULLSCREEN_FIX,
    }
    state.active_flags = ["yellow"]
    assert _build_banner(state)["text"] == "BANDEIRA AMARELA NA PISTA"


@pytest.mark.parametrize(
    ("mode", "foreground", "expected"),
    [(3, 7, True), (2, 7, False), (0, 7, False), (3, 8, False), (3, 0, False)],
    ids=["exclusiva", "sem borda", "windows mudo", "outro programa em foco", "sem janela em foco"],
)
def test_so_a_tela_cheia_exclusiva_do_proprio_jogo(
    monkeypatch: pytest.MonkeyPatch, mode: int, foreground: int, expected: bool
) -> None:
    """overlays/aviso-de-tela-cheia-exclusiva"""
    monkeypatch.setattr(display_mode, "_notification_state", lambda: mode)
    monkeypatch.setattr(display_mode, "_foreground_pid", lambda: foreground)
    monkeypatch.setattr(display_mode, "process_ids", lambda _exe: {7})
    assert display_mode.exe_in_exclusive_fullscreen("Le Mans Ultimate.exe") is expected
