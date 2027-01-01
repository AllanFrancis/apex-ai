"""Mapa da pista: uma orientacao so nas quatro telas, emenda da gravacao sem degrau e heranca que tenta de novo."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from src.obs.overlay_server import _OVERLAY_RENDERERS
from src.telemetry import session_store as session_store_mod
from src.telemetry import track_map
from src.telemetry.session_store import SessionStore, track_slug
from src.telemetry.state import PitState, RaceState, TimingState
from src.telemetry.track_map import TrackMapBuilder, TrackMapData
from src.ui.desktop.extra_overlays import ApexAIOverlayWidget
from src.ui.desktop.track_map_widget import TrackMapWidget

ROOT = Path(__file__).resolve().parents[1]
TRACK = "Circuito de Teste"
CAR = "Carro de Teste"
BASE = "Oulton Park"
FULL = "Oulton Park · Fosters"
RADIUS_M = 300.0
DRIFT_M = 40.0


@pytest.fixture()
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _node(args: list[str], script: str) -> Any:
    node = shutil.which("node")
    assert node, "node e necessario para conferir o JavaScript do mapa"
    out = subprocess.run(
        [node, "--no-warnings", *args], input=script, capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# --- Volta sintetica -------------------------------------------------------------------------------


def _drive_lap(
    builder: TrackMapBuilder,
    *,
    start_pct: float,
    drift_m: float = 0.0,
    clockwise: bool = True,
    pit_ticks: int = 0,
    track: str = TRACK,
) -> TrackMapData | None:
    """Uma volta num circulo de 300 m de raio, como a SDK a entrega (velocidade no eixo do carro e yaw
    anti-horario), com `drift_m` metros de deriva somados ao longo da volta. Na tela (y para baixo) o carro
    gira no sentido horario quando `clockwise`. Devolve o mapa assim que ele e gravado."""
    speed, hz = 20.0, 20
    lap_len = 2.0 * math.pi * RADIUS_M
    lap_time = lap_len / speed
    turn = 1.0 if clockwise else -1.0
    seam = turn * 2.0 * math.pi * start_pct
    drift = (drift_m / lap_time * math.cos(seam), drift_m / lap_time * math.sin(seam))  # para fora, na emenda
    result: TrackMapData | None = None
    for k in range(-pit_ticks, int(lap_time * hz * 1.1)):
        travelled = max(0, k) / hz * speed / lap_len
        theta = turn * 2.0 * math.pi * (start_pct + travelled)
        true_vx, true_vy = -math.sin(theta) * speed * turn, math.cos(theta) * speed * turn  # tela, y para baixo
        world_x, world_y = true_vx + drift[0], -(true_vy + drift[1])  # SDK: y para cima
        yaw = math.atan2(-true_vy, true_vx)
        state = RaceState(
            timestamp_sec=100.0 + (k + pit_ticks) / hz,
            source="iracing",
            connected=True,
            is_on_track=True,
            track_name=track,
            speed_kph=speed * 3.6,
            velocity_x=world_x * math.cos(yaw) + world_y * math.sin(yaw),
            velocity_y=-world_x * math.sin(yaw) + world_y * math.cos(yaw),
            yaw_rad=yaw,
            timing=TimingState(lap_dist_pct=(start_pct + travelled) % 1.0),
            pit=PitState(on_pit_road=k < 0),
        )
        result = builder.ingest_state(state)
        if result is not None and not result.is_preset:
            return result
    return result


def _shape(points: list[tuple[float, float]]) -> dict[str, float]:
    """Quanto o desenho foge de um circulo: desvio do raio (% do raio) e maior quina entre dois trechos (graus)."""
    n = len(points)
    cx, cy = statistics.fmean(p[0] for p in points), statistics.fmean(p[1] for p in points)
    radii = [math.hypot(x - cx, y - cy) for x, y in points]
    mean_r = statistics.fmean(radii)
    headings = [
        math.atan2(points[(i + 1) % n][1] - points[i][1], points[(i + 1) % n][0] - points[i][0]) for i in range(n)
    ]
    kinks = [abs((headings[(i + 1) % n] - headings[i] + math.pi) % (2.0 * math.pi) - math.pi) for i in range(n)]
    return {
        "desvio_pct": max(abs(r - mean_r) for r in radii) / mean_r * 100.0,
        "quina_graus": math.degrees(max(kinks)),
        "angulo_do_inicio_graus": math.degrees(math.atan2(points[0][1] - cy, points[0][0] - cx)),
    }


def _screen_turn(points: list[tuple[float, float]]) -> float:
    """Positivo quando o tracado, ja como a tela o desenha (y para baixo), gira no sentido horario."""
    drawn = [(x, track_map.map_y(y)) for x, y in points]
    return sum(drawn[i][0] * drawn[(i + 1) % len(drawn)][1] - drawn[(i + 1) % len(drawn)][0] * drawn[i][1] for i in range(len(drawn)))


# --- telemetria/mapa-emenda-sem-degrau -------------------------------------------------------------


@pytest.mark.parametrize(("start_pct", "pit_ticks"), [(0.30, 0), (0.07, 12), (0.62, 0)])
def test_gravacao_fora_da_linha_de_chegada_nao_deixa_degrau(tmp_path: Path, start_pct: float, pit_ticks: int) -> None:
    """telemetria/mapa-emenda-sem-degrau: 40 m de deriva numa volta de raio 300 m, gravada a partir da saida
    do box ou do meio da volta, somem na emenda real (fim e comeco da gravacao)."""
    saved = _drive_lap(TrackMapBuilder(cache_dir=tmp_path), start_pct=start_pct, drift_m=DRIFT_M, pit_ticks=pit_ticks)
    assert saved is not None and not saved.is_preset and len(saved.points) == 200
    shape = _shape(saved.points)
    print(f"emenda start={start_pct}: {shape}")
    assert shape["desvio_pct"] <= 2.0, shape
    assert shape["quina_graus"] <= 10.0, shape
    # o primeiro ponto segue na linha de chegada (0% da volta) e o sentido nao muda
    assert abs(shape["angulo_do_inicio_graus"]) <= 6.0, shape
    assert _screen_turn(saved.points) > 0


def test_volta_sem_deriva_continua_um_circulo(tmp_path: Path) -> None:
    """telemetria/mapa-emenda-sem-degrau: sem deriva, o 1,5% que falta percorrer nao e descontado como erro."""
    saved = _drive_lap(TrackMapBuilder(cache_dir=tmp_path), start_pct=0.30)
    assert saved is not None and not saved.is_preset
    shape = _shape(saved.points)
    print(f"sem deriva: {shape}")
    assert shape["desvio_pct"] <= 1.0 and shape["quina_graus"] <= 10.0, shape


def test_fechamento_na_ordem_da_gravacao() -> None:
    """telemetria/mapa-emenda-sem-degrau: a deriva e distribuida do comeco ao fim da gravacao, antes de girar."""
    n = 240
    covered = 0.985
    arc = [(100.0 * math.cos(2.0 * math.pi * covered * i / (n - 1)), 100.0 * math.sin(2.0 * math.pi * covered * i / (n - 1))) for i in range(n)]
    drifted = [(x + 30.0 * i / (n - 1), y) for i, (x, y) in enumerate(arc)]
    closed = track_map._close_recording(drifted, 1.0 - covered)
    assert len(closed) == n and closed[0] == drifted[0]
    assert max(abs(math.hypot(x, y) - 100.0) for x, y in closed) < 2.0
    # sem descontar o trecho que falta, o fim e puxado para cima do comeco (o fechamento de antes)
    naive = track_map._close_recording(drifted)
    assert math.hypot(naive[-1][0] - naive[0][0], naive[-1][1] - naive[0][1]) < 1e-9
    assert math.hypot(closed[-1][0] - closed[0][0], closed[-1][1] - closed[0][1]) == pytest.approx(2.0 * math.pi * 100.0 * 0.015, rel=0.15)
    # girar depois de fechar: a emenda corrigida fica no meio da lista, sem salto maior que o passo normal
    turned = track_map._close_and_normalize(drifted, target_n=200, missing_pct=1.0 - covered, start_at=n // 3)
    assert len(turned) == 200 and _shape(turned)["desvio_pct"] < 2.0
    # poucas amostras nao viram mapa, e uma so nao e mexida
    assert track_map._close_recording(drifted[:2], 0.015) == drifted[:2]
    assert track_map._close_and_normalize(drifted[:11]) == []


# --- telemetria/mapa-da-pista: arquivo marcado e regravacao do antigo ------------------------------


def test_mapa_gravado_leva_a_marca_da_versao(tmp_path: Path) -> None:
    """telemetria/mapa-da-pista: o arquivo diz com que fechamento foi gravado e nao e regravado depois."""
    builder = TrackMapBuilder(cache_dir=tmp_path)
    saved = _drive_lap(builder, start_pct=0.30, drift_m=DRIFT_M)
    fpath = tmp_path / f"{track_slug(TRACK)}.json"
    raw = json.loads(fpath.read_text(encoding="utf-8"))
    assert raw["version"] == track_map.MAP_FILE_VERSION == 2 and raw["layout"] == ""
    before = fpath.read_bytes()
    again = _drive_lap(builder, start_pct=0.55, drift_m=DRIFT_M)
    assert again is saved and fpath.read_bytes() == before
    fresh = TrackMapBuilder(cache_dir=tmp_path).get_map(TRACK)
    assert fresh is not None and fresh.is_preset is False and fresh.points == saved.points


@pytest.mark.parametrize("extra", [{}, {"version": 1}, {"version": "2"}, {"version": True}, {"version": None}])
def test_mapa_salvo_antes_da_correcao_e_regravado_uma_vez(tmp_path: Path, extra: dict[str, Any]) -> None:
    """telemetria/mapa-da-pista: mapa sem a marca da versao 2 pode ter o degrau; vale de desenho ate a proxima
    volta completa, que o substitui."""
    old_points = [[round(0.5 + 0.3 * math.cos(i / 60 * 6.2832), 4), round(0.5 + 0.3 * math.sin(i / 60 * 6.2832), 4)] for i in range(60)]
    fpath = tmp_path / f"{track_slug(TRACK)}.json"
    fpath.write_text(json.dumps({"track_name": TRACK, "layout": "", "points": old_points, **extra}), encoding="utf-8")
    builder = TrackMapBuilder(cache_dir=tmp_path)
    old = builder.get_map(TRACK)
    assert old is not None and old.is_preset is True and len(old.points) == 60  # ainda e o desenho da tela

    saved = _drive_lap(builder, start_pct=0.30, drift_m=DRIFT_M)
    assert saved is not None and saved.is_preset is False and len(saved.points) == 200
    raw = json.loads(fpath.read_text(encoding="utf-8"))
    assert raw["version"] == 2 and len(raw["points"]) == 200
    assert TrackMapBuilder(cache_dir=tmp_path).get_map(TRACK).is_preset is False


def test_mapa_de_versao_mais_nova_nao_e_regravado(tmp_path: Path) -> None:
    """telemetria/mapa-da-pista: so o arquivo mais antigo que a correcao e provisorio."""
    points = [[round(0.5 + 0.3 * math.cos(i / 60 * 6.2832), 4), round(0.5 + 0.3 * math.sin(i / 60 * 6.2832), 4)] for i in range(60)]
    (tmp_path / f"{track_slug(TRACK)}.json").write_text(
        json.dumps({"track_name": TRACK, "layout": "", "version": 3, "points": points}), encoding="utf-8"
    )
    assert TrackMapBuilder(cache_dir=tmp_path).get_map(TRACK).is_preset is False


# --- telemetria/mapa-em-coordenada-de-tela ---------------------------------------------------------


@pytest.mark.parametrize("clockwise", [True, False])
def test_volta_gravada_gira_na_tela_como_o_carro_girou(tmp_path: Path, clockwise: bool) -> None:
    """telemetria/mapa-em-coordenada-de-tela: com o yaw anti-horario da SDK, pista de curvas a direita sai no
    sentido horario em qualquer tela, e a de curvas a esquerda no anti-horario."""
    saved = _drive_lap(TrackMapBuilder(cache_dir=tmp_path), start_pct=0.0, clockwise=clockwise)
    assert saved is not None and not saved.is_preset
    assert (_screen_turn(saved.points) > 0) is clockwise


def test_desenho_pronto_de_interlagos_sai_anti_horario_com_o_lago_embaixo() -> None:
    """telemetria/mapa-em-coordenada-de-tela: o desenho pronto foi escrito com y para cima e e convertido na
    construcao; Interlagos roda no sentido anti-horario e larga na parte de cima do desenho."""
    preset = track_map.build_interlagos_preset()
    assert len(preset) == 200 and all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in preset)
    assert _screen_turn(preset) < 0
    assert track_map.map_y(preset[0][1]) < 0.5  # reta dos boxes em cima
    lake = min(preset, key=lambda p: math.hypot(p[0] - 0.345, track_map.map_y(p[1]) - 0.86))
    assert math.hypot(lake[0] - 0.345, track_map.map_y(lake[1]) - 0.86) < 0.08  # Descida do Lago embaixo
    assert track_map.find_track_preset("Autodromo Jose Carlos Pace (Interlagos)") == preset


def test_desenho_pronto_nao_muda_na_tela_quando_a_orientacao_e_trocada(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/mapa-em-coordenada-de-tela: trocar MAP_FLIP_Y espelha o mapa gravado, nao o desenho pronto."""
    before = [(x, track_map.map_y(y)) for x, y in track_map.build_interlagos_preset()]
    monkeypatch.setattr(track_map, "MAP_FLIP_Y", not track_map.MAP_FLIP_Y)
    after = [(x, track_map.map_y(y)) for x, y in track_map.build_interlagos_preset()]
    assert all(abs(a[0] - b[0]) < 1e-3 and abs(a[1] - b[1]) < 1e-3 for a, b in zip(before, after))


# --- overlays/mapa-mesma-orientacao ----------------------------------------------------------------

SAMPLES = [(0.0, 0.0, 1.0), (0.1, 0.0, 1.0), (0.94, 0.0, 1.0), (0.3, 0.06, 0.94), (0.2, 0.2, 0.7), (5.0, 0.0, 10.0)]


def test_orientacao_do_python_e_do_react_e_a_mesma() -> None:
    """overlays/mapa-mesma-orientacao: `mapOrientation.ts` espelha `MAP_FLIP_Y` e `map_y` de `track_map.py`."""
    script = (
        "import * as m from './frontend/src/config/mapOrientation.ts';"
        f"const s = {json.dumps(SAMPLES)};"
        "console.log(JSON.stringify({flip: m.MAP_FLIP_Y, std: s.map(([y, lo, hi]) => m.mapY(y, lo, hi)),"
        " unit: s.map(([y]) => m.mapY(y)),"
        " on: s.map(([y, lo, hi]) => m.mapY(y, lo, hi, true)), off: s.map(([y, lo, hi]) => m.mapY(y, lo, hi, false))}))"
    )
    ts = _node(["--input-type=module-typescript", "-"], script)
    assert ts["flip"] is track_map.MAP_FLIP_Y
    assert ts["std"] == pytest.approx([track_map.map_y(y, lo, hi) for y, lo, hi in SAMPLES])
    assert ts["unit"] == pytest.approx([track_map.map_y(y) for y, _lo, _hi in SAMPLES])
    assert ts["on"] == pytest.approx([track_map.map_y(y, lo, hi, flip=True) for y, lo, hi in SAMPLES])
    assert ts["off"] == pytest.approx([track_map.map_y(y, lo, hi, flip=False) for y, lo, hi in SAMPLES])
    assert track_map.map_y(0.2, 0.2, 0.7, flip=True) == pytest.approx(0.7)
    assert track_map.map_y(0.2, 0.2, 0.7, flip=False) == 0.2


def test_react_desenha_o_mapa_pela_orientacao_unica() -> None:
    """overlays/mapa-mesma-orientacao: o canvas do React nao inverte o eixo por conta propria."""
    src = _read("frontend/src/components/TrackMapCanvas.tsx")
    assert "from '../config/mapOrientation'" in src
    assert len(re.findall(r"\bmapY\(", src)) == 2  # o contorno e os carros
    assert "h - (offY" not in src and "h - (" not in src
    other_views = [
        p for p in (ROOT / "frontend" / "src").rglob("*.ts*")
        if p.name not in ("TrackMapCanvas.tsx", "mapOrientation.ts") and "track_map_points" in p.read_text(encoding="utf-8")
    ]
    # quem recebe os pontos so os repassa ao TrackMapCanvas
    for path in other_views:
        text = path.read_text(encoding="utf-8")
        assert "getContext" not in text or "TrackMapCanvas" in text, path.name


def _obs_map_js() -> tuple[str, str, str]:
    html = _OVERLAY_RENDERERS["track_map"]("", "/assets")
    flip = re.search(r"^const MAP_FLIP_Y = (true|false);$", html, re.M)
    map_y = re.search(r"^const mapY = .+;$", html, re.M)
    mp = re.search(r"^\s*const mp = .+;$", html, re.M)
    assert flip and map_y and mp, "a pagina do mapa precisa de MAP_FLIP_Y, mapY e mp"
    return flip.group(1), map_y.group(0), mp.group(0).strip()


def test_pagina_do_obs_recebe_a_orientacao_do_python() -> None:
    """overlays/mapa-mesma-orientacao: o HTML gerado leva o valor de `MAP_FLIP_Y` e desenha por `mapY`."""
    flip, map_y_js, mp_js = _obs_map_js()
    assert flip == json.dumps(track_map.MAP_FLIP_Y)
    assert "mapY(pt[1])" in mp_js
    pts = [[0.2, 0.1], [0.5, 0.5], [0.7, 0.94]]
    for value in (False, True):
        script = (
            f"const MAP_FLIP_Y = {json.dumps(value)}; {map_y_js} const ox = 0, oy = 0, ms = 1; {mp_js}"
            f" console.log(JSON.stringify({json.dumps(pts)}.map(mp)))"
        )
        drawn = _node(["-"], script)
        assert [p[1] for p in drawn] == pytest.approx([track_map.map_y(y, flip=value) for _x, y in pts])
        assert [p[0] for p in drawn] == [x for x, _y in pts]


def _circle(n: int = 80) -> list[tuple[float, float]]:
    """25% da volta no alto do desenho guardado (y = 0,1) e 75% embaixo (y = 0,9)."""
    return [(0.5 + 0.4 * math.cos(2.0 * math.pi * i / n), 0.5 - 0.4 * math.sin(2.0 * math.pi * i / n)) for i in range(n)]


def _marker_y(img: QImage, color: str) -> float:
    target = QColor(color).rgb()
    rows = [y for y in range(img.height()) for x in range(img.width()) if img.pixel(x, y) == target]
    assert len(rows) >= 12, f"marcador {color} nao foi desenhado"
    return statistics.fmean(rows)


def _map_overlay_y(pct: float) -> float:
    widget = TrackMapWidget()
    widget.resize(320, 260)
    state = RaceState(connected=True, is_on_track=True, track_name=TRACK)
    state.timing.lap_dist_pct = pct
    widget.set_state(state, track_points=_circle())
    return _marker_y(widget.grab().toImage().convertToFormat(QImage.Format.Format_RGB32), "#f59e0b")


def _map_card_y(pct: float) -> float:
    card = ApexAIOverlayWidget()
    card._active_card = "map"
    card._state = RaceState(connected=True, is_on_track=True, track_name=TRACK)
    card._state.timing.lap_dist_pct = pct
    card._track_points = _circle()
    img = QImage(400, 260, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    painter = QPainter(img)
    card._draw_context_card(painter, QRectF(10, 10, 380, 240), 1.0, QColor("#a855f7"))
    painter.end()
    return _marker_y(img, "#38bdf8")


@pytest.mark.parametrize("flip", [False, True])
def test_o_mesmo_ponto_cai_do_mesmo_lado_nas_telas_nativas(qapp, monkeypatch: pytest.MonkeyPatch, flip: bool) -> None:
    """overlays/mapa-mesma-orientacao: o overlay Mapa da Pista e o cartao "mapa" do Apex AI poem o carro do
    mesmo lado, o que `map_y` diz, e os dois viram juntos quando o valor unico e trocado."""
    monkeypatch.setattr(track_map, "MAP_FLIP_Y", flip)
    top_pct, bottom_pct = (0.75, 0.25) if flip else (0.25, 0.75)
    assert track_map.map_y(0.1) == (0.9 if flip else 0.1)
    for screen in (_map_overlay_y, _map_card_y):
        assert screen(top_pct) + 40.0 < screen(bottom_pct), screen.__name__


def test_valor_da_orientacao_esta_num_lugar_so_por_lado() -> None:
    """overlays/mapa-mesma-orientacao: nenhuma tela do Python inverte o eixo sem passar por `map_y`."""
    assert len(re.findall(r"^MAP_FLIP_Y\b.*=", _read("src/telemetry/track_map.py"), re.M)) == 1
    card = _read("src/ui/desktop/extra_overlays.py")
    assert "max_y - y" not in card and "map_y(" in card
    assert "map_y(" in _read("src/ui/desktop/track_map_widget.py")
    assert "json.dumps(MAP_FLIP_Y)" in _read("src/obs/overlay_server.py")
    assert len(re.findall(r"^export const MAP_FLIP_Y\b", _read("frontend/src/config/mapOrientation.ts"), re.M)) == 1


# --- telemetria/historico-antigo-herdado -----------------------------------------------------------


@pytest.fixture()
def store(tmp_path: Path) -> SessionStore:
    return SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")


def _save(store: SessionStore, track: str, best: float, name: str = "a") -> None:
    store.update_profile_from_session(
        car_name=CAR,
        track_name=track,
        environment="offline",
        session_type="Race",
        session_file=Path(f"{name}_telemetry.json"),
        laps=[{"lap": 2, "lap_time_sec": best, "clean": True, "fuel_used_l": 2.0}],
        corner_summary=[],
    )


def _save_legacy(store: SessionStore, best: float) -> Path:
    """Historico como o app gravava antes de conhecer o tracado."""
    _save(store, BASE, best)
    path = store.car_track_dir(CAR, BASE) / "profile.json"
    profile = json.loads(path.read_text(encoding="utf-8"))
    del profile["layout"]
    path.write_text(json.dumps(profile), encoding="utf-8")
    (path.parent / "offline").mkdir()
    (path.parent / "offline" / "a_telemetry.json").write_text("{}", encoding="utf-8")
    return path.parent


def _record(store: SessionStore, track: str) -> str | None:
    comparison = store.get_lap_comparison(RaceState(car_name=CAR, track_name=track, session_environment="offline"))
    return comparison and comparison["recorde_atual"]


def _locked(*_args: Any) -> None:
    raise PermissionError("arquivo em uso")


def test_heranca_que_falhou_uma_vez_acontece_na_tentativa_seguinte(store, monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/historico-antigo-herdado: `os.replace` recusado uma vez (arquivo em uso) nao custa o historico;
    a pasta do tracado, criada pela sessao em andamento, recebe o antigo inteiro na chamada seguinte."""
    legacy = _save_legacy(store, 100.0)
    with monkeypatch.context() as patched:
        patched.setattr(session_store_mod.os, "replace", _locked)
        telemetry_path, _radio = store.create_session_paths(CAR, FULL, "offline", "Race")
        telemetry_path.write_text("{}", encoding="utf-8")
        assert _record(store, FULL) is None and legacy.exists()
    folder = store.car_track_dir(CAR, FULL)
    assert folder.is_dir() and legacy.exists() is False
    assert _record(store, FULL) == "1:40.000"
    profile = store.load_profile(CAR, FULL)
    assert (profile["track"], profile["layout"]) == (FULL, "Fosters")
    assert (folder / "offline" / "a_telemetry.json").is_file() and telemetry_path.is_file()
    assert store.list_sessions(folder.parent.name, folder.name)[0]["best_lap_sec"] == 100.0

    # a sessao em andamento fecha em cima do historico herdado
    _save(store, FULL, 98.0, name=telemetry_path.name.removesuffix("_telemetry.json"))
    assert _record(store, FULL) == "1:38.000"
    assert len(store.load_profile(CAR, FULL)["sessions"]) == 2


def test_heranca_parada_no_meio_termina_depois_sem_perder_arquivo(store, monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/historico-antigo-herdado: um arquivo preso deixa o `profile.json` antigo no lugar, sem marca,
    e a tentativa seguinte leva o que faltou."""
    legacy = _save_legacy(store, 100.0)
    (legacy / "offline" / "b_radio.jsonl").write_text("x", encoding="utf-8")
    real_replace = os.replace
    with monkeypatch.context() as patched:
        patched.setattr(session_store_mod.os, "replace", _locked)
        store.create_session_paths(CAR, FULL, "offline", "Race")  # a recusa deixa a pasta do tracado criada

    def _one_locked(src: Any, dst: Any) -> None:
        if str(src).endswith("b_radio.jsonl"):
            raise PermissionError("arquivo em uso")
        real_replace(src, dst)

    with monkeypatch.context() as patched:
        patched.setattr(session_store_mod.os, "replace", _one_locked)
        assert _record(store, FULL) is None
        assert "layout" not in json.loads((legacy / "profile.json").read_text(encoding="utf-8"))
        assert (legacy / "offline" / "b_radio.jsonl").is_file()
    assert _record(store, FULL) == "1:40.000" and not legacy.exists()
    folder = store.car_track_dir(CAR, FULL)
    assert sorted(p.name for p in (folder / "offline").iterdir()) == ["a_telemetry.json", "b_radio.jsonl"]


def test_tracado_que_ja_fechou_sessao_nao_herda_depois(store, monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/historico-antigo-herdado: se a recusa dura ate a sessao fechar, o tracado fica com o historico
    proprio e o antigo segue inteiro na pasta dele."""
    legacy = _save_legacy(store, 100.0)
    before = (legacy / "profile.json").read_text(encoding="utf-8")
    with monkeypatch.context() as patched:
        patched.setattr(session_store_mod.os, "replace", _locked)
        with pytest.raises(PermissionError):
            _save(store, FULL, 120.0)  # nem o profile novo consegue ser trocado
    assert (legacy / "profile.json").read_text(encoding="utf-8") == before
    (legacy.parent / track_slug(FULL) / "profile.json").write_text(
        json.dumps({"car": CAR, "track": FULL, "layout": "Fosters", "sessions": [], "buckets": {}}), encoding="utf-8"
    )
    assert _record(store, FULL) is None and legacy.exists()
    assert (legacy / "offline" / "a_telemetry.json").is_file()
