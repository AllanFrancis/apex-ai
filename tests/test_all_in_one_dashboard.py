from __future__ import annotations

import asyncio
from pathlib import Path
import time

import aiohttp

from src.actions.command_router import CommandAction, CommandRouter, UI_TAB_LABELS, VALID_UI_TABS
from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.ui.web_bridge import WebUIBridge, _LAN_ADMIN_ROUTES


def _make_mock_app(tmp_path: Path) -> RaceEngineerApp:
    cfg = load_settings(Path("config/settings.default.yaml"))
    cfg["obs"] = {"enabled": False, "port": 14891}
    cfg["ui"] = {"show_discord_card": False, "theme": "dark", "font_scale": 100}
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


def test_all_in_one_payload_fields_and_pit_timer(tmp_path: Path) -> None:
    app = _make_mock_app(tmp_path)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    app.start(enable_hotkeys=False)
    try:
        for _ in range(40):
            if app.latest_state.connected and len(app.latest_state.standings) >= 2:
                break
            time.sleep(0.05)

        fast = bridge.build_fast_payload()
        assert "current_lap_time_sec" in fast
        assert fast["current_lap_time_sec"] >= 0.0

        st = bridge.build_state_payload()
        assert "car_number" in st["session"]
        assert st["session"]["class_position"] >= 1
        assert st["session"]["class_total"] >= 1
        assert "last_lap_used_l" in st["fuel"]
        assert "race_laps_remaining_est" in st["fuel"]
        assert "fuel_needed_total_l" in st["fuel"]
        assert "fuel_to_add_l" in st["fuel"]
        assert "can_finish_without_pit" in st["fuel"]
        # telemetria/margem-num-campo-so: a margem das telas vai so em margin_laps
        assert "margin_laps" in st["fuel"] and "fuel_margin_laps" not in st["fuel"]
        assert "fuel_time_sec" in st["fuel"]
        assert "current_lap_sec" in st["timing"]
        assert "predicted_lap_sec" in st["timing"]
        assert "predicted_lap_str" in st["timing"]
        assert "session_best_str" in st["timing"]
        assert "class_best_str" in st["timing"]
        assert "pit_stops_count" in st["pit"]
        assert "stint_laps" in st["pit"]
        assert "last_pit_duration_sec" in st["pit"]

        first = st["standings"][0]
        assert "best" in first
        assert "best_sec" in first
        assert "class_pos" in first

        # Simula entrada e saida do pit para validar medicao de duracao
        app.latest_state.pit.on_pit_road = True
        bridge.build_state_payload()
        assert bridge._pit_enter_ts is not None
        bridge._pit_enter_ts -= 18.4
        app.latest_state.pit.on_pit_road = False
        st_after_pit = bridge.build_state_payload()
        assert st_after_pit["pit"]["last_pit_duration_sec"] is not None
        assert st_after_pit["pit"]["last_pit_duration_sec"] >= 18.0
    finally:
        app.stop()


def test_all_in_one_theme_persistence_is_isolated_and_sanitized(tmp_path: Path) -> None:
    app = _make_mock_app(tmp_path)
    pub0 = app.get_public_settings()
    assert pub0["ui"]["theme"] == "dark"
    assert pub0["ui"]["font_scale"] == 100
    assert pub0["ui"]["all_in_one"] == {
        "preset": "oled_hc",
        "font_scale": 100,
        "density": "normal",
        "colors": {},
    }

    updated = app.apply_settings_update(
        {
            "ui": {
                "all_in_one": {
                    "preset": "gt3_amber",
                    "font_scale": 180,  # clamped to 135
                    "density": "compact",
                    "colors": {
                        "bg": "#010203",
                        "text": "not-a-hex",  # rejected
                        "unknown_key": "#ff00ff",  # ignored
                    },
                }
            },
            "_silent": True,
        }
    )
    aio = updated["ui"]["all_in_one"]
    assert aio["preset"] == "gt3_amber"
    assert aio["font_scale"] == 135
    assert aio["density"] == "compact"
    assert aio["colors"] == {"bg": "#010203"}
    # Tema e fonte principais permanecem 100% intocados
    assert updated["ui"]["theme"] == "dark"
    assert updated["ui"]["font_scale"] == 100

    # Preset invalido faz fallback para oled_hc e colors={} limpa overrides
    cleared = app.apply_settings_update(
        {
            "ui": {"all_in_one": {"preset": "inexistente", "font_scale": 50, "colors": {}}},
            "_silent": True,
        }
    )
    assert cleared["ui"]["all_in_one"] == {
        "preset": "oled_hc",
        "font_scale": 85,
        "density": "compact",
        "colors": {},
    }


def test_all_in_one_routes_loopback_and_popout_callback(tmp_path: Path) -> None:
    assert ("POST", "/api/allinone/open-window") in _LAN_ADMIN_ROUTES
    app = _make_mock_app(tmp_path)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    opened: list[str] = []
    bridge.set_allinone_window_callback(lambda u: opened.append(u) or True)
    url = bridge.start()
    try:
        async def _verify() -> None:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{url}allinone") as r:
                    assert r.status in (200, 503)  # 200 quando frontend/dist existe

                async with session.post(f"{url}api/allinone/open-window") as r:
                    assert r.status == 200
                    body = await r.json()
                    assert body == {"ok": True, "mode": "native", "url": "/allinone"}

                async with session.get(f"{url}api/companion/info") as r:
                    assert r.status == 200
                    comp = await r.json()
                    assert comp["local_allinone_url"].endswith("/allinone")
                    assert comp["allinone_url"].endswith("/allinone")

        asyncio.run(_verify())
        assert len(opened) == 1
        assert opened[0].endswith("/allinone")
    finally:
        bridge.stop()


def test_all_in_one_voice_nav_and_ui_static_checks() -> None:
    assert "allinone" in VALID_UI_TABS
    assert UI_TAB_LABELS["allinone"] == "Painel All-in-One"
    assert CommandRouter.parse_local_actions("abre o painel all in one") == [
        CommandAction("navigate_ui", {"tab": "allinone"})
    ]
    assert CommandRouter.parse_local_actions("abre o painel superior") == [
        CommandAction("navigate_ui", {"tab": "allinone"})
    ]

    import re

    aio_tsx = Path("frontend/src/views/AllInOneDashboardView.tsx").read_text(encoding="utf-8")
    assert not re.search(r"\b(Star|Sparkles)\b", aio_tsx)
    assert "--aio-bg" in aio_tsx
    assert "Temas & Cores" in aio_tsx

    themes_ts = Path("frontend/src/views/allInOneThemes.ts").read_text(encoding="utf-8")
    for preset in ("oled_hc", "f1_telemetry", "gt3_amber", "night_red", "paddock_green", "daylight_hc"):
        assert f"id: '{preset}'" in themes_ts

    credits_tsx = Path("frontend/src/views/CreditsView.tsx").read_text(encoding="utf-8")
    assert "Temas e designs alternativos para o Apex AI" in credits_tsx
    assert "p47-app-themes" in credits_tsx
    # Fernando Neto dashboard marcado como implementado
    fn_block = credits_tsx[credits_tsx.index("id: 'fn-dashboard-aio'") : credits_tsx.index("id: 'derikdasb'")]
    assert "status: 'implemented'" in fn_block
