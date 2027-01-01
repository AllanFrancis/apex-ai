"""Cada traçado de uma pista com o próprio histórico, recorde, mapa e perda no box."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path

import pytest

from src.main import RaceEngineerApp
from src.obs.overlay_server import _OVERLAY_RENDERERS
from src.telemetry import session_store as session_store_mod
from src.telemetry.iracing_client import IRacingClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.session_store import SessionStore, compose_track_name, track_slug
from src.telemetry.state import FuelState, PitState, RaceState, TimingState
from src.telemetry.track_map import TrackMapBuilder, find_track_preset
from src.ui.web_bridge import WebUIBridge

CAR = "BMW M2"
BASE = "Virginia International Raceway"
FULL, NORTH = f"{BASE} · Full Course", f"{BASE} · North Course"


@pytest.fixture
def store(tmp_path: Path) -> SessionStore:
    return SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")


def _save(store: SessionStore, track: str, best: float, name: str = "a", env: str = "offline", car: str = CAR) -> None:
    store.update_profile_from_session(
        car_name=car,
        track_name=track,
        environment=env,
        session_type="Race",
        session_file=Path(f"{name}_telemetry.json"),
        laps=[{"lap": 2, "lap_time_sec": best, "clean": True, "fuel_used_l": 2.0}],
        corner_summary=[],
    )


def _save_legacy(store: SessionStore, best: float, car: str = CAR) -> Path:
    """Histórico como o app gravava antes de conhecer o traçado."""
    _save(store, BASE, best, car=car)
    path = store.car_track_dir(car, BASE) / "profile.json"
    profile = json.loads(path.read_text(encoding="utf-8"))
    del profile["layout"]
    path.write_text(json.dumps(profile), encoding="utf-8")
    (path.parent / "offline").mkdir()
    (path.parent / "offline" / "a_telemetry.json").write_text("{}", encoding="utf-8")
    return path.parent


def _record(store: SessionStore, track: str) -> str | None:
    comparison = store.get_lap_comparison(RaceState(car_name=CAR, track_name=track, session_environment="offline"))
    return comparison and comparison["recorde_atual"]


# --- Nome da pista --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("config", "name"), [("Full Course", FULL), (" North Course ", NORTH), ("", BASE), (None, BASE), ("  ", BASE)]
)
def test_sdk_entrega_pista_e_tracado(config: str | None, name: str) -> None:
    """telemetria/pista-com-tracado"""

    class _SDK:
        data = {
            "WeekendInfo": {"TrackDisplayName": BASE, "TrackConfigName": config},
            "SessionInfo": {"Sessions": [{"SessionType": "Race"}]},
        }

        def __getitem__(self, key: str):
            return self.data.get(key)

        def get_session_info_update_by_key(self, _key: str) -> int:
            return 1

    client = IRacingClient()
    client._ir = _SDK()
    client._refresh_session_yaml_if_needed()
    assert client._track_name == name


def test_nome_longo_nao_engole_o_tracado() -> None:
    """telemetria/pista-com-tracado"""
    base = "Autodromo Internazionale Enzo e Dino Ferrari di Imola"
    a, b = (track_slug(compose_track_name(base, c)) for c in ("Grand Prix", "Moto"))
    assert a != b and a.endswith("_grand_prix") and b.endswith("_moto")
    assert track_slug(BASE) == "virginia_international_raceway"  # pastas que ja existem


def test_palavra_do_tracado_nao_escolhe_o_desenho_de_outra_pista() -> None:
    """telemetria/pista-com-tracado"""
    assert find_track_preset("Interlagos · Moto") == find_track_preset("Interlagos")
    assert find_track_preset("Pista Qualquer · Interlagos") is None


# --- Histórico ------------------------------------------------------------------------------------


def test_cada_tracado_tem_recorde_e_consumo_proprios(store) -> None:
    """telemetria/historico-separado, telemetria/pista-com-tracado"""
    _save(store, FULL, 120.0)
    _save(store, NORTH, 80.0)
    assert _record(store, FULL) == "2:00.000" and _record(store, NORTH) == "1:20.000"
    assert store.get_recent_avg_fuel(CAR, FULL, "offline") == 2.0
    assert store.get_recent_avg_fuel(CAR, f"{BASE} · Patriot", "offline") is None
    assert {c["track"] for c in store.list_car_track_catalog()} == {FULL, NORTH}


def test_primeiro_tracado_herda_o_historico_antigo_inteiro(store) -> None:
    """telemetria/historico-antigo-herdado"""
    legacy = _save_legacy(store, 100.0)
    other_car = _save_legacy(store, 90.0, car="Outro")
    assert _record(store, FULL) == "1:40.000"
    assert not legacy.exists() and other_car.exists()
    assert _record(store, NORTH) is None  # so o primeiro herda

    profile = store.load_profile(CAR, FULL)
    assert (profile["track"], profile["layout"]) == (FULL, "Full Course")
    folder = store.car_track_dir(CAR, FULL)
    assert (folder / "offline" / "a_telemetry.json").is_file()
    assert store.list_sessions(folder.parent.name, folder.name)[0]["best_lap_sec"] == 100.0


def test_quem_ja_tem_historico_no_tracado_nao_herda(store) -> None:
    """telemetria/historico-antigo-herdado"""
    _save(store, FULL, 120.0)
    legacy = _save_legacy(store, 100.0)
    assert _record(store, FULL) == "2:00.000" and legacy.exists()


def test_pista_sem_tracado_continua_na_pasta_e_nao_e_herdada(store) -> None:
    """telemetria/historico-antigo-herdado"""
    legacy = _save_legacy(store, 100.0)
    assert _record(store, BASE) == "1:40.000"
    _save(store, BASE, 95.0, name="b")  # agora gravado sabendo que nao ha tracado
    assert _record(store, FULL) is None
    assert legacy.exists() and _record(store, BASE) == "1:35.000"


def test_heranca_que_falha_deixa_o_antigo_como_estava(store, monkeypatch) -> None:
    """telemetria/historico-antigo-herdado"""
    legacy = _save_legacy(store, 100.0)
    before = (legacy / "profile.json").read_text(encoding="utf-8")

    def _locked(*_args) -> None:
        raise PermissionError("pasta em uso")

    with monkeypatch.context() as patched:
        patched.setattr(session_store_mod.os, "replace", _locked)
        assert _record(store, FULL) is None
    assert (legacy / "profile.json").read_text(encoding="utf-8") == before
    (legacy / "profile.json").write_text("quebrado", encoding="utf-8")
    assert _record(store, FULL) is None and legacy.exists()


# --- Recorde --------------------------------------------------------------------------------------


def test_recorde_sobrevive_a_sessao_que_sai_da_lista(store, monkeypatch) -> None:
    """telemetria/recorde"""
    clock = [datetime(2026, 1, 1)]

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            clock[0] += timedelta(minutes=1)
            return clock[0]

    monkeypatch.setattr(session_store_mod, "datetime", _Clock)
    monkeypatch.setattr(session_store_mod, "_MAX_SESSIONS", 3)
    _save(store, FULL, 70.0, name="online", env="online_official")
    _save(store, FULL, 81.0, name="lenta")
    _save(store, FULL, 80.0, name="rapida")
    for i in range(4):
        _save(store, FULL, 90.0 + i, name=f"n{i}")

    profile = store.load_profile(CAR, FULL)
    assert [s["best_lap_sec"] for s in profile["sessions"]] == [91.0, 92.0, 93.0]
    assert _record(store, FULL) == "1:10.000"
    assert profile["buckets"]["offline"]["best_lap_sec"] == 80.0
    assert profile["buckets"]["online_official"]["best_lap_sec"] == 70.0
    assert store.get_ai_career_context(CAR, FULL, "offline")["pb_online_official_sec"] == 70.0


# --- Mapa e perda no box --------------------------------------------------------------------------


def _write_map(folder: Path, slug: str, **extra) -> None:
    points = [[i / 100, 0.5] for i in range(60)]
    (folder / f"{slug}.json").write_text(json.dumps({"track_name": BASE, "points": points, **extra}), encoding="utf-8")


def test_mapa_antigo_e_provisorio_ate_gravar_o_do_tracado(tmp_path: Path) -> None:
    """telemetria/mapa-da-pista"""
    _write_map(tmp_path, track_slug(BASE))
    builder = TrackMapBuilder(cache_dir=tmp_path)
    old = builder.get_map(FULL)
    assert old is not None and old.is_preset and len(old.points) == 60
    assert builder.get_map(BASE).is_preset is True  # sem a marca da versao 2, tambem e provisorio na propria pista
    _write_map(tmp_path, track_slug("Winton"), layout="", version=2)
    assert builder.get_map("Winton").is_preset is False  # pista sem tracado, ja com a emenda corrigida: o mapa e dela

    builder._save_map(session_map := type(old)(track_name=FULL, track_slug=track_slug(FULL), points=old.points[::-1]))
    assert builder.get_map(FULL) is session_map
    fresh = TrackMapBuilder(cache_dir=tmp_path)
    assert fresh.get_map(FULL).is_preset is False and fresh.get_map(FULL).points == session_map.points
    assert fresh.get_map(NORTH).is_preset is True


def test_mapa_novo_de_pista_sem_tracado_nao_serve_a_outro(tmp_path: Path) -> None:
    """telemetria/mapa-da-pista"""
    _write_map(tmp_path, track_slug("Winton"), layout="")
    assert TrackMapBuilder(cache_dir=tmp_path).get_map("Winton · National") is None


@pytest.mark.parametrize("content", ["quebrado", "[]", '{"points": [[1, 2]]}', '{"points": 3}'])
def test_mapa_estragado_e_ignorado(tmp_path: Path, content: str) -> None:
    """telemetria/mapa-da-pista"""
    (tmp_path / f"{track_slug('Winton · National')}.json").write_text(content, encoding="utf-8")
    assert TrackMapBuilder(cache_dir=tmp_path).get_map("Winton · National") is None


def test_volta_no_tracado_substitui_o_mapa_antigo(tmp_path: Path) -> None:
    """telemetria/mapa-da-pista"""
    _write_map(tmp_path, track_slug(BASE))
    builder = TrackMapBuilder(cache_dir=tmp_path)
    for k in range(304):
        pct = (k / 300) % 1.0
        builder.ingest_state(
            RaceState(
                timestamp_sec=k * 0.2,
                source="iracing",
                connected=True,
                is_on_track=True,
                track_name=FULL,
                speed_kph=120.0,
                velocity_x=12.6,
                yaw_rad=pct * 6.2831853,
                timing=TimingState(lap_dist_pct=(pct + 0.99) % 1.0),
            )
        )
    assert builder.get_map(FULL).is_preset is False and len(builder.get_map(FULL).points) == 200
    assert (tmp_path / f"{track_slug(FULL)}.json").is_file()


def test_tela_troca_o_desenho_quando_o_mapa_e_gravado(tmp_path: Path) -> None:
    """telemetria/mapa-da-pista"""
    app = RaceEngineerApp(
        settings=load_settings(Path("config/settings.default.yaml")),
        config_path=tmp_path / "settings.yaml",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
        env_path=tmp_path / ".env",
    )
    app._latest_state = MockTelemetryClient().read_state()
    bridge = WebUIBridge(app=app)
    for x in (0.25, 0.75):  # mesmo numero de pontos, desenho diferente
        app.get_track_map_points = lambda _track, x=x: [(x, x)] * 200
        assert bridge.build_state_payload()["track_map_points"] == [[x, x]] * 200
    assert "(now - lastFetchTs) > 30000" in _OVERLAY_RENDERERS["track_map"]("http://127.0.0.1:4747", "/assets")


def test_perda_no_box_e_de_cada_tracado(tmp_path: Path) -> None:
    """telemetria/pista-com-tracado"""
    builder = TrackMapBuilder(cache_dir=tmp_path)
    for ts, dist, on_pit in ((0.0, 0.94, False), (1.0, 0.95, True), (41.0, 0.05, False)):
        builder.ingest_state(
            RaceState(
                timestamp_sec=ts,
                source="iracing",
                connected=True,
                is_on_track=True,
                track_name=FULL,
                fuel=FuelState(),
                pit=PitState(on_pit_road=on_pit),
                timing=TimingState(lap_dist_pct=dist, last_lap_time_sec=100.0),
            )
        )
    assert builder.get_pit_loss_sec(FULL) == pytest.approx(30.0)
    assert builder.get_pit_loss_sec(NORTH) == 24.0
