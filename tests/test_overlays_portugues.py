"""Overlays em portugues e coerentes entre si: um texto, um vazio, um formato e uma cor, no nativo e no OBS."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

import pytest

from src.actions.command_router import _FEMININE_OVERLAYS, OVERLAY_LABELS, VALID_OVERLAY_IDS, CommandRouter
from src.obs import overlay_text as ovt
from src.obs import radio_caption
from src.obs.overlay_server import (
    _OVERLAY_RENDERERS,
    OBS_OVERLAY_SPECS,
    _build_preview_state,
    serialize_obs_state,
)
from src.actions.pit_controller import PitController
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import RaceState, RivalInfo
from src.ui import vocabulary
from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS

ROOT = Path(__file__).resolve().parents[1]

# Rotulos em ingles e siglas de antes, como palavra inteira no que e desenhado
ENGLISH_DRAWN = re.compile(
    r"\b(Lap|BEST|LAST|GAP|TOW|PIT|OUT|HOLD|Caution|Clear|ON|OFF|OBR|OPC|STOP|LIM|FUEL|Class|FL|FR|RL|RR|Race|Practice)\b"
    r"|KM/H|L/v|PIT ROAD|FAST REPAIR"
)
NATIVE_SOURCES = (
    "src/ui/desktop/bo2_widgets.py",
    "src/ui/desktop/extra_overlays.py",
    "src/ui/desktop/overlays.py",
    "src/ui/desktop/radar_widget.py",
    "src/ui/desktop/inputs_widget.py",
    "src/ui/desktop/track_map_widget.py",
)
# O mesmo, como literal no codigo dos overlays (entre aspas) e no HTML gerado
ENGLISH_LITERALS = (
    '"BEST"', '"LAST"', '"GAP"', '"TOW"', '"PIT"', '"OUT"', '"HOLD"', '"Caution"', '"Clear"', "Lap {", "Lap $",
    "LIMITADOR ON", "LIMITADOR OFF", "OBR {", "OPC {", "OBR $", "OPC $", "PIT ROAD", "STOP {", "LIM {", "LIM $",
    "SEM FUEL", "L/v", "FUEL BOX", "FAST REPAIR", '"FL"', '"FR"', '"RL"', '"RR"', "KM/H", "Class {", "'Class'",
    '"Class"', "'HOLD'", "'Caution'", "'Clear'", ">PIT<", ">OUT<", ">TOW<", "NO PIT", "LIMITE PIT", '"Race"',
)
EMPTY_LITERALS = tuple(
    f"{quote}{marker}{quote}" for marker in ovt.OLD_EMPTY_MARKERS for quote in ('"', "'")
) + (">—<", "-- L/v", "-- bar", "--°C", "'∞'", '"∞"')


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _node_js(script: str) -> Any:
    node = shutil.which("node")
    assert node, "node e necessario para conferir o JavaScript das paginas do OBS"
    out = subprocess.run(
        [node, "--no-warnings", "-"], input=script, capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _ts(expr: str) -> Any:
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as m from './frontend/src/config/format.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value)


def _rival(idx: int, pos: int, name: str, **over: Any) -> RivalInfo:
    base: dict[str, Any] = {
        "car_idx": idx, "driver_name": name, "car_number": str(10 + idx), "position": pos, "lap_dist_pct": 0.2,
        "on_pit_road": False, "last_lap_time_sec": 92.512, "best_lap_time_sec": 91.9, "irating": 2100,
        "class_position": pos, "car_class_id": 1, "car_class_name": "GT3", "car_class_color": "#38bdf8",
        "lap": 12, "stint_laps": 7,
    }
    base.update(over)
    return RivalInfo(**base)


def _race_state() -> RaceState:
    st = RaceState(connected=True, is_on_track=True, session_type="Race")
    st.timing.current_lap = 5
    st.session_laps_remain = 15
    st.session_time_remain_sec = None
    rows = [
        _rival(1, 1, "Ana Lider", gap_to_leader_sec=0.0, gap_to_player_sec=12.34, lap_rel=1),
        _rival(2, 2, "Bruno Perto", gap_to_leader_sec=11.69, gap_to_player_sec=0.65),
        _rival(3, 3, "Voce", gap_to_leader_sec=12.34, gap_to_player_sec=0.0, is_player=True),
        _rival(4, 4, "Caio Box", gap_to_leader_sec=13.76, gap_to_player_sec=-1.42, on_pit_road=True),
        _rival(5, 5, "Duda Saiu", gap_to_leader_sec=None, gap_to_player_sec=-3.0, out_lap=True, last_lap_time_sec=None,
               best_lap_time_sec=None),
        _rival(6, 6, "Edu Reboque", gap_to_leader_sec=40.0, gap_to_player_sec=-20.0, is_towing=True, lap_rel=-1),
    ]
    st.standings = rows
    st.relative = rows
    st.total_cars = 6
    st.incidents.my_incident_count = 4
    st.incidents.incident_limit = 17
    return st


@pytest.fixture
def qt(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _spy(monkeypatch: pytest.MonkeyPatch, *modules: Any) -> list[tuple[str, str]]:
    """Troca o QPainter dos modulos por um que anota (texto, cor da caneta) de cada drawText."""
    from PySide6.QtGui import QPainter

    drawn: list[tuple[str, str]] = []

    class Painter(QPainter):
        def drawText(self, *args: Any) -> Any:
            drawn.append((str(args[-1]), self.pen().color().name()))
            return super().drawText(*args)

    for module in modules:
        monkeypatch.setattr(module, "QPainter", Painter)
    return drawn


def _texts(drawn: list[tuple[str, str]]) -> list[str]:
    return [text for text, _color in drawn]


def _color_of(drawn: list[tuple[str, str]], text: str) -> str:
    return next(color for value, color in drawn if value == text)


def _draw_card(
    qt: Any, monkeypatch: pytest.MonkeyPatch, card: str, state: RaceState, drawn: list[tuple[str, str]] | None = None
) -> list[tuple[str, str]]:
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage

    from src.ui.desktop import extra_overlays

    if drawn is None:
        drawn = _spy(monkeypatch, extra_overlays)
    drawn.clear()
    widget = extra_overlays.ApexAIOverlayWidget()
    widget._state = state
    widget._active_card = card
    image = QImage(420, 200, QImage.Format.Format_ARGB32)
    painter = extra_overlays.QPainter(image)
    widget._draw_context_card(painter, QRectF(8, 8, 400, 150), 1.0, QColor("#38bdf8"))
    painter.end()
    return drawn


# --- entrega espelho-dos-formatos


def test_formatadores_do_python_sao_os_do_typescript() -> None:
    """entrega espelho-dos-formatos; interface/formato-unico-por-grandeza: mesmo texto no Python e no `format.ts`."""
    nums = [42.46, 2.346, -0.84, -0.04, 0.0, 12.0, 0.05, 1.25, -1.25, None]
    pairs = [
        ("fmtSigned(%s, 1)", lambda v: vocabulary.format_signed(v, 1)),
        ("fmtLiters(%s)", vocabulary.format_liters),
        ("fmtLitersSigned(%s)", vocabulary.format_liters_signed),
        ("fmtFuelPerLap(%s)", vocabulary.format_fuel_per_lap),
        ("fmtLaps(%s)", vocabulary.format_laps),
        ("fmtLapsSigned(%s)", vocabulary.format_laps_signed),
        ("fmtLapCount(%s)", vocabulary.format_lap_count),
        ("fmtLapNumber(%s)", vocabulary.format_lap_number),
        ("fmtGap(%s)", vocabulary.format_gap),
        ("fmtGap(%s, true)", lambda v: vocabulary.format_gap(v, signed=True)),
        ("fmtGapToLeader(%s)", vocabulary.format_gap_to_leader),
        ("fmtGapSeconds(%s)", vocabulary.format_gap_seconds),
        ("fmtDelta(%s)", vocabulary.format_delta),
        ("fmtWholeSeconds(%s)", vocabulary.format_whole_seconds),
        ("fmtPercent(%s)", vocabulary.format_percent),
    ]
    exprs = [f"m.{tpl % _js(v)}" for tpl, _fn in pairs for v in nums]
    assert _ts("[" + ",".join(exprs) + "]") == [fn(v) for _tpl, fn in pairs for v in nums]
    assert vocabulary.format_gap_seconds(0.68) == "+0,7 s" and vocabulary.format_laps_signed(0.0) == "0,0 v"
    assert vocabulary.format_delta(-0.342) == "-0,342 s" and vocabulary.format_gap_to_leader(0.0) == "--"


# --- overlays/texto-em-portugues


def test_obs_formata_com_o_mesmo_texto_do_nativo() -> None:
    """overlays/texto-em-portugues: o espelho em JavaScript do OBS da o mesmo texto das funcoes do Python.

    Cobre tambem overlays/vazio-unico, overlays/gap-margem-tendencia e overlays/pit-lane-excesso, nos dois lados
    de cada limite (armadilha desenho-duplicado-em-js).
    """
    cases: list[tuple[str, Any]] = [
        ("ovStandingsGap(1, 12, 0)", ovt.standings_gap(1, 12, 0.0)),
        ("ovStandingsGap(2, 12, 1.24)", ovt.standings_gap(2, 12, 1.24)),
        ("ovStandingsGap(3, 5, null)", ovt.standings_gap(3, 5, None)),
        ("ovStandingsGap(2, 5, 0)", ovt.standings_gap(2, 5, 0.0)),
        ("ovRelativeGap(0.84)", ovt.relative_gap(0.84)),
        ("ovRelativeGap(-0.84)", ovt.relative_gap(-0.84)),
        ("ovRelativeGap(-0.04)", ovt.relative_gap(-0.04)),
        ("ovRelativeGap(null)", ovt.relative_gap(None)),
        ("[ovLapRelMark(1), ovLapRelMark(-1), ovLapRelMark(0)]", [ovt.lap_rel_mark(v) for v in (1, -1, 0)]),
        ("[ovStint(12), ovStint(0)]", [ovt.stint_text(12), ovt.stint_text(0)]),
        ("[ovIncidents(4, 17), ovIncidents(4, null)]", [ovt.incidents_text(4, 17), ovt.incidents_text(4, None)]),
        ("['hold','caution','clear','x'].map(ovRejoinLabel)", [ovt.rejoin_label(s) for s in ("hold", "caution", "clear", "x")]),
        ("[ovRejoinGap(2.44), ovRejoinGap(null)]", [ovt.rejoin_gap(2.44), ovt.rejoin_gap(None)]),
        ("[null, 80, 0].map(ovPitLimitText)", [ovt.pit_limit_text(v) for v in (None, 80.0, 0.0)]),
        ("[null, 80, 0].map(ovPitLimitFooter)", [ovt.pit_limit_footer(v) for v in (None, 80.0, 0.0)]),
        ("[ovRepair('required', 12.4), ovRepair('optional', 14), ovRepair('stop', 6.44)]",
         [ovt.repair_text("required", 12.4), ovt.repair_text("optional", 14.0), ovt.repair_text("stop", 6.44)]),
        ("[0.5, 0.47, 0.44, 0, -0.04, -0.06, null].map(ovMarginTone)",
         [ovt.margin_tone(v) for v in (0.5, 0.47, 0.44, 0.0, -0.04, -0.06, None)]),
        ("['S', 'M', 'H', 'D', 'W', 'x'].map(ovTire)", ["S", "M", "H", "SC", "CH", "SC"]),
        ("[ovDim('--'), ovDim('SOF --'), ovDim('2,4k')]",
         [f'<span style="color:{ovt.NEUTRAL_COLOR}">--</span>', f'<span style="color:{ovt.NEUTRAL_COLOR}">SOF --</span>', "2,4k"]),
        ("[1.5, 0, -0.5, null].map(ovMargin)", [ovt.margin_text(v) for v in (1.5, 0.0, -0.5, None)]),
        ("[12, 0, null].map(ovBoxFuel)", [ovt.box_fuel_text(v) for v in (12.0, 0.0, None)]),
        ("[2.846, 0, null].map(ovFuelAvg)", [ovt.fuel_avg_text(v) for v in (2.846, 0.0, None)]),
        ("[-0.3421, 0.1, null].map(ovDelta)", [ovt.format_delta(v) for v in (-0.3421, 0.1, None)]),
        ("[ovDeltaFooter('best', -0.342), ovDeltaFooter('optimal', null)]",
         [ovt.delta_footer("best", -0.342), ovt.delta_footer("optimal", None)]),
        ("[0.68, -1.42, null].map(ovGapSeconds)", [ovt.format_gap_seconds(v) for v in (0.68, -1.42, None)]),
        ("[0.99, 1.0, -0.5, -1.0, null].map(ovGapTone)", [ovt.gap_tone(v) for v in (0.99, 1.0, -0.5, -1.0, None)]),
        ("[ovRivalSideLabel('ahead', 0.65), ovRivalSideLabel('behind', -1.42), ovRivalSideLabel('ahead', null)]",
         [ovt.rival_side_label("ahead", 0.65), ovt.rival_side_label("behind", -1.42), ovt.rival_side_label("ahead", None)]),
        ("[ovWear(82, false), ovWear(82.4, true), ovWear(null, true)]",
         [ovt.wear_text(82, False), ovt.wear_text(82.4, True), ovt.wear_text(None, True)]),
        ("[65, 64.9, 35, 34, null].map(ovWearTone)", [ovt.wear_tone(v) for v in (65, 64.9, 35, 34, None)]),
        ("[ovTank(18.44), ovRange(6.5), ovRange(null)]", [ovt.tank_text(18.44), ovt.range_text(6.5), ovt.range_text(None)]),
        ("['Race', 'Lone Qualify', 'Heat', ''].map(ovSessionLabel)",
         [ovt.session_label(s) for s in ("Race", "Lone Qualify", "Heat", "")]),
        ("[ovLapProgress(5, 20), ovLapProgress(5, null), ovLapProgress(5, 5)]",
         [ovt.lap_progress(5, 20), ovt.lap_progress(5, None), ovt.lap_progress(5, 5)]),
        ("[83.456, 0, null, 125.0004].map(ovLapTime)", [ovt.lap_time(v) for v in (83.456, 0.0, None, 125.0004)]),
        ("['2.4k', '-.-k', null].map(ovSof)", [ovt.sof_text(v) for v in ("2.4k", "-.-k", None)]),
        ("[ovSof('2.4k'), ovSof(null)]", ["2,4k", "--"]),
        ("[ovColor('ok'), ovColor('warn'), ovColor('bad'), ovColor('neutral'), ovColor('nada')]",
         [ovt.COLORS["ok"], ovt.COLORS["warn"], ovt.COLORS["bad"], ovt.NEUTRAL_COLOR, ovt.NEUTRAL_COLOR]),
    ]
    script = ovt.shared_js() + "\nconsole.log(JSON.stringify([" + ",".join(expr for expr, _want in cases) + "]));"
    got = _node_js(script)
    for (expr, want), value in zip(cases, got, strict=True):
        assert value == want, expr
    # os textos em si, para o espelho nao concordar num erro
    assert ovt.standings_gap(1, 12, 0.0) == "V12" and ovt.stint_text(12) == "12 v"  # "L" e so litro
    assert ovt.relative_gap(0.84) == "+0,8" and ovt.relative_gap(-0.84) == "-0,8"
    assert ovt.lap_progress(5, 20) == "Volta 5/~20" and ovt.lap_progress(5, None) == "Volta 5"
    assert ovt.incidents_text(4, 17) == "INC 4/17" and ovt.rejoin_gap(2.44) == "2,4 s"
    assert [ovt.rejoin_label(s) for s in ("hold", "caution", "clear")] == ["ESPERE", "ATENÇÃO", "LIVRE"]
    assert ovt.repair_text("required", 12.4) == "REPARO OBRIG. 12 s" and ovt.repair_text("stop", 6.44) == "PARADA 6,4 s"
    assert ovt.box_fuel_text(0.0) == "BOX: SEM COMBUSTÍVEL" and ovt.fuel_avg_text(2.846) == "2,85 L por volta"
    assert ovt.session_label("Race") == "Corrida" and ovt.session_label("Practice") == "Treino"
    assert ovt.session_label("Unknown") == "Sessão" and ovt.sof_text("2.4k") == "2,4k"
    assert ovt.empty_color("--", "#fff") == ovt.NEUTRAL_COLOR == ovt.empty_color("SOF --", "#fff")
    assert ovt.empty_color("1:23.456", "#fff") == "#fff"
    assert ovt.pit_tires_text("LF, RR") == "DE, TD" and ovt.pit_tires_text("4 pneus") == "4 PNEUS"


def test_paginas_do_obs_usam_a_tabela_e_nao_tem_ingles_nem_vazio_antigo() -> None:
    """overlays/texto-em-portugues e overlays/vazio-unico: varredura do codigo e do HTML das 11 paginas."""
    server = _read("src/obs/overlay_server.py")
    assert server.count("toFixed(") == 1, "numero do OBS sai pelo formatador comum (so a altura em px usa toFixed)"
    for rel in (*NATIVE_SOURCES, "src/obs/overlay_server.py"):
        source = _read(rel)
        for literal in (*ENGLISH_LITERALS, *EMPTY_LITERALS):
            if literal == '"PIT"' and rel.endswith("overlay_server.py"):
                continue  # etiqueta do feed de radio (decisao acao-pela-etiqueta), nao e rotulo de overlay
            assert literal not in source, f"{literal} em {rel}"
        assert not re.search(r':[+]?\.[1-9]\d*f\}', source), f"numero formatado com ponto em {rel}"
    assert len(_OVERLAY_RENDERERS) == 11
    for oid, render in _OVERLAY_RENDERERS.items():
        html = render("", "/assets")
        assert "const OV = {" in html and "function ovNum(" in html, oid
        for literal in (*ENGLISH_LITERALS, *EMPTY_LITERALS):
            assert literal not in html, f"{literal} na pagina {oid}"
    preview = json.dumps(_build_preview_state(), ensure_ascii=False)
    assert "-.-k" not in preview and "-:--.---" not in preview


def test_classificacao_nativa_desenha_em_portugues(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/texto-em-portugues: o que a Classificacao nativa escreve; overlays/vazio-unico na cor neutra."""
    from src.ui.desktop import bo2_widgets

    drawn = _spy(monkeypatch, bo2_widgets)
    widget = bo2_widgets.Bo2StandingsWidget(compact=False, max_rows=10)
    widget.resize(650, 318)
    widget.set_state(_race_state())
    widget.grab()
    texts = _texts(drawn)
    for expected in ("Corrida", "Volta 5/~20", "MELHOR", "ÚLTIMA", "DIF", "STINT", "V12", "+11,7", "7 v", "BOX", "SAIU", "REBOQUE"):
        assert expected in texts, expected
    assert texts.count("--") >= 4  # relogio da sessao, gap, melhor e ultima volta de quem nao tem
    assert _color_of(drawn, "V12") == "#f8fafc"
    assert {color for text, color in drawn if ovt.empty_color(text, "") == ovt.NEUTRAL_COLOR} == {ovt.NEUTRAL_COLOR}
    assert "SC" in texts and "S" not in texts  # o seco generico da SDK nao se confunde com o macio
    drawn.clear()
    empty = _race_state()
    empty.sof = 0
    widget.set_state(empty)
    widget.grab()
    assert {color for text, color in drawn if ovt.empty_color(text, "") == ovt.NEUTRAL_COLOR} == {ovt.NEUTRAL_COLOR}
    assert not [t for t in texts if ENGLISH_DRAWN.search(t)], texts
    assert not [t for t in texts if t in ovt.OLD_EMPTY_MARKERS]


def test_relativo_nativo_escreve_sinal_volta_e_incidentes(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/cor-com-sinal e overlays/gap-margem-tendencia (telemetria/sinal-do-gap) no Relativo nativo."""
    from src.ui.desktop import bo2_widgets

    drawn = _spy(monkeypatch, bo2_widgets)
    widget = bo2_widgets.Bo2RelativeWidget(compact=False, cars_each_side=4)
    widget.resize(530, 300)
    widget.set_state(_race_state())
    widget.grab()
    texts = _texts(drawn)
    for expected in ("+12,3", "+0,7", "-1,4", "-20,0", "+1V", "-1V", "INC 4/17", "Corrida", "Volta 5/~20", "BOX", "SAIU", "SOF --"):
        assert expected in texts, expected
    # a cor do gap e a dos outros overlays: ambar abaixo de 1 s, branca no resto; todo vazio e neutro
    assert _color_of(drawn, "+0,7") == ovt.COLORS["warn"] and _color_of(drawn, "+12,3") == ovt.COLORS["text"]
    assert _color_of(drawn, "-20,0") == ovt.COLORS["text"]
    assert {color for text, color in drawn if ovt.empty_color(text, "") == ovt.NEUTRAL_COLOR} == {ovt.NEUTRAL_COLOR}
    drawn.clear()
    no_gap = _race_state()
    no_gap.relative[1].gap_to_player_sec = None
    widget.set_state(no_gap)
    widget.grab()
    assert [color for text, color in drawn if text == "--"].count(ovt.NEUTRAL_COLOR) >= 3  # gap, ultima volta e relogio
    assert texts.count("+1V") == 1 and texts.count("-1V") == 1
    assert not [t for t in texts if ENGLISH_DRAWN.search(t)], texts
    assert not [t for t in texts if t in ovt.OLD_EMPTY_MARKERS or "×" in t or "∞" in t]


def test_retorno_a_pista_em_portugues(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/texto-em-portugues: ESPERE, ATENÇÃO e LIVRE com a distancia em segundos; sem carro, "--"."""
    from src.ui.desktop import bo2_widgets

    drawn = _spy(monkeypatch, bo2_widgets)
    widget = bo2_widgets.Bo2SpotterRejoinWidget()
    widget.resize(480, 78)
    for status, gap, label, gap_txt in (("hold", 0.8, "ESPERE", "0,8 s"), ("caution", 2.44, "ATENÇÃO", "2,4 s"), ("clear", None, "LIVRE", "--")):
        drawn.clear()
        st = RaceState(connected=True, is_on_track=True)
        st.rejoin_active, st.rejoin_status, st.rejoin_gap_sec = True, status, gap
        widget.set_state(st)
        widget.grab()
        assert _texts(drawn) == [label, gap_txt]


# --- overlays/pit-lane-excesso


def test_barra_do_box_avisa_que_o_limite_e_suposto(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/pit-lane-excesso: sem limite da pista, 60 km/h suposto e escrito; com limite, o da pista."""
    from src.ui.desktop import extra_overlays

    drawn = _spy(monkeypatch, extra_overlays)
    widget = extra_overlays.PitLaneBarWidget()
    widget.resize(460, 88)

    def paint(limit: float | None, speed: float, limiter: bool) -> list[str]:
        drawn.clear()
        st = RaceState(connected=True, is_on_track=True, speed_kph=speed)
        st.pit.on_pit_road = True
        st.pit.pit_speed_limit_kph = limit
        st.pit.pit_limiter_on = limiter
        st.diagnostics.pit_repair_left_sec = 12.4
        widget.set_state(st)
        widget.grab()
        return _texts(drawn)

    assumed = paint(None, 58.0, True)
    assert "/ ~60 km/h" in assumed and "LIMITE ~60 (suposto: pista não informou)" in assumed
    assert "LIMITADOR LIGADO" in assumed and "REPARO OBRIG. 12 s" in assumed and "NA VIA DO BOX" in assumed
    real = paint(80.0, 79.0, False)
    assert "/ 80 km/h" in real and "LIMITE 80" in real and "LIMITADOR DESLIGADO" in real
    assert not [t for t in real if "~" in t or "suposto" in t]
    assert not [t for t in (*assumed, *real) if ENGLISH_DRAWN.search(t)]
    # o excesso continua a contar do limite suposto: 62 nao passa, 62,1 passa
    assert ovt.pit_limit(None) == (60.0, True) and ovt.pit_limit(0.0) == (60.0, True) and ovt.pit_limit(80.0) == (80.0, False)
    page = _OVERLAY_RENDERERS["pit_lane"]("", "/assets")
    assert "ovPitLimitText(limRaw)" in page and "ovPitLimitFooter(limRaw)" in page and "const over = hasLim && s > lim + 2;" in page
    assert "|| 60" not in page


# --- overlays/vazio-unico


def test_vazio_e_um_so_em_cor_neutra_com_motivo(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/vazio-unico: "--" neutro no delta, no combustivel e no desgaste, com o motivo onde cabe."""
    from src.ui.desktop import extra_overlays

    drawn = _spy(monkeypatch, extra_overlays)
    delta = extra_overlays.DeltaBarWidget()
    delta.resize(360, 74)
    delta.set_state(RaceState(connected=True, is_on_track=True))
    delta.grab()
    assert _texts(drawn)[:2] == ["--", "sem volta de referência"] and _color_of(drawn, "--") == ovt.NEUTRAL_COLOR

    drawn.clear()
    st = RaceState(connected=True, is_on_track=True, session_type="Practice")
    st.timing.delta_to_best_sec, st.timing.delta_to_optimal_sec = -0.342, None
    delta.set_state(st)
    delta.grab()
    assert _texts(drawn) == ["-0,342 s", "MELHOR -0,342 s", "ÓTIMO --"]

    drawn.clear()
    fuel = extra_overlays.MiniFuelWidget()
    fuel.resize(300, 90)
    st = RaceState(connected=True, is_on_track=True, session_type="Practice")
    st.fuel.level_l = 18.44
    fuel.set_state(st)
    fuel.grab()
    texts = _texts(drawn)
    assert "18,4 L" in texts and "BOX: SEM COMBUSTÍVEL" in texts and "-- (complete uma volta)" in texts
    assert {color for text, color in drawn if text == "--"} == {ovt.NEUTRAL_COLOR}
    assert not [t for t in texts if ENGLISH_DRAWN.search(t)]


def test_cartao_de_pneus_nativo_sem_leitura_nao_sai_verde(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/vazio-unico e overlays/cartao-pneus-mostra-pneu: o cartao nativo le `wear_pct` e `wear_estimated`."""
    st = RaceState(connected=True, is_on_track=True)
    st.pit.stint_laps = 9
    st.tires.fl.wear_pct, st.tires.fl.wear_estimated = 82.0, False
    st.tires.fr.wear_pct, st.tires.fr.wear_estimated = 40.0, True
    drawn = _draw_card(qt, monkeypatch, "tires", st)
    texts = _texts(drawn)
    assert texts[0] == "PNEUS" and "Stint 9 v · SECO" in texts
    assert [t for t in texts if t in ("DE", "DD", "TE", "TD")] == ["DE", "DD", "TE", "TD"]
    assert _color_of(drawn, "82%") == ovt.COLORS["ok"] and _color_of(drawn, "~40%") == ovt.COLORS["warn"]
    assert not [t for t in texts if ENGLISH_DRAWN.search(t) or "--%" in t]
    # na interface antiga ninguem preenche `wear_pct`: o cartao calcula como o OBS, e os dois dizem o mesmo
    legacy = RaceState(connected=True, is_on_track=True)
    legacy.tires.fl.last_pit_wear_pct = 71.0
    obs = serialize_obs_state(legacy)["tires"]
    texts = _texts(_draw_card(qt, monkeypatch, "tires", legacy, drawn))
    for key in ("fl", "fr", "rl", "rr"):
        assert ovt.wear_text(obs[key]["wear_pct"], obs[key]["wear_estimated"]) in texts, key
    assert "71%" in texts
    # sem simulador nao ha leitura nem estimativa: "--" neutro nas quatro, nunca verde
    _draw_card(qt, monkeypatch, "tires", RaceState(), drawn)
    blanks = [color for text, color in drawn if text == "--"]
    assert len(blanks) >= 4 and set(blanks) == {ovt.NEUTRAL_COLOR}


# --- overlays/gap-margem-tendencia


def test_margem_tem_a_mesma_cor_no_mini_e_no_cartao(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/gap-margem-tendencia; overlays/margem-de-combustivel: verde de +0,5 v, ambar de 0 a 0,5, vermelho abaixo."""
    from src.ui.desktop import extra_overlays

    assert [ovt.margin_tone(v) for v in (0.5, 0.44, 0.0, -0.06, None)] == ["ok", "warn", "warn", "bad", "neutral"]
    # a cor decide pelo numero escrito: 0,47 aparece "+0,5 v" e e verde; -0,04 aparece "0,0 v" e e ambar
    assert (ovt.margin_text(0.47), ovt.margin_tone(0.47)) == ("+0,5 v", "ok")
    assert (ovt.margin_text(-0.04), ovt.margin_tone(-0.04)) == ("0,0 v", "warn")
    drawn = _spy(monkeypatch, extra_overlays)
    mini = extra_overlays.MiniFuelWidget()
    mini.resize(300, 90)
    for margin, text, tone in ((0.5, "+0,5 v", "ok"), (0.25, "+0,3 v", "warn"), (-0.5, "-0,5 v", "bad")):
        monkeypatch.setattr(extra_overlays, "display_fuel_margin_laps", lambda _state, value=margin: value)
        drawn.clear()
        st = RaceState(connected=True, is_on_track=True)
        st.fuel.level_l = 10.0 + margin
        mini.set_state(st)
        mini.grab()
        assert _color_of(drawn, text) == ovt.COLORS[tone], text
        _draw_card(qt, monkeypatch, "fuel", st, drawn)
        assert _color_of(drawn, text) == ovt.COLORS[tone], text
    page = _OVERLAY_RENDERERS["apex_ai"]("", "/assets") + _OVERLAY_RENDERERS["mini_fuel"]("", "/assets")
    assert page.count("ovMarginTone(") >= 4 and "m >= 0.5" not in page and "margin < 0" not in page


def test_mini_combustivel_critico_igual_no_nativo_e_no_obs(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/texto-em-portugues: sem margem e com 1,5 volta ou menos, CRÍTICO nos dois; com 1,6, "--"."""
    from src.ui.desktop import extra_overlays

    drawn = _spy(monkeypatch, extra_overlays)
    mini = extra_overlays.MiniFuelWidget()
    mini.resize(300, 90)
    for laps_rem, critical in ((1.5, True), (1.6, False)):
        st = RaceState(connected=True, is_on_track=True, session_type="Practice")
        st.fuel.level_l, st.fuel.laps_remaining = 4.0, laps_rem
        drawn.clear()
        mini.set_state(st)
        mini.grab()
        assert ("CRÍTICO" in _texts(drawn)) is critical and serialize_obs_state(st)["fuel_critical"] is critical
    page = _OVERLAY_RENDERERS["mini_fuel"]("", "/assets")
    assert "const critical = live && !ovIsNum(m) && st.fuel_critical;" in page and "ovT('critical')" in page


def test_frente_e_tras_tem_sinal_cor_e_tendencia_coerentes(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/gap-margem-tendencia e overlays/cor-com-sinal; overlays/gap-frente-e-tras: o cartao de cada lado."""
    from src.ui.desktop import extra_overlays

    card = extra_overlays.GapRivalsWidget._rival_card
    ahead = card("ahead", "P2 #7", "#38bdf8", "Yuji", 0.68, -0.14, 93.512)
    behind = card("behind", "P4 #12", "#f59e0b", "Duda", -1.42, 0.09, 94.108)
    assert ahead[0] == "À FRENTE · PERTO" and ahead[4] == "+0,7 s" and ahead[5] is True
    assert behind[0] == "ATRÁS" and behind[4] == "-1,4 s" and behind[5] is False
    assert ahead[7].name() == ovt.COLORS["warn"] and behind[7].name() == ovt.COLORS["text"]  # a cor nao diz o lado
    assert ahead[6] == "fecha 0,14 s · 1:33.512" and behind[6] == "abre 0,09 s · 1:34.108"
    assert ahead[8].name() == ovt.COLORS["ok"] and behind[8].name() == ovt.COLORS["ok"]  # bom para o piloto
    assert card("ahead", "", "#fff", "X", 2.0, 0.2, 90.0)[8].name() == ovt.COLORS["warn"]
    assert card("behind", "", "#fff", "X", -2.0, -0.2, 90.0)[8].name() == ovt.COLORS["warn"]
    # limites: 1,0 s nao e perto; variacao menor que 0,05 s nao e tendencia
    assert card("behind", "", "#fff", "X", -1.0, 0.049, 90.0)[0] == "ATRÁS"
    assert card("behind", "", "#fff", "X", -0.99, 0.049, 90.0)[0] == "ATRÁS · PERTO"
    assert card("behind", "", "#fff", "X", -0.99, 0.049, 90.0)[6] == "Últ 1:30.000"
    assert ovt.trend_text(0.05) == "abre 0,05 s" and ovt.trend_text(-0.05) == "fecha 0,05 s" and ovt.trend_text(None) == ""
    empty = card("ahead", "", "#475569", ovt.LABELS["no_traffic"], None, None, None)
    assert empty[3] == "Sem tráfego" and empty[4] == "--" and empty[6] == "" and empty[7].name() == ovt.NEUTRAL_COLOR

    drawn = _spy(monkeypatch, extra_overlays)
    widget = extra_overlays.GapRivalsWidget()
    widget.resize(340, 96)
    widget.set_state(_race_state())
    widget.grab()
    texts = _texts(drawn)
    assert "À FRENTE · PERTO" in texts and "+0,7 s" in texts and "ATRÁS" in texts
    assert not [t for t in texts if "▲" in t or "▼" in t or t in ovt.OLD_EMPTY_MARKERS]

    grid = _draw_card(qt, monkeypatch, "grid", _race_state(), drawn)
    assert _color_of(grid, "+0,7 s") == ovt.COLORS["warn"] and _color_of(grid, "-1,4 s") == ovt.COLORS["text"]
    assert "VOCÊ" in _texts(grid) and "+12,3 s" in _texts(grid)
    page = _OVERLAY_RENDERERS["gap_rivals"]("", "/assets")
    assert "cardHtml('ahead', ahead)" in page and "cardHtml('behind', behind)" in page and "ovRivalSideLabel(side, gap)" in page


def test_mapa_mostra_o_gap_no_formato_comum() -> None:
    """overlays/gap-margem-tendencia: o gap da saida do box no mapa, nativo e OBS."""
    from src.ui.desktop.track_map_widget import _format_projection_gap

    assert _format_projection_gap({"traffic_status": "TRÁFEGO", "gap_ahead_sec": 2.44, "gap_behind_sec": 1.2}) == " -1,2 s"
    assert _format_projection_gap({"traffic_status": "AR LIMPO", "gap_ahead_sec": 2.44, "gap_behind_sec": None}) == " +2,4 s"
    assert _format_projection_gap({"traffic_status": "AR LIMPO", "gap_ahead_sec": 60.0}) == ""
    page = _OVERLAY_RENDERERS["track_map"]("", "/assets")
    assert "ovGapSeconds(-proj.gap_behind_sec)" in page and "ovGapSeconds(proj.gap_ahead_sec)" in page


# --- overlays/cor-com-sinal


def test_radar_escreve_a_distancia_sobre_o_carro(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/cor-com-sinal; overlays/radar-de-proximidade: "!!" abaixo de 0,20 s, "!" ate 0,50 s, nada acima."""
    from src.ui.desktop import radar_widget

    drawn = _spy(monkeypatch, radar_widget)
    widget = radar_widget.ForzaRadarWidget()
    widget.resize(260, 260)
    st = RaceState(connected=True, is_on_track=True, car_left_right=1)
    st.relative = [
        _rival(1, 1, "Colado", gap_to_player_sec=0.15),
        _rival(2, 2, "Perto", gap_to_player_sec=-0.4),
        _rival(3, 3, "Longe", gap_to_player_sec=0.9),
        _rival(4, 4, "Voce", gap_to_player_sec=0.0, is_player=True),
    ]
    blips = radar_widget.compute_radar_blips(st)[0]
    assert sorted(b.severity for b in blips) == ["danger", "far", "near"]
    widget.set_state(st)
    widget.grab()
    assert sorted(_texts(drawn)) == ["!", "!!"]
    assert ovt.RADAR_MARKS == {"danger": "!!", "near": "!", "far": ""}
    page = _OVERLAY_RENDERERS["radar"]("", "/assets")
    assert "OV.radar_marks[b.sev]" in page and "ctx.fillText(mark, bx, by)" in page


def test_relativo_do_obs_escreve_a_volta_a_mais() -> None:
    """overlays/cor-com-sinal: o selo "+1V" e "-1V" tambem no Relativo do OBS."""
    page = _OVERLAY_RENDERERS["relative"]("", "/assets")
    assert "ovLapRelMark(r.lap_rel)" in page and "${relBadge}${stBadge}" in page
    assert "ovRelativeGap(r.gap_player)" in page and "Math.abs(r.gap_player)" not in page


# --- overlays/cartao-pneus-mostra-pneu


def test_cartao_pneus_do_obs_mostra_pneu() -> None:
    """overlays/cartao-pneus-mostra-pneu; telemetria/desgaste-num-campo-so: o OBS recebe e mostra o desgaste."""
    st = RaceState(connected=True, is_on_track=True)
    st.pit.stint_laps = 0
    st.tires.fl.last_pit_wear_pct = 82.4
    data = serialize_obs_state(st)
    assert data["tires"]["fl"] == {"wear_pct": 82, "wear_estimated": False}
    assert set(data["tires"]) == {"fl", "fr", "rl", "rr"} and data["stint_laps"] == 0
    assert set(_build_preview_state()["tires"]) == {"fl", "fr", "rl", "rr"}
    page = _OVERLAY_RENDERERS["apex_ai"]("", "/assets")
    branch = re.search(r"if \(kind === 'tires'\) \{(.*?)\n  \}\n", page, re.S)
    assert branch, "o cartao PNEUS tem ramo proprio"
    body = branch.group(1)
    assert "ovWear(pct, Boolean(t.wear_estimated))" in body and "OV.corners[key]" in body and "ovWearTone(pct)" in body
    assert "pit_sv_fuel_l" not in body and "refuel" not in body and "pit_speed_limit_kph" not in body
    rest = page.split(body)[1]
    assert "ovT('refuel')" in rest and "ovT('pit_limit')" in rest and "ovT('pit_plan')" in rest
    assert ovt.js_tables()["corners"] == {"fl": "DE", "fr": "DD", "rl": "TE", "rr": "TD"}


# --- overlays/destravado-ensina-a-travar


def test_overlay_destravado_diz_como_travar(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/destravado-ensina-a-travar; overlays/travado-ignora-mouse: a etiqueta so aparece destravado."""
    from PySide6.QtWidgets import QWidget

    from src.ui.desktop import overlays

    drawn = _spy(monkeypatch, overlays)
    win = overlays.OverlayContainerWindow("pit_lane", "BARRA DO BOX", QWidget(), None)
    win.resize(460, 88)
    win.grab()
    assert drawn == []  # travado nao desenha etiqueta
    win._locked = False
    win.grab()
    assert _texts(drawn) == ["⠿ ARRASTE: BARRA DO BOX", 'Travar: botão no app ou diga "travar overlays"']
    assert CommandRouter.parse_local_actions("travar overlays")[0].params == {"locked": True}
    view = _read("frontend/src/views/OverlaysObsView.tsx")
    assert "'Travados (o clique passa para o jogo)' : 'Destravados (clique aqui para travar)'" in view
    assert "{!locked && (" in view and "“travar overlays”" in view
    for rel in ("frontend/src/views/OverlaysObsView.tsx", "frontend/src/views/HelpView.tsx", "README.md",
                "src/ui/desktop/window.py", "src/ui/desktop/settings_dialog.py", "src/ui/desktop/help_dialog.py"):
        assert "click-through" not in _read(rel).lower(), rel


# --- overlays/posicoes-de-fabrica-sem-sobreposicao


class _Screen:
    HEIGHT = 1080

    def availableGeometry(self) -> Any:
        from PySide6.QtCore import QRect

        return QRect(0, 0, 1920, self.HEIGHT)


def _factory_rects(manager: Any, scale: float) -> dict[str, tuple[int, int, int, int]]:
    from src.ui.desktop.overlays import DEFAULT_OVERLAY_CONFIG

    manager._config["scale"] = scale
    rects = {}
    for oid in manager.windows:
        w, h = manager._compute_target_size(oid, DEFAULT_OVERLAY_CONFIG[oid], scale)
        x, y = manager._default_position(oid, w, h)
        rects[oid] = (x, y, w, h)
    return rects


def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def test_posicoes_de_fabrica_nao_se_cobrem(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/posicoes-de-fabrica-sem-sobreposicao; overlays/fora-da-tela-volta-ao-padrao: so a fabrica muda."""
    from src.ui.desktop import overlays

    monkeypatch.setattr(overlays.QGuiApplication, "primaryScreen", staticmethod(lambda: _Screen()))
    saved = {"pit_lane": {"enabled": True, "x": 300, "y": 190}}
    manager = overlays.OverlayManager(lambda: RaceState(), initial_config=saved)
    try:
        rects = _factory_rects(manager, 1.0)
        assert len(rects) == 11
        assert [rects[oid][1] for oid in overlays.CENTER_STACK] == [18, 104, 186]
        assert rects["pit_lane"][1] + rects["pit_lane"][3] + overlays.CENTER_STACK_GAP == rects["inputs"][1]
        ids = list(rects)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                assert not _overlap(rects[a], rects[b]), f"{a} cobre {b} na escala 1,0"
        for scale in (0.75, 1.25, 1.5):
            at = _factory_rects(manager, scale)
            stack = [at[oid] for oid in overlays.CENTER_STACK]
            for upper, lower in zip(stack, stack[1:]):
                assert upper[1] + upper[3] + overlays.CENTER_STACK_GAP == lower[1], scale
            assert at["pit_lane"][1] + at["pit_lane"][3] + overlays.CENTER_STACK_GAP == at["inputs"][1], scale
        # o radar, no centro da tela, fica livre da coluna central e da barra do box ate 1,25, com ou sem barra de tarefas
        for height in (1080, 1032):
            monkeypatch.setattr(_Screen, "HEIGHT", height)
            for scale in (0.75, 1.0, 1.25):
                at = _factory_rects(manager, scale)
                for oid in (*overlays.CENTER_STACK, "pit_lane", "inputs"):
                    assert not _overlap(at["radar"], at[oid]), f"{oid} cobre o radar em {height} na escala {scale}"
        # posicao ja salva pelo piloto nao e movida, mesmo sendo a antiga de fabrica
        manager._config["scale"] = 1.0
        manager.apply_config(saved)
        assert (manager._config["pit_lane"]["x"], manager._config["pit_lane"]["y"]) == (300, 190)
    finally:
        for win in manager.windows.values():
            win.close()


# --- overlays/nomes-em-portugues


def test_nomes_em_portugues_em_todas_as_listas() -> None:
    """overlays/nomes-em-portugues (projeto/listas-gemeas, armadilha ids-repetidos): um nome so, ids iguais."""
    names = {oid: name for oid, (name, _desc) in ovt.OVERLAY_NAMES.items()}
    assert names == {
        "standings": "Classificação", "relative": "Relativo", "spotter_rejoin": "Spotter e Retorno",
        "inputs": "Pedais e Volante", "radar": "Radar de Proximidade", "pit_lane": "Barra do Box",
        "delta_bar": "Barra de Delta", "gap_rivals": "Frente & Trás", "mini_fuel": "Mini Combustível",
        "track_map": "Mapa da Pista", "apex_ai": "Legenda do Rádio",
    }
    assert set(names) == set(VALID_OVERLAY_IDS) and names["apex_ai"] == radio_caption.OVERLAY_TITLE
    assert len(OBS_OVERLAY_SPECS) == 11
    for oid, label, _w, _h in OBS_OVERLAY_SPECS:
        assert label == ovt.overlay_label(oid) and label.startswith(ovt.overlay_name(oid) + " ("), oid
    for oid, label in LEGACY_OVERLAY_LABELS:
        assert label.startswith(names[oid] + " ("), oid
    assert [oid for oid, _label in LEGACY_OVERLAY_LABELS] == list(names)
    view = _read("frontend/src/views/OverlaysObsView.tsx")
    assert re.findall(r"\{ id: '(\w+)', title: '([^']+)', desc:", view) == list(names.items())
    readme = _read("README.md")
    for (oid, _label, w, h) in OBS_OVERLAY_SPECS:
        if oid != "apex_ai":
            assert f"  * **{ovt.overlay_name(oid)}** (`{w} × {h}`): `obs/{oid}.html`" in readme, oid
    # interface/ajuda-numeros-da-lista: a Ajuda mostra os nomes que recebe em `facts.overlays`
    from src.ui.help_content import help_facts

    assert help_facts()["overlays"] == list(names.values())
    assert "joinNames(overlayNames)" in _read("frontend/src/views/HelpView.tsx")
    for name in names.values():
        assert f"`{name}`" in readme, name
    sources = ("frontend/src/views/OverlaysObsView.tsx", "frontend/src/views/HelpView.tsx", "README.md",
               "src/obs/overlay_server.py", "src/ui/desktop/settings_dialog.py", "src/ui/desktop/overlays.py",
               "src/ui/desktop/help_dialog.py", "src/ui/desktop/window.py", "src/ui/web_bridge.py",
               "src/actions/command_router.py")
    for rel in sources:
        text = _read(rel)
        for old in ovt.OLD_OVERLAY_NAMES:
            assert old not in text, f"{old} em {rel}"
    prompt = _read("src/ai/strategist.py")
    assert '"standings" é a classificação' in prompt and '"pit_lane" é a barra do box' in prompt
    stt = _read("src/audio/local_stt.py")
    for spoken in ("classificação", "relativo", "pedais e volante", "barra do box", "barra de delta", "frente e trás"):
        assert spoken in stt, spoken


def test_titulo_da_janela_nativa_e_o_nome_novo(qt: Any) -> None:
    """overlays/nomes-em-portugues: a janela nativa e a etiqueta usam o nome da tabela."""
    from src.ui.desktop import overlays

    manager = overlays.OverlayManager(lambda: RaceState())
    try:
        for oid, win in manager.windows.items():
            assert win.overlay_title == ovt.overlay_name(oid).upper(), oid
            assert win.windowTitle() == f"Apex AI — {ovt.overlay_name(oid).upper()}"
    finally:
        for win in manager.windows.values():
            win.close()


@pytest.mark.parametrize(
    ("phrase", "target"),
    [
        ("mostra o overlay de classificação", "standings"),
        ("mostra a classificação", "standings"),
        ("mostra o overlay de grid", "standings"),
        ("ativa o standings", "standings"),
        ("ativa o relativo", "relative"),
        ("ativa o relative", "relative"),
        ("liga a barra do box", "pit_lane"),
        ("liga o overlay de pit lane", "pit_lane"),
        ("mostra a barra de delta", "delta_bar"),
        ("ativa o overlay de pedais", "inputs"),
        ("ativa o overlay de inputs", "inputs"),
        ("mostra o overlay frente e tras", "gap_rivals"),
        ("ativa o spotter", "spotter_rejoin"),
        ("liga a legenda do rádio", "apex_ai"),
    ],
)
def test_voz_aceita_nome_novo_e_antigo(phrase: str, target: str) -> None:
    """overlays/nomes-em-portugues: o comando de voz aceita os nomes novos e os antigos."""
    acts = CommandRouter.parse_local_actions(phrase)
    assert [(a.name, a.params) for a in acts] == [("set_overlay", {"target": target, "enabled": True})]


def test_confirmacao_falada_concorda_com_o_nome() -> None:
    """overlays/nomes-em-portugues: o genero do que o engenheiro fala ("classificação ocultada", "relativo ativado")."""
    assert OVERLAY_LABELS["standings"] == "classificação" and OVERLAY_LABELS["pit_lane"] == "barra do box"
    assert _FEMININE_OVERLAYS == frozenset({"standings", "pit_lane", "delta_bar", "apex_ai"})
    for oid, label in OVERLAY_LABELS.items():
        if oid == "all":
            continue
        feminine = label.split()[0] in ("classificação", "barra", "legenda")
        assert (oid in _FEMININE_OVERLAYS) == feminine, oid
        assert not re.search(r"\b(grid|relative|rejoin|inputs|pit lane)\b", label), label
    patches: list[dict[str, Any]] = []
    done = CommandRouter.execute_actions(
        CommandRouter.parse_local_actions("oculta o overlay de classificação"),
        RaceState(connected=True, is_on_track=True),
        PitController(MockTelemetryClient(), announce_confirmations=False),
        overlay_handler=patches.append,
    )
    assert done == ["classificação ocultada"] and patches == [{"standings": {"enabled": False}}]
