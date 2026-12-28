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
                    assert st["ui"]["theme"] == "dark"
                    assert "preview_mode" in st["obs"]
                    assert len(st["standings"]) >= 1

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
                assert opened_urls == ["https://discord.gg/dFawEuKMbr"]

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
                    assert all(d["available"] for d in demos["demos"])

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
                    assert "#5" in d_ch["message"]

                ws_url = url.replace("http://", "ws://") + "ws"
                async with session.ws_connect(ws_url) as ws:
                    got_types: set[str] = set()
                    for _ in range(8):
                        msg = await asyncio.wait_for(ws.receive_json(), timeout=3.0)
                        got_types.add(msg.get("type", ""))
                        if {"state", "fast"}.issubset(got_types):
                            break
                    assert {"state", "fast"}.issubset(got_types)

        asyncio.run(_verify())
    finally:
        bridge.stop()
        app.stop()
