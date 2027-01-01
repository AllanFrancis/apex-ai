from __future__ import annotations

import asyncio
from pathlib import Path
import time

import aiohttp

from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.ui.web_bridge import WebUIBridge


def _make_mock_app(tmp_path: Path) -> RaceEngineerApp:
    cfg = load_settings(Path("config/settings.default.yaml"))
    cfg["obs"] = {"enabled": False, "port": 14890}
    cfg["ui"] = {"show_discord_card": False}
    app = RaceEngineerApp(
        settings=cfg,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    app.lap_analyzer.store.mock_dir = tmp_path / "mock_sessions"
    app.session_store.mock_dir = tmp_path / "mock_sessions"
    app._fallback_radio_log = tmp_path / "fallback_radio.jsonl"
    return app


def test_web_bridge_rest_assets_and_websocket(tmp_path: Path, monkeypatch) -> None:
    opened_urls: list[str] = []
    monkeypatch.setattr("src.ui.web_bridge.webbrowser.open", lambda u: opened_urls.append(u) or True)

    app = _make_mock_app(tmp_path)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    app.start(enable_hotkeys=False)
    url = bridge.start()
    try:
        for _ in range(30):
            if app.latest_state.connected:
                break
            time.sleep(0.05)

        async def _verify() -> None:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{url}api/state") as r:
                    assert r.status == 200
                    st = await r.json()
                    assert st["type"] == "state"
                    assert st["session"]["connected"] is True
                    assert st["session"]["car_category"] == "gt"
                    assert st["ui"]["theme"] == "dark"
                    assert st["ui"]["v2_video_watched"] is False
                    assert st["ui"]["v2_tour_completed"] is False
                    assert st["ui_nav"]["tab"] == "pitwall"
                    assert st["voice"]["volume"] == 100
                    assert st["voice"]["active_voice_id"] == "piper:pt_BR-faber-medium"
                    assert "wind_vel_kph" in st["weather"]
                    assert "preview_mode" in st["obs"]
                    assert len(st["standings"]) >= 1

                async with session.patch(f"{url}api/settings", json={"ui": {"v2_video_watched": True}, "_silent": True}) as r:
                    assert r.status == 200
                    p_vid = await r.json()
                    assert p_vid["settings"]["ui"]["v2_video_watched"] is True

                async with session.patch(f"{url}api/settings", json={"ui": {"v2_tour_completed": True}, "_silent": True}) as r:
                    assert r.status == 200
                    p_tour = await r.json()
                    assert p_tour["settings"]["ui"]["v2_tour_completed"] is True

                async with session.get(f"{url}api/voices") as r:
                    assert r.status == 200
                    vdata = await r.json()
                    assert len(vdata["voices"]) == 9  # voz/voz-helena-offline
                    assert any(v["id"] == "piper:pt_BR-faber-medium" and v["installed"] for v in vdata["voices"])

                async with session.post(f"{url}api/voices/select", json={"voice_id": "edge:pt-BR-FranciscaNeural"}) as r:
                    assert r.status == 200
                    vsel = await r.json()
                    assert vsel["ok"] is True
                    assert vsel["settings"]["audio"]["active_voice_id"] == "edge:pt-BR-FranciscaNeural"

                async with session.post(f"{url}api/voices/select", json={"voice_id": "voz_inexistente"}) as r:
                    assert r.status == 400

                async with session.post(f"{url}api/command", json={"text": "apex eu queria ver o mapa no programa"}) as r:
                    assert r.status == 200
                    nav_d = await r.json()
                    assert nav_d["state"]["ui_nav"]["tab"] == "grid"
                    assert nav_d["state"]["ui_nav"]["seq"] >= 1

                async with session.post(f"{url}api/command", json={"text": "aumenta o volume para 50%"}) as r:
                    assert r.status == 200
                    vol_d = await r.json()
                    assert vol_d["state"]["voice"]["volume"] == 50

                async with session.patch(f"{url}api/settings", json={"ui": {"theme": "light"}, "_silent": True}) as r:
                    assert r.status == 200
                    patched = await r.json()
                    assert patched["settings"]["ui"]["theme"] == "light"

                async with session.post(f"{url}api/obs/preview", json={"enabled": True}) as r:
                    assert r.status == 200
                    pv = await r.json()
                    assert pv["preview_mode"] is True

                async with session.post(f"{url}api/open-url", json={"url": "https://evil.example/hack"}) as r:
                    assert r.status == 400
                async with session.post(f"{url}api/open-url", json={"url": "https://discord.gg/dFawEuKMbr"}) as r:
                    assert r.status == 200
                async with session.post(f"{url}api/open-url", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}) as r:
                    assert r.status == 200
                async with session.post(f"{url}api/open-url", json={"url": "https://youtu.be/dQw4w9WgXcQ"}) as r:
                    assert r.status == 200
                async with session.post(f"{url}api/open-url", json={"url": "https://www.youtube.com/evil"}) as r:
                    assert r.status == 400
                assert opened_urls == [
                    "https://discord.gg/dFawEuKMbr",
                    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "https://youtu.be/dQw4w9WgXcQ",
                ]

                async with session.get(f"{url}api/settings") as r:
                    assert r.status == 200
                    cfg = await r.json()
                    assert "voice" in cfg and "audio" in cfg

                async with session.get(f"{url}api/devices") as r:
                    assert r.status == 200
                    devs = await r.json()
                    assert "inputs" in devs and "outputs" in devs

                async with session.get(f"{url}api/help/demos") as r:
                    assert r.status == 200
                    demos = await r.json()
                    assert len(demos["demos"]) == 11
                    assert all("/api/help/demos/" in d["url"] and "/audio?v=" in d["url"] for d in demos["demos"])
                    # interface/ajuda-exemplos-atendidos e ajuda-numeros-da-lista: comandos e nomes vêm junto
                    assert [g["id"] for g in demos["groups"]] == ["box", "undo", "overlays", "voice", "questions", "ai"]
                    assert len(demos["facts"]["overlays"]) == 11 and "Frente & Trás" in demos["facts"]["overlays"]

                class _FakeTTS:
                    def __init__(self, voice_name: str, marker: bytes) -> None:
                        self.voice_name = voice_name
                        self.sample_rate = 22050
                        self.speed = 1.18
                        self.is_configured = True
                        self._marker = marker
                        self.calls = 0

                    def synthesize_pcm(self, text: str) -> bytes:
                        self.calls += 1
                        self.texts = [*getattr(self, "texts", []), text]
                        return self._marker

                orig_tts = app.tts
                try:
                    t1 = _FakeTTS("pt_BR-faber-medium", b"\x00\x01" * 100)
                    app.tts = t1
                    # interface/ajuda-demonstracao-fala-real: com voz, todos disponíveis; o áudio fala o texto listado
                    async with session.get(f"{url}api/help/demos") as r:
                        listed = {d["id"]: d for d in (await r.json())["demos"]}
                    assert all(d["available"] for d in listed.values())
                    from src.audio.alerts import PHRASE_BOOK, phrase_versions

                    fuel_versions = [v.format(voltas="três voltas") for v in phrase_versions("fuel_low", PHRASE_BOOK.style)]
                    assert listed["offline_fuel_low"]["text"] in fuel_versions
                    async with session.get(f"{url}api/help/demos/offline_fuel_low/audio") as r:
                        assert r.status == 200
                        assert r.content_type == "audio/wav"
                        wav1 = await r.read()
                        assert wav1[:4] == b"RIFF" and b"WAVE" in wav1[:16]
                    assert t1.calls == 1
                    assert t1.texts == [listed["offline_fuel_low"]["text"]]
                    # outra lista no mesmo estilo (outra aba, o celular) não troca a frase de quem já listou
                    async with session.get(f"{url}api/help/demos") as r:
                        again = {d["id"]: d["text"] for d in (await r.json())["demos"]}
                    assert again == {k: d["text"] for k, d in listed.items()}

                    t2 = _FakeTTS("pt_BR-cadu-medium", b"\x00\x02" * 120)
                    app.tts = t2
                    app.audio.radio_filter = False
                    async with session.get(f"{url}api/help/demos/offline_fuel_low/audio") as r:
                        assert r.status == 200
                        wav2 = await r.read()
                        assert wav2[:4] == b"RIFF" and wav2 != wav1
                    assert t2.calls == 1

                    async with session.get(f"{url}api/help/demos/inexistente/audio") as r:
                        assert r.status == 404

                    # sem voz configurada não há gravação pronta: indisponível na lista e 503 no áudio
                    t2.is_configured = False
                    async with session.get(f"{url}api/help/demos") as r:
                        assert not any(d["available"] for d in (await r.json())["demos"])
                    async with session.get(f"{url}api/help/demos/offline_fuel_tires/audio") as r:
                        assert r.status == 503
                finally:
                    app.tts = orig_tts

                async with session.get(f"{url}assets/branding/apex_ai_logo.png") as r:
                    assert r.status == 200
                    raw = await r.read()
                    assert len(raw) > 1000

                async with session.post(f"{url}api/command", json={"text": "quanto combustivel eu tenho?"}) as r:
                    assert r.status == 200
                    data = await r.json()
                    assert data["ok"] is True
                    assert any("combustivel" in f["text"].lower() for f in data["state"]["feed"])

                async def _wait_state(pred) -> dict:
                    for _ in range(20):
                        async with session.get(f"{url}api/state") as r:
                            assert r.status == 200
                            st_now = await r.json()
                            if pred(st_now):
                                return st_now
                        await asyncio.sleep(0.03)
                    raise AssertionError("Estado esperado nao apareceu no mock telemetry loop")

                async with session.post(f"{url}api/pit", json={"action": "clear"}) as r:
                    assert r.status == 200
                st_clr = await _wait_state(lambda s: s["pit"]["scheduled"]["has_any_service"] is False)
                assert st_clr["pit"]["scheduled"]["has_any_service"] is False

                async with session.post(f"{url}api/pit", json={"action": "tires_all"}) as r:
                    assert r.status == 200
                st_t = await _wait_state(lambda s: len(s["pit"]["scheduled"]["tires"]) == 4)
                assert len(st_t["pit"]["scheduled"]["tires"]) == 4

                async with session.post(f"{url}api/pit", json={"action": "fuel", "liters": 42}) as r:
                    assert r.status == 200
                st_f = await _wait_state(
                    lambda s: s["pit"]["scheduled"]["fuel_enabled"] is True and s["pit"]["scheduled"]["fuel_liters"] == 42.0
                )
                assert st_f["pit"]["scheduled"]["fuel_liters"] == 42.0

                async with session.post(f"{url}api/pit", json={"action": "tires_front"}) as r:
                    assert r.status == 200
                st_tf = await _wait_state(lambda s: s["pit"]["scheduled"]["tires"] == ["LF", "RF"])
                assert st_tf["pit"]["scheduled"]["tires"] == ["LF", "RF"]

                async with session.post(f"{url}api/pit", json={"action": "windshield"}) as r:
                    assert r.status == 200
                st_ws = await _wait_state(lambda s: s["pit"]["scheduled"]["windshield_tearoff"] is True)
                assert st_ws["pit"]["scheduled"]["windshield_tearoff"] is True

                async with session.post(f"{url}api/pit", json={"action": "fast_repair"}) as r:
                    assert r.status == 200
                st_fr = await _wait_state(lambda s: s["pit"]["scheduled"]["fast_repair"] is True)
                assert st_fr["pit"]["scheduled"]["fast_repair"] is True

                async with session.post(f"{url}api/pit", json={"action": "chat", "macro": 5}) as r:
                    assert r.status == 200
                    d_ch = await r.json()
                    assert "nº 5" in d_ch["message"]

                ws_url = url.replace("http://", "ws://") + "ws"
                async with session.ws_connect(ws_url) as ws:
                    got_types: set[str] = set()
                    for _ in range(8):
                        msg = await asyncio.wait_for(ws.receive_json(), timeout=3.0)
                        t = msg.get("type", "")
                        if t == "fast":
                            assert "output_rms" in msg
                        got_types.add(t)
                        if {"state", "fast"}.issubset(got_types):
                            break
                    assert {"state", "fast"}.issubset(got_types)

        asyncio.run(_verify())
    finally:
        bridge.stop()
        app.stop()


def test_font_scale_and_companion_lan_security(tmp_path: Path, monkeypatch) -> None:
    app = _make_mock_app(tmp_path)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    app.start(enable_hotkeys=False)
    url = bridge.start()
    try:
        for _ in range(30):
            if app.latest_state.connected:
                break
            time.sleep(0.05)

        async def _verify() -> None:
            async with aiohttp.ClientSession() as session:
                # Escala de fonte: clamp 85..135
                async with session.patch(f"{url}api/settings", json={"ui": {"font_scale": 200}, "_silent": True}) as r:
                    assert r.status == 200
                    d = await r.json()
                    assert d["settings"]["ui"]["font_scale"] == 135
                async with session.patch(f"{url}api/settings", json={"ui": {"font_scale": 50}, "_silent": True}) as r:
                    assert r.status == 200
                    d = await r.json()
                    assert d["settings"]["ui"]["font_scale"] == 85
                async with session.patch(f"{url}api/settings", json={"ui": {"font_scale": 115}, "_silent": True}) as r:
                    assert r.status == 200
                    d = await r.json()
                    assert d["settings"]["ui"]["font_scale"] == 115

                # State broadcast nunca vaza PIN e expoe fast car_left_right / rpm_pct
                st = bridge.build_state_payload()
                assert st["ui"]["font_scale"] == 115
                assert "pin" not in st["companion"]
                fast = bridge.build_fast_payload()
                assert "car_left_right" in fast and "rpm_pct" in fast

                # Rotas SPA /dash e /focus respondem (200 se build existir, 503 caso contrario)
                for route in ("dash", "focus"):
                    async with session.get(f"{url}{route}") as r:
                        assert r.status in (200, 503)

                # Info local retorna PIN quando controles habilitados
                async with session.get(f"{url}api/companion/info") as r:
                    assert r.status == 200
                    info = await r.json()
                    assert info["enabled"] is False
                    assert "pin" in info

                # Habilitar controles gera PIN de 4 digitos automaticamente
                async with session.patch(
                    f"{url}api/settings",
                    json={"companion": {"allow_controls": True}, "_silent": True},
                ) as r:
                    assert r.status == 200
                    d_ctrl = await r.json()
                    pin = d_ctrl["settings"]["companion"]["pin"]
                    assert len(pin) == 4 and pin.isdigit()

                # Regenerar PIN funciona via loopback
                async with session.post(f"{url}api/companion/regenerate-pin") as r:
                    assert r.status == 200
                    regen = await r.json()
                    assert len(regen["pin"]) == 4 and regen["pin"].isdigit()
                    active_pin = regen["pin"]

            # Simula cliente LAN (nao-loopback) direto no TestClient da aiohttp app
            from aiohttp.test_utils import TestClient, TestServer

            monkeypatch.setattr("src.ui.web_bridge.is_loopback_remote", lambda _remote: False)
            wapp = bridge._create_aiohttp_app()
            async with TestClient(TestServer(wapp)) as cli:
                # Admin endpoints sempre bloqueados (403)
                r = await cli.get("/api/settings")
                assert r.status == 403
                r = await cli.patch("/api/settings", json={"ui": {"theme": "light"}})
                assert r.status == 403
                r = await cli.post("/api/companion/regenerate-pin")
                assert r.status == 403
                r = await cli.post("/api/open-url", json={"url": "https://discord.gg/dFawEuKMbr"})
                assert r.status == 403

                # /api/companion/info na LAN nunca expoe PIN
                r = await cli.get("/api/companion/info")
                assert r.status == 200
                lan_info = await r.json()
                assert "pin" not in lan_info
                assert lan_info["pin_required"] is True

                # Controle com allow_controls=True sem PIN / PIN errado -> 403
                r = await cli.post("/api/pit", json={"action": "clear"})
                assert r.status == 403
                assert (await r.json()).get("pin_required") is True
                r = await cli.post("/api/pit", json={"action": "clear"}, headers={"X-Apex-Pin": "0000" if active_pin != "0000" else "9999"})
                assert r.status == 403

                # Controle com PIN valido -> 200
                r = await cli.post("/api/pit", json={"action": "clear"}, headers={"X-Apex-Pin": active_pin})
                assert r.status == 200

                # Modo somente leitura bloqueia ate com PIN valido -> 403
                app.apply_settings_update({"companion": {"allow_controls": False}, "_silent": True})
                r = await cli.post("/api/pit", json={"action": "clear"}, headers={"X-Apex-Pin": active_pin})
                assert r.status == 403
                assert (await r.json()).get("read_only") is True

                # Reset de overlays e rota administrativa (403 na LAN)
                r = await cli.post("/api/overlays/reset")
                assert r.status == 403

        asyncio.run(_verify())
    finally:
        bridge.stop()
        app.stop()


def test_overlay_reset_endpoint_and_host_state_mapping(tmp_path: Path) -> None:
    from src.telemetry.state import RaceState
    from src.ui.overlay_host import apply_bridge_messages_to_state

    app = _make_mock_app(tmp_path)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    app.start(enable_hotkeys=False)
    url = bridge.start()
    try:
        for _ in range(30):
            if app.latest_state.connected:
                break
            time.sleep(0.05)

        async def _verify() -> None:
            async with aiohttp.ClientSession() as session:
                async with session.patch(
                    f"{url}api/settings",
                    json={"overlays": {"scale": 1.3, "standings": {"enabled": True, "x": 3800, "y": 2100}}, "_silent": True},
                ) as r:
                    assert r.status == 200

                async with session.post(f"{url}api/overlays/reset") as r:
                    assert r.status == 200
                    data = await r.json()
                    assert data["ok"] is True
                    assert data["overlays_reset_seq"] >= 1
                    assert data["overlays"]["scale"] == 1.0
                    assert data["overlays"]["opacity"] == 0.95
                    assert data["overlays"]["standings"]["x"] is None
                    assert data["overlays"]["standings"]["y"] is None

                async with session.get(f"{url}api/state") as r:
                    assert r.status == 200
                    st_msg = await r.json()
                    assert st_msg["overlays_reset_seq"] >= 1

                fast_msg = bridge.build_fast_payload()
                rebuilt = RaceState()
                apply_bridge_messages_to_state(rebuilt, st_msg)
                apply_bridge_messages_to_state(rebuilt, fast_msg)
                assert rebuilt.connected is True
                assert rebuilt.is_on_track == fast_msg["is_on_track"]
                assert len(rebuilt.standings) == len(st_msg["standings"])
                assert len(rebuilt.relative) == len(st_msg["relative"])
                assert rebuilt.fuel.level_l == st_msg["fuel"]["level_l"]
                assert rebuilt.car_left_right == fast_msg["car_left_right"]
                assert rebuilt.inputs.throttle == fast_msg["throttle"]

        asyncio.run(_verify())
    finally:
        bridge.stop()
        app.stop()


def test_overlay_manager_offscreen_guard() -> None:
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from src.ui.desktop.overlays import OverlayManager

    qa = QApplication.instance() or QApplication([])
    _ = qa
    assert OverlayManager._is_rect_visible_on_any_screen(100, 100, 200, 120) is True
    assert OverlayManager._is_rect_visible_on_any_screen(25000, 25000, 200, 120) is False
