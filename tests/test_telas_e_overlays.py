"""Defeitos de exibicao: trafego, reset repetido, chuva, margem de combustivel, Standings do OBS e janelas."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import types

import pytest

import src.main as main_mod
from src.main import RaceEngineerApp
from src.obs.overlay_server import _html_standings, serialize_obs_state
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState, compute_fuel_strategy, display_fuel_margin_laps
from src.ui import desktop_v2
from src.ui.overlay_host import apply_bridge_messages_to_state
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node nao instalado")


def _node(script: str) -> object:
    out = subprocess.run(
        [NODE, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.fixture
def app(tmp_path: Path):
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    yield app
    app.stop()


def _timed_race(level_l: float = 4.0, *, session_type: str = "Race", laps: int | None = None) -> RaceState:
    s = RaceState(connected=True, is_on_track=True, session_type=session_type, session_laps_remain=laps)
    s.session_time_remain_sec = 60.0
    s.session_state = 4
    s.leader_lap_dist_pct = 0.6
    s.leader_est_lap_time_sec = 92.0
    s.car_est_lap_time_sec = 95.0
    s.timing.lap_dist_pct = 0.5
    s.timing.current_lap = 12
    s.timing.best_lap_time_sec = 94.0
    s.timing.recent_lap_times_sec = [94.5, 95.0]
    s.fuel.level_l = level_l
    s.fuel.avg_per_lap_l = 2.0
    s.fuel.laps_remaining = level_l / 2.0
    return s


# --- trafego na saida do box


def test_screens_read_the_traffic_status_sent_by_python() -> None:
    """overlays/trafego-na-saida-do-box: ninguem mais le o campo que nao existe."""
    files = [*(ROOT / "frontend/src").rglob("*.ts*"), ROOT / "src/ui/desktop/extra_overlays.py"]
    texts = {f.name: f.read_text(encoding="utf-8") for f in files}
    assert [n for n, t in texts.items() if "in_traffic" in t] == []
    for name in ("PitWallView.tsx", "GridMapView.tsx", "FocusModeView.tsx"):
        assert "proj.traffic_status === 'TRÁFEGO'" in texts[name]
    assert 'proj.get("traffic_status") == "TRÁFEGO"' in texts["extra_overlays.py"]


# --- processo dos overlays


def test_every_overlay_alone_starts_the_host() -> None:
    """overlays/host-sob-demanda: inclusive Delta Frente & Tras."""
    assert set(desktop_v2.OVERLAY_IDS) == set(main_mod._ALL_OVERLAY_IDS)
    for oid in main_mod._ALL_OVERLAY_IDS:
        assert desktop_v2.needs_overlay_host({"locked": True, oid: {"enabled": True}}, connected=True), oid


def test_position_reset_is_done_only_once(app: RaceEngineerApp) -> None:
    """overlays/reset-de-posicoes: cumprido, some da mensagem; pedido novo volta a valer."""
    bridge = WebUIBridge(app)

    def seq() -> int:
        return bridge.build_state_payload()["overlays_reset_seq"]

    assert seq() == 0
    app.reset_overlay_positions()
    assert seq() == 1
    assert seq() == 1  # host fechado: o pedido espera por ele
    app.apply_settings_update({"overlays": {"radar": {"x": 5, "y": 6}}, "_silent": True, "_overlays_reset_done": 1})
    assert seq() == 0
    app.reset_overlay_positions()
    assert seq() == 2
    app.apply_settings_update({"_silent": True, "_overlays_reset_done": 1})  # confirmacao atrasada do anterior
    assert seq() == 2


def test_overlay_host_confirms_the_reset() -> None:
    """overlays/reset-de-posicoes: a confirmacao vai junto das posicoes novas."""
    source = (ROOT / "src/ui/overlay_host.py").read_text(encoding="utf-8")
    body = source[source.index("def _do_reset") : source.index("sigs.config_changed.connect")]
    assert '"_overlays_reset_done": last_reset_seq["value"]' in body


# --- combustivel, relogio e chuva


def test_overlay_gets_the_same_fuel_margin_as_the_app(app: RaceEngineerApp) -> None:
    """overlays/tempo-restante-no-overlay + overlays/margem-de-combustivel: corrida por tempo."""
    app._latest_state = src = _timed_race()
    payload = json.loads(json.dumps(WebUIBridge(app).build_state_payload()))
    host = RaceState()
    apply_bridge_messages_to_state(host, {"type": "fast", "lap_dist_pct": 0.5})
    apply_bridge_messages_to_state(host, payload)
    assert host.session_time_remain_sec == 60.0
    assert compute_fuel_strategy(host) == compute_fuel_strategy(src)
    margin = display_fuel_margin_laps(host)
    assert margin == 0.5  # 2 voltas no tanque, 1,5 ate a bandeirada
    assert payload["fuel"]["margin_laps"] == 0.5
    assert serialize_obs_state(src)["fuel_margin_laps"] == 0.5


def test_overlay_clears_the_clock_when_the_session_has_no_time_limit(app: RaceEngineerApp) -> None:
    """overlays/tempo-restante-no-overlay"""
    host = _timed_race()
    app._latest_state = RaceState(connected=True, session_type="Practice")
    apply_bridge_messages_to_state(host, WebUIBridge(app).build_state_payload())
    assert host.session_time_remain_sec is None
    assert host.leader_lap_dist_pct is None


def test_margin_outside_a_race_uses_only_the_lap_limit() -> None:
    """overlays/margem-de-combustivel: treino por tempo nao inventa falta de combustivel."""
    assert display_fuel_margin_laps(_timed_race(session_type="Practice")) is None
    assert display_fuel_margin_laps(_timed_race(session_type="Lone Qualify", laps=1)) == 1.0
    assert display_fuel_margin_laps(_timed_race(session_type="Practice", laps=32767)) is None
    assert display_fuel_margin_laps(_timed_race(laps=10)) == 0.5  # corrida com os dois limites


def test_mini_fuel_does_not_say_critical_when_the_tank_is_enough(monkeypatch) -> None:
    """overlays/margem-de-combustivel: o texto desenhado no Mini Combustivel."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QPainter
    from PySide6.QtWidgets import QApplication

    from src.ui.desktop import extra_overlays

    _qt = QApplication.instance() or QApplication([])
    drawn: list[str] = []

    class Painter(QPainter):
        def drawText(self, *args):
            drawn.append(str(args[-1]))
            return super().drawText(*args)

    monkeypatch.setattr(extra_overlays, "QPainter", Painter)
    widget = extra_overlays.MiniFuelWidget()
    widget.resize(300, 90)
    for level, expected in ((3.0, "0,0 v"), (2.0, "-0,5 v")):
        drawn.clear()
        widget.set_state(_timed_race(level))
        widget.grab()
        assert expected in drawn and "CRÍTICO" not in drawn


def test_obs_sends_the_rain() -> None:
    """overlays/obs-chuva-real"""
    state = _timed_race()
    state.weather.precipitation_pct = 42.4
    assert serialize_obs_state(state)["precipitation_pct"] == 42


# --- Standings do OBS


@needs_node
@pytest.mark.parametrize(
    ("me", "expected"),
    [
        (2, list(range(1, 13))),
        (3, list(range(1, 13))),
        (12, [1, 2, 3, *range(8, 17)]),
        (13, [1, 2, 3, *range(9, 18)]),
        (20, [1, 2, 3, *range(12, 21)]),
        (None, list(range(1, 13))),
    ],
)
def test_obs_standings_always_shows_the_player(me: int | None, expected: list[int]) -> None:
    """overlays/standings-multiclasse: 20 carros de uma classe em 12 linhas."""
    js = re.search(r"function aroundPlayer.*?\n}\nfunction buildItems.*?\n}\n", _html_standings(), re.S).group(0)
    rows = [{"pos": p, "car_idx": p, "class_id": 1, "is_player": p == me} for p in range(1, 21)]
    got = _node(f"{js}\nconsole.log(JSON.stringify(buildItems({json.dumps(rows)}, 12).items.map(r => r.pos)))")
    assert got == expected


# --- Configuracoes


def _draft(expr: str) -> object:
    return _node(
        "import { onlyChanges, refreshDraft } from './frontend/src/config/settingsDraft.ts';"
        f"console.log(JSON.stringify({expr}))"
    )


@needs_node
def test_save_sends_only_what_was_edited() -> None:
    """interface/salvar-so-o-que-mudou"""
    base = {"audio": {"volume": 100, "speed": 1.1}, "voice": {"mic": 3, "words": ["apex"]}, "alerts": {"rules": {"a": True}}}
    edited = {"audio": {"volume": 100, "speed": 1.3}, "voice": {"mic": None, "words": ["apex"]}, "alerts": {"rules": {"a": True}}}
    changes = _draft(f"onlyChanges({json.dumps(edited)}, {json.dumps(base)})")
    assert changes == {"audio": {"speed": 1.3}, "voice": {"mic": None}}
    assert _draft(f"onlyChanges({json.dumps(base)}, {json.dumps(base)})") == {}


@needs_node
def test_untouched_fields_follow_the_app_and_edits_stay() -> None:
    """interface/salvar-so-o-que-mudou: volume mudado fora aparece; velocidade em edicao fica."""
    base = {"audio": {"volume": 100, "speed": 1.1}, "voice": {"enabled": True}}
    draft = {"audio": {"volume": 100, "speed": 1.3}, "voice": {"enabled": True}}
    server = {"audio": {"volume": 40, "speed": 1.1, "novo": 1}, "voice": {"enabled": False}}
    got = _draft(f"refreshDraft({json.dumps(draft)}, {json.dumps(base)}, {json.dumps(server)})")
    assert got == {"audio": {"volume": 40, "speed": 1.3, "novo": 1}, "voice": {"enabled": False}}


def test_partial_patch_keeps_the_other_settings(app: RaceEngineerApp) -> None:
    """interface/salvar-so-o-que-mudou: o app aceita a secao incompleta."""
    app.apply_settings_update({"audio": {"volume": 40}, "_silent": True})
    before = app.get_public_settings()
    app.apply_settings_update({"audio": {"piper_speed": 1.3}, "auto_fuel": {"safety_margin_laps": 1.0},
                               "alerts": {"rules": {"best_lap": True}}, "obs": {}, "_silent": True})
    after = app.get_public_settings()
    assert after["audio"]["volume"] == 40 and app.audio.volume_pct == 40
    assert after["audio"]["tts_provider"] == before["audio"]["tts_provider"]
    assert after["voice"] == before["voice"]
    assert after["auto_fuel"]["trigger_mode"] == before["auto_fuel"]["trigger_mode"]
    assert after["alerts"]["rules"] == {**before["alerts"]["rules"], "best_lap": True}


# --- janelas


class _Event(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self


class _Window:
    def __init__(self, title: str) -> None:
        self.title, self.destroyed = title, False
        self.events = types.SimpleNamespace(before_show=_Event(), closing=_Event(), closed=_Event())

    def destroy(self) -> None:
        self.destroyed = True
        for handler in self.events.closed:
            handler()


def test_closing_the_main_window_closes_the_all_in_one(monkeypatch) -> None:
    """interface/fechar-principal-fecha-tudo + distribuicao/atualizar-pela-interface: encerrar o app
    + interface/aviso-de-erro-inesperado: o aviso ligado a janela nova"""
    windows: list[_Window] = []
    bridge = types.SimpleNamespace(url="http://x", start=lambda: "http://x", stop=lambda: None)
    bridge.set_allinone_window_callback = lambda cb: setattr(bridge, "open_aio", cb)
    bridge.set_quit_callback = lambda cb: setattr(bridge, "quit", cb)
    bridge.show_crash = object()
    crash_handlers: list[object] = []
    stopped: list[bool] = []

    def start(**_kw) -> None:
        """Como o pywebview: so volta quando nao sobra janela aberta."""
        assert bridge.open_aio("http://x/allinone") is True
        main, aio = windows
        for handler in main.events.before_show:
            handler(main)
        assert not aio.destroyed
        assert crash_handlers == [bridge.show_crash]  # ligado enquanto a janela esta aberta
        bridge.quit()  # o caminho da atualizacao: fecha a principal, e ela leva a outra
        assert main.destroyed and aio.destroyed

    fake = types.SimpleNamespace(create_window=lambda title, **_k: windows.append(_Window(title)) or windows[-1], start=start)
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(desktop_v2, "WebUIBridge", lambda *_a, **_k: bridge)
    app = types.SimpleNamespace(
        get_public_settings=lambda: {}, latest_state=RaceState(), stop=lambda: stopped.append(True), voice=None
    )
    crash = types.SimpleNamespace(set_ui_handler=crash_handlers.append)
    desktop_v2.run_desktop_v2_app(app, crash_manager=crash)
    assert stopped == [True]
    assert crash_handlers[-1] is None
