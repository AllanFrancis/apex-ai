"""Revisao geral, servidores: ponte local (REST + WebSocket), servidor do OBS e bandeja.

A ponte roda aqui com um app de mentira: o que se prova e o servidor, nao as regras do app.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Iterator
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any

import aiohttp
import pytest

from src.obs import overlay_server
from src.obs.overlay_server import OBSOverlayServer, _shared_js_helpers, is_valid_obs_port
from src.ui import web_bridge
from src.ui.desktop_v2 import _DesktopV2TrayController
from src.ui.web_bridge import WebUIBridge

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node nao instalado")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _FakeApp:
    """So o que a ponte usa nas rotas provadas aqui; cada chamada com efeito fica anotada."""

    def __init__(self) -> None:
        self.latest_state = SimpleNamespace(connected=True)
        self.economy_mode = False
        self.companion = {"enabled": False, "port": 4780, "allow_controls": False, "pin": ""}
        self.calls: list[tuple[str, Any]] = []
        self.threads: list[str] = []
        self.settings_error: Exception | None = None
        self.voice = SimpleNamespace(is_running=False)
        self.obs_server = SimpleNamespace(preview_mode=False, set_preview_mode=lambda v: self.calls.append(("preview", v)))
        self.pit = SimpleNamespace(
            set_fuel=lambda liters: self.calls.append(("fuel", liters)),
            send_chat_macro=lambda idx: self.calls.append(("macro", idx)),
        )
        self.auto_fuel = SimpleNamespace(notify_manual_override=lambda: None)
        self.strategist = SimpleNamespace(test_provider=lambda *a, **k: self.calls.append(("ai_test", a)) or {"ok": True})

    def refuse_box_command(self, *, chat: bool = False) -> None:
        return None

    def get_companion_settings(self) -> dict[str, Any]:
        return dict(self.companion)

    def get_public_settings(self) -> dict[str, Any]:
        return {}

    def apply_settings_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.threads.append(threading.current_thread().name)
        if self.settings_error is not None:
            raise self.settings_error
        self.calls.append(("settings", patch))
        return {"applied": True}

    def regenerate_companion_pin(self) -> str:
        self.threads.append(threading.current_thread().name)
        return "1234"

    def handle_command(self, text: str, **_kw: Any) -> None:
        self.calls.append(("command", text))

    def run_direct_pit_change(self, fn: Any) -> str:
        return fn()

    def select_voice(self, voice_id: str, **_kw: Any) -> dict[str, Any]:
        self.calls.append(("voice", voice_id))
        return {"ok": True}

    def _add_feed(self, *args: Any) -> None:
        self.calls.append(("feed", args))

    def add_race_control_event(self, msg: str) -> None:
        self.calls.append(("race_control", msg))


@pytest.fixture
def served(monkeypatch) -> Iterator[tuple[WebUIBridge, _FakeApp, str]]:
    monkeypatch.setattr("src.ui.web_bridge.webbrowser.open", lambda u: app.calls.append(("open", u)) or True)
    app = _FakeApp()
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)  # type: ignore[arg-type]
    bridge.build_fast_payload = lambda: {"type": "fast"}  # type: ignore[method-assign]
    bridge.build_state_payload = lambda: {"type": "state"}  # type: ignore[method-assign]
    url = bridge.start()
    try:
        yield bridge, app, url
    finally:
        bridge.stop()


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def _wait(cond: Any, timeout: float = 4.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return bool(cond())


# --- interface/ritmo-do-websocket


def _raw_ws_that_never_reads(port: int) -> socket.socket:
    """Faz o handshake de /ws com socket cru e para de ler: o buffer do servidor enche."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    sock.connect(("127.0.0.1", port))
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall(
        (
            f"GET /ws HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode()
    )
    head = b""
    while b"\r\n\r\n" not in head:
        head += sock.recv(1)
    assert b" 101 " in head.split(b"\r\n", 1)[0]
    return sock


def test_client_that_stops_reading_is_closed_and_does_not_delay_the_others(served) -> None:
    """interface/ritmo-do-websocket: quem para de ler cai em 1 s e o cliente saudavel segue no ritmo."""
    bridge, _app, url = served
    bridge.build_fast_payload = lambda: {"type": "fast", "pad": "x" * 200_000}  # type: ignore[method-assign]
    stalled: list[socket.socket] = []

    async def _watch() -> tuple[int, float]:
        async with aiohttp.ClientSession() as session, session.ws_connect(f"{url}ws", max_msg_size=0) as ws:
            await ws.receive(timeout=3)
            stalled.append(await asyncio.to_thread(_raw_ws_that_never_reads, bridge.port))
            count, worst, last = 0, 0.0, time.monotonic()
            end = last + 4.0
            while time.monotonic() < end:
                msg = await ws.receive(timeout=3)
                assert msg.type == aiohttp.WSMsgType.TEXT
                now = time.monotonic()
                worst = max(worst, now - last)
                last = now
                count += 1
            return count, worst

    try:
        count, worst_gap = _run(_watch())
        # 4 s a ~30 quadros por segundo; antes da correcao o saudavel ficava dezenas de segundos sem nada
        assert count > 40
        assert worst_gap < 0.8
        assert _wait(lambda: len(bridge._ws_clients) == 0, timeout=3.0)
        assert bridge.is_running
    finally:
        for sock in stalled:
            sock.close()


class _SlowWs:
    closed = False

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.sent: list[str] = []

    async def send_str(self, frame: str) -> None:
        await asyncio.sleep(self.delay)
        self.sent.append(frame)


@pytest.mark.parametrize(("delay", "kept"), [(0.05, True), (0.6, False)])
def test_send_deadline_keeps_the_slow_and_drops_the_stuck(monkeypatch, delay: float, kept: bool) -> None:
    """interface/ritmo-do-websocket: os dois lados do prazo de envio (aqui encurtado para 0,2 s)."""
    assert web_bridge._WS_SEND_TIMEOUT_SEC == 1.0
    monkeypatch.setattr(web_bridge, "_WS_SEND_TIMEOUT_SEC", 0.2)
    bridge = WebUIBridge(_FakeApp(), port=0)  # type: ignore[arg-type]
    ws = _SlowWs(delay)
    transport = SimpleNamespace(aborted=False, is_closing=lambda: False)
    transport.abort = lambda: setattr(transport, "aborted", True)

    async def _go() -> None:
        bridge._ws_clients.add(ws)  # type: ignore[arg-type]
        bridge._ws_transports[ws] = transport  # type: ignore[index]
        bridge._send_frames(ws, ["a"])  # type: ignore[arg-type]
        task = bridge._ws_send_tasks[ws]  # type: ignore[index]
        # Enquanto o envio anterior nao termina, o quadro seguinte e descartado em vez de enfileirar
        bridge._send_frames(ws, ["b"])  # type: ignore[arg-type]
        assert bridge._ws_send_tasks.get(ws, task) is task  # type: ignore[call-overload]
        await task

    _run(_go())
    assert (ws in bridge._ws_clients) is kept
    assert transport.aborted is (not kept)
    assert ws.sent == (["a"] if kept else [])


def test_error_building_the_state_is_logged_once_and_the_server_stays_up(served, caplog) -> None:
    """interface/ritmo-do-websocket: erro ao montar o estado e registrado e o servidor segue no ar."""
    bridge, _app, url = served
    broken = {"on": True}

    def _state() -> dict[str, Any]:
        if broken["on"]:
            raise AttributeError("'str' object has no attribute 'get'")
        return {"type": "state"}

    bridge.build_state_payload = _state  # type: ignore[method-assign]

    async def _types(n: int) -> list[str]:
        async with aiohttp.ClientSession() as session, session.ws_connect(f"{url}ws") as ws:
            return [json.loads((await ws.receive(timeout=3)).data)["type"] for _ in range(n)]

    with caplog.at_level(logging.ERROR, logger="src.ui.web_bridge"):
        # Conexao nova com o estado quebrado: entra, e o quadro rapido continua chegando
        assert _run(_types(20)) == ["fast"] * 20
        assert _run(_types(5)) == ["fast"] * 5
    assert bridge.is_running
    errors = [r for r in caplog.records if "Falha ao montar o estado" in r.getMessage()]
    assert len(errors) == 1

    broken["on"] = False
    assert "state" in _run(_types(10))


def test_same_build_error_is_logged_again_only_after_the_interval(monkeypatch, caplog) -> None:
    """interface/ritmo-do-websocket: o mesmo erro volta ao log so depois do intervalo; erro diferente entra na hora."""
    bridge = WebUIBridge(_FakeApp(), port=0)  # type: ignore[arg-type]
    clock = {"t": 100.0}
    monkeypatch.setattr(web_bridge.time, "monotonic", lambda: clock["t"])
    with caplog.at_level(logging.ERROR, logger="src.ui.web_bridge"):
        bridge._log_build_error("o estado", ValueError("a"))
        clock["t"] += web_bridge._BUILD_ERROR_LOG_EVERY_SEC - 0.1
        bridge._log_build_error("o estado", ValueError("a"))
        assert len(caplog.records) == 1
        bridge._log_build_error("o estado", ValueError("b"))
        assert len(caplog.records) == 2
        clock["t"] += 0.2
        bridge._log_build_error("o estado", ValueError("a"))
        assert len(caplog.records) == 3


@pytest.mark.parametrize(
    ("cfg", "expected"),
    [
        ({"overlays": {"inputs": {"wheel_model": "g29"}}}, "g29"),
        ({"overlays": {"inputs": "x"}}, None),
        ({"overlays": "x"}, None),
        ({"overlays": {"inputs": None}}, None),
        ({}, None),
    ],
)
def test_overlay_entry_that_is_not_an_object_is_ignored_when_building_the_state(cfg, expected) -> None:
    """interface/ritmo-do-websocket: `overlays.inputs` que nao e objeto nao derruba a montagem do estado."""
    assert WebUIBridge._wheel_model_setting(cfg) == expected


def test_mic_toggle_and_new_pin_run_outside_the_server_loop(served) -> None:
    """interface/ritmo-do-websocket: gravar configuracao nao segura o laco que envia os quadros."""
    _bridge, app, url = served

    async def _go() -> None:
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{url}api/mic/toggle") as r:
                assert r.status == 200
            async with session.post(f"{url}api/companion/regenerate-pin") as r:
                assert r.status == 200
            app.settings_error = ValueError("Microfone: valor inválido")
            async with session.post(f"{url}api/mic/toggle") as r:
                assert r.status == 400

    _run(_go())
    assert len(app.threads) == 3
    assert "ApexWebUIBridge" not in app.threads


# --- interface/entrada-com-tipo-errado

_BAD_REQUESTS: list[tuple[str, str, str]] = [
    ("POST", "api/command", "[1]"),
    ("POST", "api/command", '"x"'),
    ("POST", "api/command", "null"),
    ("POST", "api/command", '{"text": 5}'),
    ("POST", "api/command", '{"text": "   "}'),
    ("POST", "api/command", "{nao e json"),
    ("POST", "api/pit", "[1]"),
    ("POST", "api/pit", '{"action": 7}'),
    ("POST", "api/pit", '{"action": "fuel", "liters": null}'),
    ("POST", "api/pit", '{"action": "fuel", "liters": 1e999}'),
    ("POST", "api/pit", '{"action": "fuel", "liters": "10"}'),
    ("POST", "api/pit", '{"action": "fuel", "liters": true}'),
    ("POST", "api/pit", '{"action": "chat", "macro": null}'),
    ("POST", "api/pit", '{"action": "chat", "macro": 1.5}'),
    ("POST", "api/pit", '{"action": "chat", "macro": 0}'),
    ("POST", "api/pit", '{"action": "chat", "macro": 16}'),
    ("POST", "api/open-url", '"x"'),
    ("POST", "api/open-url", '{"url": ["https://github.com"]}'),
    ("POST", "api/voices/select", "5"),
    ("POST", "api/voices/select", '{"voice_id": 5}'),
    ("POST", "api/voices/select", '{"voice_id": "piper:x", "preview": "sim"}'),
    ("POST", "api/obs/preview", "[true]"),
    ("POST", "api/obs/preview", '{"enabled": "sim"}'),
    ("POST", "api/ai/test", "[1]"),
    ("POST", "api/ai/test", '{"provider_id": 5}'),
    ("PATCH", "api/settings", "[1]"),
    ("PATCH", "api/settings", "null"),
    ("PATCH", "api/settings", '"x"'),
]


def test_wrong_type_in_any_route_answers_400_and_applies_nothing(served) -> None:
    """interface/entrada-com-tipo-errado: corpo ou campo com tipo errado responde 400 e nada e aplicado."""
    _bridge, app, url = served

    async def _go() -> None:
        async with aiohttp.ClientSession() as session:
            for method, path, raw in _BAD_REQUESTS:
                async with session.request(
                    method, f"{url}{path}", data=raw, headers={"Content-Type": "application/json"}
                ) as r:
                    body = await r.json()
                    assert r.status == 400, (method, path, raw, r.status)
                    assert body["ok"] is False and body["error"], (path, raw)

    _run(_go())
    assert app.calls == []


def test_valid_bodies_still_work_at_the_edges(served) -> None:
    """interface/entrada-com-tipo-errado: o lado valido de cada limite continua aceito."""
    _bridge, app, url = served

    async def _go() -> None:
        async with aiohttp.ClientSession() as session:
            for path, payload in [
                ("api/pit", {"action": "fuel", "liters": 0}),
                ("api/pit", {"action": "fuel", "liters": 42.5}),
                ("api/pit", {"action": "chat", "macro": 1}),
                ("api/pit", {"action": "chat", "macro": 15}),
                ("api/pit", {"action": "chat"}),
                ("api/command", {"text": " box "}),
                ("api/obs/preview", {"enabled": True}),
                ("api/obs/preview", {}),
                ("api/open-url", {"url": "https://youtu.be/abc"}),
                ("api/voices/select", {"voice_id": "piper:x", "preview": False}),
            ]:
                async with session.post(f"{url}{path}", json=payload) as r:
                    assert r.status == 200, (path, payload, await r.text())

    _run(_go())
    done = [c for c in app.calls if c[0] not in ("feed", "race_control")]
    assert done == [
        ("fuel", 0.0),
        ("fuel", 42.5),
        ("macro", 1),
        ("macro", 15),
        ("macro", 1),
        ("command", "box"),
        ("preview", True),
        ("preview", False),
        ("open", "https://youtu.be/abc"),
        ("voice", "piper:x"),
    ]


@pytest.mark.parametrize("error", [ValueError("alerts deve ser um objeto"), TypeError("volume inválido")])
def test_settings_refused_by_the_app_answer_400_with_its_message(served, error: Exception) -> None:
    """interface/entrada-com-tipo-errado: o que o app recusa ao conferir (`alerts: null`, volume infinito) vira 400."""
    _bridge, app, url = served
    app.settings_error = error

    async def _go() -> tuple[int, dict[str, Any], int]:
        async with aiohttp.ClientSession() as session:
            async with session.patch(
                f"{url}api/settings", data='{"alerts": null, "audio": {"volume": 1e999}}',
                headers={"Content-Type": "application/json"},
            ) as r:
                first = (r.status, await r.json())
            # A recusa nao derruba nada: o pedido valido seguinte e atendido
            app.settings_error = None
            async with session.patch(f"{url}api/settings", json={"ui": {"theme": "dark"}}) as r:
                return first[0], first[1], r.status

    status, body, next_status = _run(_go())
    assert status == 400
    assert body == {"ok": False, "error": str(error)}
    assert next_status == 200
    assert app.calls == [("settings", {"ui": {"theme": "dark"}})]


def _obs_server(tmp_path: Path, port: Any) -> OBSOverlayServer:
    server = OBSOverlayServer(lambda: None, port=4747, local_dir=tmp_path / "obs")  # type: ignore[arg-type, return-value]
    server.port = port
    return server


@pytest.mark.parametrize("port", [None, 0, -1, 65536, 70000, True, "4747", 4747.0])
def test_obs_refuses_invalid_port_before_touching_anything(tmp_path: Path, port: Any) -> None:
    """interface/entrada-com-tipo-errado: porta do OBS nula ou fora de 1 a 65535 nao sobe servidor nem regrava pagina."""
    server = _obs_server(tmp_path, port)
    assert server.start() is False
    assert server.is_running is False
    assert not (tmp_path / "obs").exists()


def test_obs_port_limits() -> None:
    """interface/entrada-com-tipo-errado: os dois lados dos limites 1 e 65535."""
    assert [is_valid_obs_port(p) for p in (0, 1, 65535, 65536)] == [False, True, True, False]


def test_obs_bind_out_of_range_is_a_refusal_not_a_crash(tmp_path: Path, monkeypatch) -> None:
    """interface/entrada-com-tipo-errado: o OverflowError do bind tambem vira recusa, sem pagina regravada."""
    monkeypatch.setattr(overlay_server, "is_valid_obs_port", lambda _p: True)
    server = _obs_server(tmp_path, 70000)
    assert server.start() is False
    assert server.is_running is False
    assert not (tmp_path / "obs").exists()


def test_obs_pages_are_rewritten_only_after_the_port_opens(tmp_path: Path) -> None:
    """interface/entrada-com-tipo-errado: porta ocupada nao regrava as paginas locais; porta livre regrava."""
    busy = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    busy.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1) if os.name == "nt" else None
    busy.bind(("127.0.0.1", 0))
    busy.listen(1)
    try:
        server = _obs_server(tmp_path, int(busy.getsockname()[1]))
        assert server.start() is False
        assert server.is_running is False
        assert not (tmp_path / "obs").exists()

        free = _free_port()
        server.port = free
        try:
            assert server.start() is True
            pages = sorted((tmp_path / "obs").glob("*.html"))
            assert len(pages) == 11
            assert all(f"http://127.0.0.1:{free}" in p.read_text(encoding="utf-8") for p in pages)
        finally:
            server.stop(grace_sec=0)
    finally:
        busy.close()


# --- interface/companion-desligado-por-padrao


def test_turning_companion_off_drops_the_lan_connections_already_open(served) -> None:
    """interface/companion-desligado-por-padrao: desligar derruba WebSocket e keep-alive que entraram pela rede."""
    bridge, app, url = served
    lan_port = _free_port()
    app.companion.update(enabled=True, port=lan_port)
    assert bridge.sync_companion_site()["active"] is True
    lan = f"http://127.0.0.1:{lan_port}/"

    async def _go() -> None:
        conn = aiohttp.TCPConnector(limit=1)
        async with aiohttp.ClientSession(connector=conn) as keep, aiohttp.ClientSession() as session:
            async with keep.get(f"{lan}api/companion/info") as r:
                assert r.status == 200
            async with session.ws_connect(f"{lan}ws") as lan_ws, session.ws_connect(f"{url}ws") as local_ws:
                assert (await lan_ws.receive(timeout=3)).type == aiohttp.WSMsgType.TEXT
                assert (await local_ws.receive(timeout=3)).type == aiohttp.WSMsgType.TEXT

                app.companion["enabled"] = False
                info = await asyncio.to_thread(bridge.sync_companion_site)
                assert info["active"] is False

                closed = (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR)
                end = time.monotonic() + 2.0
                got_after = 0
                while True:
                    msg = await lan_ws.receive(timeout=3)
                    if msg.type in closed:
                        break
                    got_after += 1
                    assert time.monotonic() < end, "WebSocket da rede continuou atendido"
                # So o que ja estava no buffer do cliente; antes da correcao chegavam mais de cem em 5 s
                assert got_after < 20

                # Quem entrou pela porta local nao e afetado
                for _ in range(5):
                    assert (await local_ws.receive(timeout=3)).type == aiohttp.WSMsgType.TEXT

            with pytest.raises(aiohttp.ClientError):
                async with keep.get(f"{lan}api/companion/info"):
                    pass
            async with session.get(f"{url}api/companion/info") as r:
                assert r.status == 200

            # Ligar de novo, em outra ordem: volta a atender pela rede
            app.companion["enabled"] = True
            assert (await asyncio.to_thread(bridge.sync_companion_site))["active"] is True
            async with session.ws_connect(f"{lan}ws") as again:
                assert (await again.receive(timeout=3)).type == aiohttp.WSMsgType.TEXT

    _run(_go())
    assert bridge.is_running


def test_request_that_came_by_a_closed_lan_port_is_refused() -> None:
    """interface/companion-desligado-por-padrao: pedido pela porta da rede com o Companion desligado e recusado."""
    bridge = WebUIBridge(_FakeApp(), port=0)  # type: ignore[arg-type]
    bridge.port = 5000

    class _Transport:
        def __init__(self, port: int) -> None:
            self.port = port

        def get_extra_info(self, name: str) -> Any:
            return ("192.168.0.2", self.port) if name == "sockname" else None

        def is_closing(self) -> bool:
            return False

    def _req(port: int) -> Any:
        transport = _Transport(port)
        return SimpleNamespace(transport=transport, remote="192.168.0.9", method="GET", path="/api/state", headers={})

    # Porta que a ponte nunca abriu para a rede nao e julgada aqui
    assert bridge._came_by_closed_lan_port(_req(4780)) is False
    bridge._closed_lan_ports = {4780, 5000}
    assert bridge._came_by_closed_lan_port(_req(5000)) is False
    assert bridge._came_by_closed_lan_port(_req(4780)) is True
    assert bridge._lan_transports == set()

    async def _handler(_request: Any) -> Any:
        raise AssertionError("pedido recusado nao pode chegar a rota")

    resp = _run(bridge._lan_security_middleware(_req(4780), _handler))
    assert resp.status == 403
    assert resp.keep_alive is False

    bridge._lan_port = 4780
    live = _req(4780)
    assert bridge._came_by_closed_lan_port(live) is False
    assert bridge._lan_transports == {live.transport}
    # Trocou de porta: a antiga deixa de valer e a nova atende
    bridge._lan_port = 4790
    assert bridge._came_by_closed_lan_port(_req(4780)) is True
    assert bridge._came_by_closed_lan_port(_req(4790)) is False


# --- interface/bandeja-que-falha-mostra-a-janela


def _tray_app() -> SimpleNamespace:
    return SimpleNamespace(get_public_settings=lambda: {"ui": {}}, voice=None)


def _fake_form(shown: list[str]) -> SimpleNamespace:
    form = SimpleNamespace(IsDisposed=False, InvokeRequired=False, Icon=None, Visible=False)
    form.Show = lambda: shown.append("show")
    return form


@pytest.mark.parametrize("with_form", [True, False])
def test_window_appears_when_the_tray_icon_could_not_be_created(monkeypatch, with_form: bool) -> None:
    """interface/bandeja-que-falha-mostra-a-janela: iniciar minimizado sem bandeja nao deixa o app invisivel."""
    monkeypatch.setitem(sys.modules, "clr", None)  # o import falha, como num Windows sem pythonnet
    shown: list[str] = []
    window = SimpleNamespace(native=_fake_form(shown) if with_form else None, hidden=True)
    ctrl = _DesktopV2TrayController(_tray_app(), start_minimized=True)  # type: ignore[arg-type]

    ctrl.setup_on_ui_thread(window)

    assert ctrl.tray_available is False
    assert window.hidden is False
    assert shown == (["show"] if with_form else [])


def test_window_started_visible_is_left_alone_when_the_tray_fails(monkeypatch) -> None:
    """interface/bandeja-que-falha-mostra-a-janela: sem "iniciar minimizado" nada muda na janela."""
    monkeypatch.setitem(sys.modules, "clr", None)
    shown: list[str] = []
    window = SimpleNamespace(native=_fake_form(shown), hidden=False)
    ctrl = _DesktopV2TrayController(_tray_app(), start_minimized=False)  # type: ignore[arg-type]

    ctrl.setup_on_ui_thread(window)

    assert ctrl.tray_available is False
    assert window.hidden is False
    assert shown == []


@pytest.mark.skipif(os.name != "nt", reason="NotifyIcon do WinForms so existe no Windows")
def test_window_stays_hidden_when_the_tray_icon_was_created() -> None:
    """interface/bandeja-que-falha-mostra-a-janela: com a bandeja criada, iniciar minimizado segue escondendo."""
    shown: list[str] = []
    window = SimpleNamespace(native=_fake_form(shown), hidden=True)
    ctrl = _DesktopV2TrayController(_tray_app(), start_minimized=True)  # type: ignore[arg-type]

    ctrl.setup_on_ui_thread(window)
    try:
        assert ctrl.tray_available is True
        assert window.hidden is True
        assert shown == []
    finally:
        ctrl.dispose()


# --- overlays/obs-some-ao-fechar

_LOOP_HARNESS = """
globalThis.location = {search: ''};
const timers = [];
// So os passos do laco (10 e 350 ms); o prazo do fetch (450/500 ms) fica de fora
globalThis.setTimeout = (fn, ms) => { if (ms < 400) timers.push(fn); return 1; };
globalThis.clearTimeout = () => {};
globalThis.console.error = () => {};
let online = true;
globalThis.fetch = async () => online ? {ok: true, json: async () => ({n: 1})} : {ok: false};
__HELPERS__
const calls = {state: 0, disconnect: 0};
startLoop(
  () => { calls.state += 1; throw new Error('falha ao desenhar'); },
  () => { calls.disconnect += 1; throw new Error('falha ao limpar'); },
  10,
);
const settle = () => new Promise((r) => setImmediate(r));
for (let i = 0; i < 6; i++) {
  await settle();
  if (i === 3) online = false;
  const pending = timers.splice(0);
  for (const fn of pending) fn();
}
await settle();
console.log(JSON.stringify({...calls, scheduled: timers.length}));
"""


@needs_node
def test_obs_page_keeps_asking_for_the_state_after_a_drawing_error() -> None:
    """overlays/obs-some-ao-fechar: erro ao desenhar um quadro nao para o laco; a pagina segue pedindo o estado."""
    script = _LOOP_HARNESS.replace("__HELPERS__", _shared_js_helpers())
    out = subprocess.run(
        [NODE, "--no-warnings", "--input-type=module", "-e", script],
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    # 4 quadros com o servidor no ar e 3 depois que ele some: nenhum erro interrompeu a sequencia
    assert got == {"state": 4, "disconnect": 3, "scheduled": 1}


def test_every_generated_obs_page_carries_the_protected_loop() -> None:
    """overlays/obs-some-ao-fechar: as 11 paginas saem do mesmo laco protegido."""
    for oid, renderer in overlay_server._OVERLAY_RENDERERS.items():
        html = renderer("", "/assets")
        assert "try { onState(st); } catch (e)" in html, oid
        assert "try { onDisconnect(); } catch (e)" in html, oid
