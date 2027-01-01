from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
from urllib.request import urlopen

import pytest

from src.actions.command_router import OVERLAY_LABELS, VALID_OVERLAY_IDS, CommandRouter
from src.main import _ALL_OVERLAY_IDS
from src.obs.overlay_server import OBS_OVERLAY_SPECS, OBSOverlayServer, _OVERLAY_RENDERERS
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import PitState, RaceState, RivalInfo, TimingState
from src.telemetry.track_map import TrackMapBuilder, find_track_preset
from src.ui.overlay_host import apply_bridge_messages_to_state
from src.ui.web_bridge import WebUIBridge

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_rival(
    car_idx: int,
    name: str,
    car_num: str,
    pos: int,
    class_id: int,
    class_name: str,
    class_color: str,
    class_pos: int,
    irating: int = 2000,
    is_player: bool = False,
    gap_to_player: float | None = None,
    lap_dist_pct: float = 0.25,
) -> RivalInfo:
    return RivalInfo(
        car_idx=car_idx,
        driver_name=name,
        car_number=car_num,
        position=pos,
        irating=irating,
        last_lap_time_sec=92.5,
        gap_to_player_sec=gap_to_player,
        lap_dist_pct=lap_dist_pct,
        on_pit_road=False,
        is_player=is_player,
        class_position=class_pos,
        car_class_id=class_id,
        car_class_name=class_name,
        car_class_color=class_color,
        car_screen_name=class_name,
        license_letter="B",
        license_str="B 3.4",
    )


def test_popular_track_presets_and_lap1_recording_wrap(tmp_path: Path) -> None:
    builder = TrackMapBuilder(cache_dir=tmp_path / "maps")
    for track_name in (
        "Sebring International Raceway",
        "Autodromo Nazionale Monza",
        "Circuit de Spa-Francorchamps",
        "Interlagos GP",
        "Okayama International Circuit",
        "Virginia International Raceway",
        "Lime Rock Park",
    ):
        pts = find_track_preset(track_name)
        assert pts is not None, f"Preset ausente para {track_name}"
        assert len(pts) == 200
        tm = builder.get_map(track_name)
        assert tm is not None
        assert tm.is_preset is True
        assert len(tm.points) == 200

    # Gravação da 1ª volta começando no meio da pista (dist_pct=0.42), cruzando S/F sem descartar out-lap
    track = "Sebring International Raceway"
    n_steps = 120
    radius = 120.0
    dt = 0.20
    circumference = 2.0 * math.pi * radius
    speed_ms = circumference / (n_steps * dt)
    start_dist = 0.42
    saved = None
    saw_progress = False

    for i in range(n_steps + 4):
        angle = 2.0 * math.pi * (i / n_steps)
        dist = (start_dist + (i / n_steps)) % 1.0
        st = RaceState(
            connected=True,
            source="iracing",
            is_on_track=True,
            track_name=track,
            timestamp_sec=10.0 + i * dt,
            speed_kph=max(60.0, speed_ms * 3.6),
            velocity_x=speed_ms,
            velocity_y=0.0,
            yaw_rad=angle,
            timing=TimingState(lap_dist_pct=dist, current_lap=1),
            pit=PitState(on_pit_road=False),
        )
        res = builder.ingest_state(st)
        prog = builder.get_recording_progress()
        if 1 <= prog <= 99:
            saw_progress = True
        if res is not None and not res.is_preset:
            saved = res
            break

    assert saw_progress is True
    assert saved is not None
    assert saved.is_preset is False
    assert len(saved.points) == 200
    assert builder.get_recording_progress() == 0
    reloaded = builder.get_map(track)
    assert reloaded is not None and reloaded.is_preset is False


def test_gap_rivals_registration_and_command_router() -> None:
    assert "gap_rivals" in _ALL_OVERLAY_IDS
    assert "gap_rivals" in VALID_OVERLAY_IDS
    assert "gap_rivals" in OVERLAY_LABELS
    assert any(spec[0] == "gap_rivals" for spec in OBS_OVERLAY_SPECS)
    assert "gap_rivals" in _OVERLAY_RENDERERS

    applied: list[dict] = []

    def _overlay_handler(patch: dict) -> None:
        applied.append(patch)

    router = CommandRouter()
    res = router.try_handle_local(
        "ativar overlay frente e tras",
        RaceState(connected=True),
        None,
        overlay_handler=_overlay_handler,
    )
    assert res.handled is True
    assert applied, "Esperava patch de overlay"
    ov_patch = applied[-1]
    assert ov_patch.get("gap_rivals", {}).get("enabled") is True
    assert "delta_bar" not in ov_patch


def test_qt_gap_rivals_multiclass_standings_and_compact_license_pill() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from src.ui.desktop.bo2_widgets import Bo2StandingsWidget
    from src.ui.desktop.extra_overlays import GapRivalsWidget
    from src.ui.desktop.flags import draw_license_irating_pill
    from src.ui.desktop.overlays import OverlayManager

    _app = QApplication.instance() or QApplication([])

    # GapRivalsWidget pick ahead/behind + preview render
    gap_w = GapRivalsWidget()
    gap_w.resize(340, 96)
    p1 = _make_rival(1, "Ahead Close", "7", 1, 2, "GT3", "#38bdf8", 1, gap_to_player=0.65)
    p2 = _make_rival(2, "Ahead Far", "8", 2, 2, "GT3", "#38bdf8", 2, gap_to_player=4.20)
    me = _make_rival(3, "Player", "39", 3, 2, "GT3", "#38bdf8", 3, is_player=True, gap_to_player=0.0)
    b1 = _make_rival(4, "Behind Close", "12", 4, 2, "GT3", "#38bdf8", 4, gap_to_player=-1.15)
    b2 = _make_rival(5, "Behind Far", "19", 5, 2, "GT3", "#38bdf8", 5, gap_to_player=-5.50)
    st = RaceState(connected=True, is_on_track=True, standings=[p1, p2, me, b1, b2], relative=[p2, p1, me, b1, b2])
    ahead, behind = GapRivalsWidget._pick_on_track(st)
    assert ahead is not None and ahead.car_idx == 1
    assert behind is not None and behind.car_idx == 4
    gap_w.set_preview_mode(True)
    img = QImage(340, 96, QImage.Format.Format_ARGB32)
    gap_w.render(img)

    # OverlayManager registra gap_rivals
    mgr = OverlayManager(get_state=lambda: st, initial_config={"locked": True})
    assert "gap_rivals" in mgr.windows

    # Bo2StandingsWidget multiclasse: cabeçalho com SOF, Top 3 de outras classes e jogador visível
    grid = [
        _make_rival(10, "LMP A", "1", 1, 100, "LMP3", "#f59e0b", 1, irating=2800),
        _make_rival(11, "LMP B", "2", 2, 100, "LMP3", "#f59e0b", 2, irating=2400),
        _make_rival(12, "LMP C", "3", 3, 100, "LMP3", "#f59e0b", 3, irating=2200),
        _make_rival(13, "LMP D", "4", 4, 100, "LMP3", "#f59e0b", 4, irating=1900),
        _make_rival(20, "GT3 A", "20", 5, 200, "GT3", "#38bdf8", 1, irating=2600),
        _make_rival(21, "GT3 B", "21", 6, 200, "GT3", "#38bdf8", 2, irating=2500),
        _make_rival(22, "GT3 C", "22", 7, 200, "GT3", "#38bdf8", 3, irating=2300),
        _make_rival(30, "M2 A", "30", 8, 300, "BMW M2", "#ec4899", 1, irating=1800),
        _make_rival(31, "M2 Me", "39", 9, 300, "BMW M2", "#ec4899", 2, irating=1600, is_player=True),
    ]
    st_w = Bo2StandingsWidget(compact=False, max_rows=8)
    items = st_w._build_multiclass_items(grid, max_rows=8)
    headers = [it for it in items if isinstance(it, dict) and it.get("kind") == "class_header"]
    assert len(headers) >= 2
    assert all("sof" in h and isinstance(h["sof"], int) and h["sof"] >= 100 for h in headers)
    lmp_rows = [it for it in items if isinstance(it, RivalInfo) and it.car_class_id == 100]
    assert 1 <= len(lmp_rows) <= 3
    assert any(isinstance(it, RivalInfo) and it.is_player for it in items)

    # Licença compacta para IA (irating=0 ou None => "R --", sem "R0.0 -.-k")
    pill_img = QImage(90, 24, QImage.Format.Format_ARGB32)
    pill_img.fill(0)
    p = QPainter(pill_img)
    try:
        draw_license_irating_pill(p, QRectF(2, 2, 84, 18), "R", "R 0.0", 0, None, 10)
        draw_license_irating_pill(p, QRectF(2, 2, 84, 18), "B", "B 3.4", 2150, 14, 10)
    finally:
        p.end()

    # Garante que draw_license_irating_pill emite "R --" quando sem iRating
    drawn_texts: list[str] = []
    real_draw = QPainter.drawText

    def _spy(self, *args, **kwargs):
        if args and isinstance(args[-1], str):
            drawn_texts.append(args[-1])
        return real_draw(self, *args, **kwargs)

    from unittest.mock import patch

    with patch.object(QPainter, "drawText", _spy):
        p2 = QPainter(pill_img)
        try:
            draw_license_irating_pill(p2, QRectF(2, 2, 84, 18), "R", "R 0.0", None, None, 10)
        finally:
            p2.end()
    assert "R --" in drawn_texts


def test_web_bridge_track_cars_and_overlay_host_30hz_update(tmp_path: Path) -> None:
    from src.main import RaceEngineerApp
    from src.telemetry.monitor import load_settings

    settings = load_settings(REPO_ROOT / "config" / "settings.default.yaml")
    settings.setdefault("obs", {})["enabled"] = False
    settings.setdefault("companion", {})["enabled"] = False
    settings.setdefault("voice", {})["enabled"] = False
    app = RaceEngineerApp(
        settings=settings,
        config_path=tmp_path / "settings.yaml",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
        env_path=tmp_path / ".env",
    )
    mock = MockTelemetryClient()
    state = mock.read_state()
    state.relative = [
        _make_rival(1, "Lead", "3", 1, 10, "GT3", "#38bdf8", 1, lap_dist_pct=0.31234),
        _make_rival(2, "Player", "39", 2, 10, "GT3", "#38bdf8", 2, is_player=True, lap_dist_pct=0.25678),
    ]
    state.standings = list(state.relative)
    app._latest_state = state

    bridge = WebUIBridge(app=app)
    fast = bridge.build_fast_payload()
    assert "track_cars" in fast
    assert [1, 0.3123] in fast["track_cars"]
    assert [2, 0.2568] in fast["track_cars"]

    # Valida build_state_payload inclui track_map_progress
    full_state = bridge.build_state_payload()
    assert isinstance(full_state.get("track_map_progress"), int)
    assert 0 <= full_state["track_map_progress"] <= 99

    # Valida apply_bridge_messages_to_state atualiza lap_dist_pct in-place no fast payload
    target = RaceState(
        connected=True,
        is_on_track=True,
        standings=[_make_rival(1, "Lead", "3", 1, 10, "GT3", "#38bdf8", 1, lap_dist_pct=0.10)],
        relative=[_make_rival(1, "Lead", "3", 1, 10, "GT3", "#38bdf8", 1, lap_dist_pct=0.10)],
    )
    apply_bridge_messages_to_state(target, {"type": "fast", "connected": True, "is_on_track": True, "track_cars": [[1, 0.4488]]})
    assert target.standings[0].lap_dist_pct == pytest.approx(0.4488)
    assert target.relative[0].lap_dist_pct == pytest.approx(0.4488)


def test_obs_multiclass_preview_and_gap_rivals_html(tmp_path: Path) -> None:
    srv = OBSOverlayServer(get_state=lambda: RaceState(connected=False), port=14793, local_dir=tmp_path / "obs")
    assert srv.start(sync_files=False) is True
    try:
        with urlopen("http://127.0.0.1:14793/api/state?preview=1", timeout=3.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        classes = {r.get("class_name") for r in payload.get("standings", []) if r.get("class_name")}
        assert len(classes) >= 3
        assert payload.get("rejoin_active") is True

        with urlopen("http://127.0.0.1:14793/overlay/gap_rivals?preview=1", timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
        assert resp.status == 200
        assert "startLoop" in html
        assert "AbortController" in html
        assert "FRENTE" in html.upper()
    finally:
        srv.stop()


def test_frontend_static_contracts_v210() -> None:
    ov_txt = (REPO_ROOT / "frontend/src/views/OverlaysObsView.tsx").read_text(encoding="utf-8")
    assert "gap_rivals" in ov_txt
    assert "11 overlays" in ov_txt

    credits_txt = (REPO_ROOT / "frontend/src/views/CreditsView.tsx").read_text(encoding="utf-8")
    assert re.search(r"id:\s*'fn-visual-overlays-aio'[\s\S]{0,400}status:\s*'implemented'", credits_txt)
    assert re.search(r"id:\s*'gd-gap-overlay'[\s\S]{0,400}status:\s*'implemented'", credits_txt)

    map_txt = (REPO_ROOT / "frontend/src/components/TrackMapCanvas.tsx").read_text(encoding="utf-8")
    assert "requestAnimationFrame" in map_txt
    assert "track_cars" in map_txt

    for rel in (
        "frontend/src/views/AllInOneDashboardView.tsx",
        "frontend/src/views/OverlaysObsView.tsx",
        "frontend/src/views/CreditsView.tsx",
        "frontend/src/views/HelpView.tsx",
        "frontend/src/components/TrackMapCanvas.tsx",
        "frontend/src/views/PitWallView.tsx",
        "frontend/src/views/GridMapView.tsx",
        "frontend/src/views/FocusModeView.tsx",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"\b(Star|Sparkles)\b", txt), f"Ícone proibido em {rel}"

    aio_txt = (REPO_ROOT / "frontend/src/views/AllInOneDashboardView.tsx").read_text(encoding="utf-8")
    assert "setProperty('--font-scale'" in aio_txt
    assert "pitGhostPosRef" in map_txt
    assert "pit_exit_pct" in map_txt

    help_txt = (REPO_ROOT / "frontend/src/views/HelpView.tsx").read_text(encoding="utf-8")
    assert "${overlayNames.length} overlays" in help_txt  # interface/ajuda-numeros-da-lista
    assert "Groq Whisper Turbo" in help_txt


def test_wheel_catalog_detection_svg_assets_and_apex_overlay_heights(tmp_path: Path) -> None:
    from src.input.wheel_catalog import (
        DEFAULT_WHEEL_MODEL_ID,
        WHEEL_CATALOG,
        get_wheel_image_path,
        match_wheel_from_controllers,
        resolve_wheel_model,
    )

    assert len(WHEEL_CATALOG) >= 11
    for spec in WHEEL_CATALOG:
        p = get_wheel_image_path(spec.model_id)
        assert p.is_file(), f"PNG ausente para {spec.model_id}"
        assert p.read_bytes().startswith(b"\x89PNG")

    # Match por VID:PID (Logitech G920)
    m_g920 = match_wheel_from_controllers([{"vid": "046d", "pid": "c262", "name": "Logitech G920 Driving Force"}])
    assert m_g920["model_id"] == "logitech_g920" and m_g920["detected"] is True

    # Match por nome (MOZA KS, Simagic GT Neo)
    assert match_wheel_from_controllers([{"name": "MOZA KS Steering Wheel"}])["model_id"] == "moza_ks"
    assert match_wheel_from_controllers([{"name": "Simagic GT Neo"}])["model_id"] == "simagic_gt"

    # Fallback quando nenhum volante está conectado
    fb = match_wheel_from_controllers([])
    assert fb["model_id"] == DEFAULT_WHEEL_MODEL_ID and fb["detected"] is False
    assert resolve_wheel_model("logitech_g920") == "logitech_g920"

    # OBS serve /assets/wheels/logitech_g920.png com MIME image/png
    srv = OBSOverlayServer(get_state=lambda: RaceState(connected=False), port=14794, local_dir=tmp_path / "obs")
    assert srv.start(sync_files=False) is True
    try:
        with urlopen("http://127.0.0.1:14794/assets/wheels/logitech_g920.png", timeout=3.0) as resp:
            assert resp.status == 200
            assert "image/png" in (resp.headers.get("Content-Type") or "")
            assert resp.read().startswith(b"\x89PNG")
    finally:
        srv.stop()

    # ApexAIOverlayWidget com alturas compactas por card + Pit Exit fast update
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    from src.ui.desktop.extra_overlays import ApexAIOverlayWidget
    from src.ui.desktop.inputs_widget import InputsTelemetryWidget

    _app = QApplication.instance() or QApplication([])
    ax = ApexAIOverlayWidget()
    assert ax.BASE_HEIGHT_COMPACT == 148  # overlays/altura-calculada
    ax.set_show_context_cards(True)
    ax._active_card = "fuel"
    h_fuel = ax.desired_base_height()
    ax._active_card = "grid"
    h_grid = ax.desired_base_height()
    assert h_fuel < h_grid <= 274

    inp = InputsTelemetryWidget()
    inp.resize(540, 116)
    inp.set_wheel_model("logitech_g920")
    img = QImage(540, 116, QImage.Format.Format_ARGB32)
    inp.render(img)

    # Pit exit fast 30Hz update in overlay_host
    st = RaceState(connected=True, is_on_track=True, pit_exit_projection={"exit_lap_dist_pct": 0.15, "projected_position": 8})
    apply_bridge_messages_to_state(st, {"type": "fast", "connected": True, "is_on_track": True, "pit_exit_pct": 0.2734})
    assert st.pit_exit_projection["exit_lap_dist_pct"] == pytest.approx(0.2734)
