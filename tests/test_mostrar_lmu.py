"""Overlays, paginas do OBS e telas: cada jogo mostra so o que tem, e o LMU mostra energia e pneu ao vivo.

O iRacing prova que nada mudou; o LMU prova o comportamento novo. As paginas do OBS e as telas React rodam de
verdade no node, com o quadro de estado que o app envia.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import json
from pathlib import Path
import re
import shutil
import subprocess
from types import SimpleNamespace
from typing import Any

import pytest

from src.main import RaceEngineerApp
from src.obs import overlay_text as ovt
from src.obs.overlay_server import _OVERLAY_RENDERERS, _build_preview_state, serialize_obs_state
from src.telemetry.game import IRACING, LMU, game_profile
from src.telemetry.lmu_mock import LMUMockClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import (
    EnergyState,
    RaceState,
    compute_fuel_strategy,
    display_fuel_margin_laps,
    display_range,
    fuel_margin_critical,
    range_lasts_to_finish,
)
from src.ui.web_bridge import WebUIBridge, _build_banner

ROOT = Path(__file__).resolve().parents[1]
GAME_CLIENTS = {IRACING: MockTelemetryClient, LMU: LMUMockClient}
# O que so o iRacing tem, como aparece escrito
ONLY_IRACING = ("SOF", "iR", "INC", "REBOQUE", "ÓTIMO", "BOX:", "REPARO", "LIMITE")


def _node(script: str) -> Any:
    node = shutil.which("node")
    assert node, "node e necessario para rodar as paginas do OBS e as telas"
    out = subprocess.run(
        [node, "--no-warnings", "-"], input=script, capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=60
    )
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout)


_DOM = """
const els = {};
const gradient = { addColorStop() {} };
const canvas = new Proxy({}, { get: (_t, k) => String(k).startsWith('create') ? () => gradient : () => ({ width: 10 }), set: () => true });
function el() { return { style: {}, innerHTML: '', textContent: '', className: '', getContext: () => canvas }; }
globalThis.document = { getElementById: (id) => (els[id] ??= el()), querySelectorAll: () => [el(), el(), el(), el(), el()] };
globalThis.window = globalThis;
globalThis.location = { search: '' };
globalThis.requestAnimationFrame = () => 0;
globalThis.setTimeout = () => 0;
globalThis.setInterval = () => 0;
globalThis.fetch = () => new Promise(() => {});
"""


def _obs(oid: str, *states: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Roda o script da pagina com esses quadros, em ordem, e devolve cada elemento como ficou."""
    page = _OVERLAY_RENDERERS[oid]("", "/assets")
    script = re.search(r"<script>(.*)</script>", page, re.S)
    assert script
    frames = "".join(f"renderState({json.dumps(s)});" for s in states)
    return _node(f"{_DOM}\n{script.group(1)}\n{frames}\nconsole.log(JSON.stringify(els));")


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _state(game: str) -> RaceState:
    state = GAME_CLIENTS[game]().read_state()
    state.connected = state.is_on_track = True
    return state


def _pit_road(game: str, speed: float, *, stall: bool = False) -> RaceState:
    state = _state(game)
    state.pit.on_pit_road, state.pit.in_pit_stall, state.speed_kph = True, stall, speed
    state.pit.pit_limiter_on = True
    state.pit.pit_speed_limit_kph = None
    return state


@pytest.fixture
def qt(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


Paint = Callable[..., list[tuple[str, float]]]


@pytest.fixture
def paint(qt: Any, monkeypatch: pytest.MonkeyPatch) -> Paint:
    """Pinta um overlay nativo e devolve (texto, largura do retangulo) de cada texto desenhado."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter

    from src.ui.desktop import bo2_widgets, extra_overlays

    drawn: list[tuple[str, float]] = []

    class Painter(QPainter):
        def drawText(self, *args: Any) -> Any:
            drawn.append((str(args[-1]), args[0].width() if isinstance(args[0], QRectF) else 0.0))
            return super().drawText(*args)

    for module in (bo2_widgets, extra_overlays):
        monkeypatch.setattr(module, "QPainter", Painter)
    for name in ("draw_country_flag", "draw_license_irating_pill", "draw_meatball_flag"):
        monkeypatch.setattr(bo2_widgets, name, lambda *_a, _n=name, **_k: drawn.append((f"<{_n}>", 0.0)))

    def run(widget: Any, state: RaceState, size: tuple[int, int] = (650, 360)) -> list[tuple[str, float]]:
        widget.resize(*size)
        if hasattr(widget, "set_live_data"):
            widget.set_live_data(state)
        else:
            widget.set_state(state)
        drawn.clear()
        widget.grab()
        return list(drawn)

    return run


def _words(drawn: list[tuple[str, float]]) -> list[str]:
    return [text for text, _width in drawn]


# --- overlays/so-mostra-o-que-o-jogo-tem


def test_bandeira_do_pais_e_capacidade_so_do_iracing() -> None:
    """overlays/so-mostra-o-que-o-jogo-tem"""
    assert "country" in game_profile(IRACING).capabilities
    assert "country" not in game_profile(LMU).capabilities


def test_classificacao_e_relativo_nativos_por_jogo(paint: Paint) -> None:
    """overlays/so-mostra-o-que-o-jogo-tem: no LMU a coluna some e o nome do piloto ganha o espaco."""
    from src.ui.desktop.bo2_widgets import Bo2RelativeWidget, Bo2StandingsWidget

    for widget_cls in (Bo2StandingsWidget, Bo2RelativeWidget):
        widths = {}
        for game in (IRACING, LMU):
            state = _state(game)
            for row in (*state.standings, *state.relative):
                row.has_meatball = row.is_towing = not row.is_player
            drawn = paint(widget_cls(), state)
            words = _words(drawn)
            own = {"<draw_country_flag>", "<draw_license_irating_pill>", "<draw_meatball_flag>"}
            if game == IRACING:
                assert own <= set(words) and [w for w in words if "SOF" in w]
            else:
                assert not own & set(words)
                assert not [w for w in words if "SOF" in w or "INC" in w or w == "REBOQUE"]
            driver = next(r.driver_name for r in state.standings if r.is_player)
            widths[game] = next(width for text, width in drawn if text and driver.startswith(text.rstrip("…")[:4]))
        assert widths[LMU] >= widths[IRACING] + 90, widget_cls.__name__


def test_classe_unica_nativa_sem_sof_no_lmu(paint: Paint) -> None:
    """overlays/so-mostra-o-que-o-jogo-tem: cabecalho de uma classe so."""
    from src.ui.desktop.bo2_widgets import Bo2StandingsWidget

    for game, has_sof in ((IRACING, True), (LMU, False)):
        state = _state(game)
        for row in state.standings:
            row.car_class_id, row.car_class_name = 7, "GT3"
        words = _words(paint(Bo2StandingsWidget(), state))
        assert ("SOF" in words) is has_sof
        assert str(len(state.standings)) in words


@pytest.mark.parametrize("oid", ["standings", "relative"])
def test_classificacao_e_relativo_do_obs_por_jogo(oid: str) -> None:
    """overlays/so-mostra-o-que-o-jogo-tem: as paginas do OBS leem `caps`; quadro sem `caps` e do iRacing."""
    pages = {}
    for game in (IRACING, LMU):
        state = _state(game)
        for row in (*state.standings, *state.relative):
            row.is_towing = not row.is_player
        for single in (False, True):
            data = serialize_obs_state(state)
            assert data["game"] == game and data["caps"] == sorted(game_profile(game).capabilities)
            if single:
                for row in (*data["standings"], *data["relative"]):
                    row["class_id"] = 7
            pages[game, single] = _obs(oid, data)["root"]["innerHTML"]
            if game == IRACING:
                del data["caps"]
                # o relogio do cabecalho pode virar o minuto entre as duas pinturas
                def no_clock(html: str) -> str:
                    return re.sub(r"<span>\d\d:\d\d</span>", "", html)

                assert no_clock(_obs(oid, data)["root"]["innerHTML"]) == no_clock(pages[game, single])
    for (game, _single), html in pages.items():
        has = game == IRACING
        assert ('class="pill"' in html) is has and ('class="c-flg"' in html) is has
    assert "SOF" in pages[IRACING, True]
    lmu = _plain(pages[LMU, False] + pages[LMU, True])
    assert "SOF" not in lmu and "INC" not in lmu and "REBOQUE" not in lmu
    if oid == "relative":
        assert "INC" in pages[IRACING, False]
    else:
        assert "REBOQUE" in pages[IRACING, False]


def test_barra_de_delta_sem_otimo_no_lmu(paint: Paint) -> None:
    """overlays/so-mostra-o-que-o-jogo-tem: o delta otimo so existe no iRacing, no nativo e no OBS."""
    from src.ui.desktop.extra_overlays import DeltaBarWidget

    for game in (IRACING, LMU):
        state = _state(game)
        state.timing.delta_to_best_sec, state.timing.delta_to_optimal_sec = -0.25, None
        drawn = _words(paint(DeltaBarWidget(), state, (360, 74)))
        page = _obs("delta_bar", serialize_obs_state(state))
        assert "MELHOR -0,250 s" in drawn and page["best"]["textContent"] == "MELHOR -0,250 s"
        optimal = "ÓTIMO --" if game == IRACING else ""
        assert page["opt"]["textContent"] == optimal
        assert [w for w in drawn if "ÓTIMO" in w] == ([optimal] if optimal else [])


# --- overlays/pit-lane-excesso


def test_barra_do_box_sem_limite_no_lmu(paint: Paint) -> None:
    """overlays/pit-lane-excesso: sem limite no jogo, so velocidade, limitador e tempo parado."""
    from src.ui.desktop.extra_overlays import PitLaneBarWidget

    lmu, iracing = PitLaneBarWidget(), PitLaneBarWidget()
    words = _words(paint(lmu, _pit_road(LMU, 120.0), (460, 88)))
    assert "120" in words and "km/h" in words and "LIMITADOR LIGADO" in words and "NA VIA DO BOX" in words
    assert not [w for w in words if "60" in w or "LIMITE" in w or "REPARO" in w]
    paint(lmu, _pit_road(LMU, 0.0, stall=True), (460, 88))
    assert lmu._stop_started_at is not None
    lmu._stop_started_at -= 6.4
    words = _words(paint(lmu, _pit_road(LMU, 0.0, stall=True), (460, 88)))
    assert "PARADA 6,4 s" in words and "PARADO NO BOX" in words
    words = _words(paint(iracing, _pit_road(IRACING, 120.0), (460, 88)))
    assert "/ ~60 km/h" in words and "LIMITE ~60 (suposto: pista não informou)" in words and "SEM REPAROS" in words


def test_barra_do_box_do_obs_sem_limite_no_lmu() -> None:
    """overlays/pit-lane-excesso: na pagina do OBS, a mesma regra."""
    page = _obs("pit_lane", serialize_obs_state(_pit_road(LMU, 120.0)))
    assert page["box"]["className"] == "card visible" and page["bar"]["style"]["visibility"] == "hidden"
    assert _plain(page["spd"]["innerHTML"]) == "120 km/h" and page["bdg"]["textContent"] == "LIMITADOR LIGADO"
    assert page["fr"]["textContent"] == "" and page["rep"]["textContent"] == ""
    page = _obs("pit_lane", serialize_obs_state(_pit_road(IRACING, 120.0)))
    assert page["box"]["className"] == "card visible over" and page["bar"]["style"]["visibility"] == "visible"
    assert _plain(page["spd"]["innerHTML"]) == "120 / ~60 km/h" and page["rep"]["textContent"] == "SEM REPAROS"


def test_barra_do_box_do_obs_conta_o_tempo_parado_no_lmu() -> None:
    """overlays/pit-lane-excesso: o tempo parado e contado na propria pagina."""
    stopped = json.dumps(serialize_obs_state(_pit_road(LMU, 0.0, stall=True)))
    page = _OVERLAY_RENDERERS["pit_lane"]("", "/assets")
    script = re.search(r"<script>(.*)</script>", page, re.S)
    assert script
    texts = _node(
        f"{_DOM}\nlet clock = 1000; Date.now = () => clock;\n{script.group(1)}\nconst st = {stopped};"
        "renderState(st); clock += 6400; renderState(st); const parado = els.rep.textContent;"
        "renderState({...st, in_pit_stall: false}); const saindo = els.rep.textContent;"
        "renderState({...st, in_pit_stall: false, on_pit_road: false}); renderState({...st, in_pit_stall: false});"
        "console.log(JSON.stringify([parado, saindo, els.rep.textContent]));"
    )
    assert texts == ["PARADA 6,4 s", "PARADA 6,4 s", ""]


# --- overlays/margem-de-combustivel e overlays/energia-virtual


def _race(game: str, energy: EnergyState | None) -> RaceState:
    state = RaceState(connected=True, is_on_track=True, session_type="Race", session_state=4, game=game)
    state.fuel.level_l, state.fuel.avg_per_lap_l, state.fuel.laps_remaining = 60.0, 6.0, 10.0
    state.session_laps_remain = 8
    state.energy = energy
    return state


def test_autonomia_e_margem_sao_do_que_acaba_primeiro() -> None:
    """overlays/margem-de-combustivel: menor entre combustivel e energia; sem energia, a conta de antes."""
    iracing = _race(IRACING, None)
    assert display_range(iracing) == (10.0, "fuel")
    assert display_fuel_margin_laps(iracing) == compute_fuel_strategy(iracing)["fuel_margin_laps"] == 2.0
    short = _race(LMU, EnergyState(62.0, 8.4, 7.4))
    assert display_range(short) == (7.4, "energy") and display_fuel_margin_laps(short) == -0.6
    plenty = _race(LMU, EnergyState(95.0, 5.0, 19.0))
    assert display_range(plenty) == (10.0, "fuel") and display_fuel_margin_laps(plenty) == 2.0
    unknown = _race(LMU, EnergyState(100.0))
    assert display_range(unknown) == (10.0, "fuel") and display_fuel_margin_laps(unknown) == 2.0
    for state in (short, iracing):
        state.session_type = "Practice"
    assert display_fuel_margin_laps(short) == -0.6 and display_fuel_margin_laps(iracing) == 2.0
    short.session_laps_remain = None
    assert display_fuel_margin_laps(short) is None


def test_sem_margem_e_energia_no_fim_e_critico() -> None:
    """overlays/margem-de-combustivel: o CRITICO tambem olha a energia."""
    state = _race(LMU, EnergyState(10.0, 8.4, 1.2))
    state.session_laps_remain = None
    state.session_type = "Practice"
    assert fuel_margin_critical(state) is True
    state.energy = None
    assert fuel_margin_critical(state) is False


def test_mini_combustivel_mostra_energia(paint: Paint) -> None:
    """overlays/energia-virtual; overlays/margem-de-combustivel: nativo e OBS escrevem o mesmo."""
    from src.ui.desktop.extra_overlays import MiniFuelWidget

    cases = [
        (_race(LMU, EnergyState(62.0, 8.4, 7.4)), "AUT. ENERGIA", "7,4 v", "-0,6 v", "ENERGIA 62% · 7,4 v"),
        (_race(LMU, EnergyState(100.0)), "AUTONOMIA", "10,0 v", "+2,0 v", "ENERGIA 100%"),
        (_race(LMU, None), "AUTONOMIA", "10,0 v", "+2,0 v", ""),
        (_race(IRACING, None), "AUTONOMIA", "10,0 v", "+2,0 v", "BOX: SEM COMBUSTÍVEL"),
    ]
    for state, label, laps, margin, footer in cases:
        words = _words(paint(MiniFuelWidget(), state, (300, 84)))
        assert words == ["TANQUE", "60,0 L", label, laps, "MARGEM", margin, footer, "6,00 L por volta"]
        page = _obs("mini_fuel", serialize_obs_state(state))
        shown = [page[key]["textContent"] for key in ("tank", "autoK", "auto", "marg", "pit", "avg")]
        assert shown == ["60,0 L", label, laps, margin, footer, "6,00 L por volta"]


def test_mini_combustivel_redesenha_quando_a_energia_muda(qt: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/energia-virtual: a energia entra na conta do que mudou na tela."""
    from src.ui.desktop.extra_overlays import MiniFuelWidget

    widget = MiniFuelWidget()
    widget.set_state(_race(LMU, EnergyState(62.0, 8.4, 20.0)))
    calls: list[int] = []
    monkeypatch.setattr(widget, "update", lambda: calls.append(1))
    widget.set_state(_race(LMU, EnergyState(62.0, 8.4, 20.0)))
    assert calls == []
    widget.set_state(_race(LMU, EnergyState(61.0, 8.4, 19.9)))
    assert calls == [1]


def test_textos_novos_iguais_no_python_e_no_javascript() -> None:
    """overlays/energia-virtual; overlays/cartao-pneus-mostra-pneu: espelho em JavaScript das funcoes novas."""
    energy = [(62.4, 7.44), (100.0, None), (None, None), (0.0, 0.0)]
    tires = [("M", 88.4), (None, None), ("W", 40.0), ("X", 70.0)]
    script = (
        f"{ovt.shared_js()}\nconsole.log(JSON.stringify(["
        f"{json.dumps(energy)}.map((a) => ovEnergy(...a)), {json.dumps(tires)}.map((a) => ovLiveTire(...a)),"
        "['fuel', 'energy', undefined].map(ovRangeLabel)]));"
    )
    assert _node(script) == [
        [ovt.energy_text(*a) for a in energy],
        [ovt.live_tire_text(*a) for a in tires],
        [ovt.range_label(a) for a in ("fuel", "energy", None)],
    ]
    assert ovt.energy_text(62.4, 7.44) == "ENERGIA 62% · 7,4 v" and ovt.live_tire_text("M", 88.4) == "Médio · 88°C"


# --- overlays/cartao-pneus-mostra-pneu e overlays/cartoes-de-contexto


def _with_talk(state: RaceState, text: str) -> dict[str, Any]:
    data = serialize_obs_state(state)
    data["apex_live"] = {
        "voice_phase": "listening", "show_context_cards": True, "last_pilot": {"text": text}, "caption": None,
        "last_activity_ts": 4_000_000_000, "feed_count": 1,
    }
    return data


def _card_words(paint: Paint, state: RaceState, card: str) -> list[str]:
    from src.ui.desktop.extra_overlays import ApexAIOverlayWidget

    widget = ApexAIOverlayWidget()
    widget.set_show_context_cards(True)
    widget._active_card, widget._last_card_ts = card, 1e12
    return _words(paint(widget, state, (460, 330)))


def test_cartao_pneus_com_leitura_na_pista(paint: Paint) -> None:
    """overlays/cartao-pneus-mostra-pneu: composto e temperatura de cada roda so no jogo que informa na pista."""
    lmu, iracing = _state(LMU), _state(IRACING)
    words = _card_words(paint, lmu, "tires")
    assert {"Médio · 88°C", "Médio · 91°C", "Duro · 84°C", "Duro · 86°C"} <= set(words)
    assert not [w for w in words if "bar" in w or w.startswith("~")]
    assert [w for w in _card_words(paint, iracing, "tires") if "bar" in w or w == "--  ·  --"]

    page = _plain(_obs("apex_ai", _with_talk(lmu, "como estão os pneus?"))["ctxBody"]["innerHTML"])
    assert "Médio · 88°C" in page and "Duro · 86°C" in page and "~" not in page
    data = _with_talk(iracing, "como estão os pneus?")
    assert set(data["tires"]["fl"]) == {"wear_pct", "wear_estimated"}
    page = _plain(_obs("apex_ai", data)["ctxBody"]["innerHTML"])
    assert "°C" not in page and "DE" in page


def test_conversa_de_box_nao_abre_cartao_no_lmu(paint: Paint) -> None:
    """overlays/cartoes-de-contexto: sem plano de box no jogo, o cartao dele nao abre."""
    from src.ui.desktop.extra_overlays import ApexAIOverlayWidget

    for game, card in ((IRACING, "pit"), (LMU, None)):
        widget = ApexAIOverlayWidget()
        widget.set_show_context_cards(True)
        widget.set_live_data(_state(game), {"last_pilot": {"text": "o que tá marcado no box?"}})
        assert widget._active_card == card
        page = _obs("apex_ai", _with_talk(_state(game), "o que tá marcado no box?"))
        assert page["ctxCard"]["className"] == ("ctx-card show" if card else "ctx-card")


def test_cartoes_de_grid_e_combustivel_por_jogo(paint: Paint) -> None:
    """overlays/so-mostra-o-que-o-jogo-tem; overlays/margem-de-combustivel: cartoes do overlay Apex AI."""
    for game in (IRACING, LMU):
        grid = _card_words(paint, _state(game), "grid")
        sub = _obs("apex_ai", _with_talk(_state(game), "como está o grid?"))["ctxSub"]["textContent"]
        assert bool([w for w in grid if "SOF" in w]) is (game == IRACING) is ("SOF" in sub)
    state = _race(LMU, EnergyState(62.0, 8.4, 7.4))
    native = _card_words(paint, state, "fuel")
    page = _obs("apex_ai", _with_talk(state, "como está o combustível?"))
    body = _plain(page["ctxBody"]["innerHTML"])
    assert page["ctxSub"]["textContent"] == "ENERGIA 62% · 7,4 v"
    for text in ("AUT. ENERGIA", "7,4 v", "-0,6 v"):
        assert text in native and text in body
    assert "ENERGIA 62% · 7,4 v" in native
    assert [w for w in _card_words(paint, _race(IRACING, None), "fuel") if w.startswith("Média:")]


# --- overlays/obs-preview-nao-cobre-o-real


def test_previa_e_do_jogo_ativo() -> None:
    """overlays/obs-preview-nao-cobre-o-real: a amostra do LMU e Le Mans, com as classes, energia e pneu por roda."""
    iracing, lmu = _build_preview_state(), _build_preview_state(LMU)
    assert iracing["game"] == IRACING and iracing["track_name"] == "Interlagos" and iracing["energy_pct"] is None
    assert {r["class_name"] for r in iracing["standings"]} == {"LMP3", "GT3", "BMW M2"}
    assert set(iracing) == set(lmu)
    assert lmu["caps"] == sorted(game_profile(LMU).capabilities) and lmu["track_name"] == "Circuit de la Sarthe"
    assert {r["class_name"] for r in lmu["standings"]} == {"Hypercar", "LMP2", "LMGT3"}
    assert sum(r["is_player"] for r in lmu["standings"]) == 1
    assert all(r["ir_k"] in (None, "", "-.-k", "--") for r in lmu["standings"])
    logos = ROOT / "assets" / "car_logos"
    assert all((logos / r["logo"]).is_file() for r in lmu["standings"] if r["logo"])
    assert _obs("mini_fuel", lmu)["pit"]["textContent"] == "ENERGIA 62% · 7,4 v"
    assert all({"compound", "temp_c"} <= set(t) for t in lmu["tires"].values())
    spoken_text = json.dumps(lmu["apex_live"], ensure_ascii=False).lower()
    assert "programado" not in spoken_text and "prepara o box" not in spoken_text
    for oid in ("standings", "relative", "pit_lane", "delta_bar", "mini_fuel", "apex_ai"):
        html = json.dumps(_obs(oid, lmu), ensure_ascii=False)
        assert not [w for w in ONLY_IRACING if re.search(rf"\b{w}", html)], oid


def test_servidor_do_obs_serve_a_previa_do_jogo_ativo(tmp_path: Path) -> None:
    """overlays/obs-preview-nao-cobre-o-real: so com o jogo fechado, e com o desenho da pista do jogo."""
    from urllib.request import urlopen

    from src.obs.overlay_server import OBSOverlayServer
    from src.telemetry.track_map import build_interlagos_preset, build_le_mans_preset, find_track_preset

    current = {"state": RaceState(connected=False, game=LMU)}
    server = OBSOverlayServer(get_state=lambda: current["state"], port=14861, local_dir=tmp_path / "obs")

    def get(path: str) -> dict[str, Any]:
        with urlopen(f"http://127.0.0.1:14861{path}", timeout=5) as answer:
            return json.loads(answer.read())

    assert server.start(sync_files=False), server.last_error
    try:
        assert get("/api/state?preview=1")["track_name"] == "Circuit de la Sarthe"
        assert get("/api/state")["connected"] is False and get("/api/state")["game"] == LMU
        assert get("/api/track_map?preview=1")["points"] == [list(p) for p in build_le_mans_preset()]
        current["state"] = RaceState(connected=False, game=IRACING)
        assert get("/api/state?preview=1")["track_name"] == "Interlagos"
        assert get("/api/track_map?preview=1")["points"] == [list(p) for p in build_interlagos_preset()]
        current["state"] = _state(LMU)
        assert get("/api/state?preview=1")["preview"] is False
    finally:
        server.stop(grace_sec=0.0)
    # o catalogo que o iRacing consulta nao ganhou a pista
    assert find_track_preset("Circuit des 24 Heures du Mans") is None and find_track_preset("Le Mans") is None


# --- interface/so-mostra-o-que-o-jogo-tem e interface/energia-e-pneus-ao-vivo


@pytest.fixture
def make_app(tmp_path: Path) -> Iterator[Callable[[str], RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(game: str) -> RaceEngineerApp:
        app = RaceEngineerApp(
            load_settings(ROOT / "config" / "settings.default.yaml"), config_path=tmp_path / f"{game}.yaml",
            env_path=tmp_path / ".env", mode="mock", game=game, dry_run_audio=True, enable_voice=False,
        )
        app._latest_state = app.telemetry.read_state()
        apps.append(app)
        return app

    yield build
    for a in apps:
        a.stop()


_ENTRY = """
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { PitWallView } from './views/PitWallView';
import { FocusModeView } from './views/FocusModeView';
import { CompanionDashView } from './views/CompanionDashView';
import { AllInOneDashboardView } from './views/AllInOneDashboardView';
import { GridMapView } from './views/GridMapView';
import { TelemetryView } from './views/TelemetryView';
import { TopBar } from './components/TopBar';
const views = { PitWallView, FocusModeView, CompanionDashView, AllInOneDashboardView, GridMapView, TelemetryView, TopBar };
const noop = () => () => {};
globalThis.render = (name, state) => renderToStaticMarkup(React.createElement(views[name], {
  state, theme: 'dark', wsConnected: true, subscribeFast: noop, requestedSubView: null, navSeq: 0, fontScale: 100,
}));
"""


@pytest.fixture(scope="module")
def screens(tmp_path_factory: pytest.TempPathFactory) -> Callable[[dict[str, Any], str], str]:
    """Compila as telas uma vez e as desenha no node com o quadro de estado da ponte."""
    node = shutil.which("node")
    assert node, "node e necessario para desenhar as telas"
    bundle = tmp_path_factory.mktemp("telas") / "telas.cjs"
    build = (
        "require('./frontend/node_modules/esbuild').buildSync({"
        f"stdin: {{ contents: {json.dumps(_ENTRY)}, resolveDir: 'frontend/src', loader: 'tsx' }},"
        "bundle: true, platform: 'node', format: 'cjs', logLevel: 'error', jsx: 'automatic',"
        "loader: { '.png': 'dataurl', '.svg': 'dataurl', '.css': 'empty' },"
        f"outfile: {json.dumps(bundle.as_posix())} }}); console.log('1');"
    )
    assert _node(build) == 1

    def render(payload: dict[str, Any], view: str) -> str:
        script = (
            "const store = { getItem: () => null, setItem() {} };"
            "globalThis.window = Object.assign(globalThis, { location: { hostname: '127.0.0.1', search: '', pathname: '/' },"
            "localStorage: store, sessionStorage: store, matchMedia: () => ({ matches: false }) });"
            f"require({json.dumps(bundle.as_posix())});"
            f"console.log(JSON.stringify(render({json.dumps(view)}, {json.dumps(payload)})));"
        )
        return _node(script)

    return render


def _payload(app: RaceEngineerApp) -> dict[str, Any]:
    """Quadro da ponte com o pior caso: reparo, guincho, bandeira de reparo e conversa sobre tudo."""
    payload = json.loads(json.dumps(WebUIBridge(app).build_state_payload()))
    payload["session"]["active_flags"] = ["repair"]
    payload["diagnostics"] |= {"pit_repair_left_sec": 12, "pit_opt_repair_left_sec": 5}
    for row in (*payload["standings"], *payload["relative"]):
        row["towing"] = row["meatball"] = not row["is_player"]
    payload["feed"] = [
        {"kind": "pilot", "type": "pilot", "label": "PILOTO", "id": 1, "tag": "PILOTO", "time": "10:00",
         "text": "combustível, pneu e o que tem no box"},
    ]
    return payload


TITLE_ONLY_IRACING = (
    "Força do grid", "iRating", "Licença", "-- iR", "Incidentes", "GUINCHO", "Bandeira de reparo", "volta ideal", "Reparo",
    "Sem danos", "REPARO", "data-pit-action", "data-chat-macro", "Plano de Box", "SOF", "Temperatura na última parada", "est.",
)


@pytest.mark.parametrize(
    "view", ["PitWallView", "FocusModeView", "CompanionDashView", "AllInOneDashboardView", "GridMapView", "TopBar"]
)
def test_telas_escondem_o_que_o_lmu_nao_tem(
    make_app: Callable[[str], RaceEngineerApp], screens: Callable[[dict[str, Any], str], str], view: str
) -> None:
    """interface/so-mostra-o-que-o-jogo-tem: a tela de verdade, com o quadro de cada jogo."""
    iracing = screens(_payload(make_app(IRACING)), view)
    html = screens(_payload(make_app(LMU)), view)
    left = [w for w in TITLE_ONLY_IRACING if w in html]
    assert left == []
    assert [w for w in TITLE_ONLY_IRACING if w in iracing], "o iRacing continua mostrando"


def test_linha_no_lugar_dos_botoes_de_box(
    make_app: Callable[[str], RaceEngineerApp], screens: Callable[[dict[str, Any], str], str]
) -> None:
    """interface/so-mostra-o-que-o-jogo-tem: Pit Wall e celular dizem que o box se marca no jogo."""
    line = "No Le Mans Ultimate o box se marca no próprio jogo; o engenheiro só aconselha."
    iracing, lmu = _payload(make_app(IRACING)), _payload(make_app(LMU))
    for view, buttons in (("PitWallView", 8), ("CompanionDashView", 6)):
        assert line in screens(lmu, view)
        html = screens(iracing, view)
        assert html.count("data-pit-action") == buttons and "data-pit-in-game" not in html


def test_telas_mostram_energia_e_pneu_da_pista(
    make_app: Callable[[str], RaceEngineerApp], screens: Callable[[dict[str, Any], str], str]
) -> None:
    """interface/energia-e-pneus-ao-vivo: as quatro telas, com a energia que limita e cada roda da pista."""
    app = make_app(LMU)
    app._latest_state.energy = EnergyState(62.0, 8.4, 2.4)
    app._latest_state.fuel.laps_remaining = 6.0
    payload = _payload(app)
    assert payload["fuel"]["laps_remaining"] == 6.0  # o processo dos overlays refaz a conta com os dois
    assert (payload["fuel"]["range_laps"], payload["fuel"]["range_limit"]) == (2.4, "energy")
    iracing = _payload(make_app(IRACING))
    assert iracing["fuel"]["range_laps"] == iracing["fuel"]["laps_remaining"]
    assert iracing["fuel"]["range_limit"] == "fuel" and iracing["tires"]["fl"]["live"] is False
    for view in ("PitWallView", "FocusModeView", "CompanionDashView", "AllInOneDashboardView"):
        html = screens(payload, view)
        assert "Energia <strong>62% · 2,4 v</strong>" in html, view
        assert "Aut. energia" in html, view
        for text in ("Médio", "Duro", "88 °C", "84 °C", "Temperatura do pneu na pista", "Borracha que resta, medida na pista."):
            assert text in html, f"{text} em {view}"
        old = screens(iracing, view)
        assert "data-energy" not in old and "Autonomia" in old and "Aut. energia" not in old
        assert "Temperatura do pneu na pista" not in old and "ainda dá: ela acaba" not in old
        # o iRacing nao ganha dica que nao tinha: so o bloco de pneu do Pit Wall explicava a temperatura
        assert ("Temperatura na última parada no box" in old) is (view in ("PitWallView", "FocusModeView"))


def _short_on_energy() -> RaceState:
    """Tanque para 10 voltas, energia para 1,2, e faltam 8."""
    state = _race(LMU, EnergyState(10.0, 8.4, 1.2))
    state.timing.current_lap = 0
    return state


def test_abastecer_nao_diz_ok_quando_falta_energia(
    make_app: Callable[[str], RaceEngineerApp], screens: Callable[[dict[str, Any], str], str]
) -> None:
    """interface/energia-e-pneus-ao-vivo: a conta de litros so olha o tanque."""
    app = make_app(LMU)
    app._latest_state = _short_on_energy()
    html = screens(json.loads(json.dumps(WebUIBridge(app).build_state_payload())), "AllInOneDashboardView")
    assert html.count(">ENERGIA<") == 2 and ">OK<" not in html
    app._latest_state.energy = None
    html = screens(json.loads(json.dumps(WebUIBridge(app).build_state_payload())), "AllInOneDashboardView")
    assert html.count(">OK<") == 2 and ">ENERGIA<" not in html


def test_faixa_das_telas_fala_do_que_acaba_primeiro() -> None:
    """interface/energia-e-pneus-ao-vivo; overlays/margem-de-combustivel: o aviso escrito no alto da tela."""
    state = _short_on_energy()
    assert _build_banner(state)["text"] == "ENERGIA VIRTUAL CRÍTICA — BOX NESTA VOLTA"
    state.energy = EnergyState(20.0, 8.4, 2.4)
    assert _build_banner(state)["text"] == "ENERGIA VIRTUAL BAIXA — PLANEJE O BOX"
    state.session_laps_remain = 2
    assert range_lasts_to_finish(state) and _build_banner(state)["text"] == ""
    fuel_only = _race(IRACING, None)
    for laps, text in ((1.4, "COMBUSTÍVEL CRÍTICO — BOX NESTA VOLTA"), (2.9, "COMBUSTÍVEL BAIXO — PLANEJE O BOX"), (5.0, "")):
        fuel_only.fuel.laps_remaining, fuel_only.fuel.level_l = laps, laps * 6.0
        assert _build_banner(fuel_only)["text"] == text


def test_analise_pos_corrida_da_interface_antiga_por_jogo(qt: Any, make_app: Callable[[str], RaceEngineerApp]) -> None:
    """interface/so-mostra-o-que-o-jogo-tem: sem incidentes, e "Online" acha a sessao que o LMU grava."""
    from src.ui.desktop.analytics_dialog import PostRaceAnalyticsDialog

    for game, online, badge in ((IRACING, "online_official", "ONLINE NÃO-OFICIAL"), (LMU, "online_unofficial", "ONLINE")):
        dlg = PostRaceAnalyticsDialog(make_app(game))
        own = game == IRACING
        assert list(dlg._filter_btns) == ["all", online, "offline"]
        assert dlg._kpi_vals["inc"].parentWidget().isHidden() is not own
        assert not dlg._kpi_vals["pb"].parentWidget().isHidden()
        dlg._apply_session_view({"environment": "online_unofficial", "laps": []}, {})
        assert dlg._lbl_env_badge.text() == badge
        dlg._store = SimpleNamespace(list_sessions=lambda *_a: [{"environment": online, "incidents": 3}],
                                     load_session_telemetry=lambda _p: None)
        dlg._cb_combo.addItem("a", {"car_slug": "a", "track_slug": "b", "profile": {}})
        dlg._cb_combo.setCurrentIndex(dlg._cb_combo.count() - 1)
        dlg._populate_sessions()
        assert dlg._list_sessions.item(0).text().endswith("· 3x") is own
        dlg.close()


def test_carro_do_lmu_sem_energia_nao_mostra_energia(
    make_app: Callable[[str], RaceEngineerApp], screens: Callable[[dict[str, Any], str], str]
) -> None:
    """interface/energia-e-pneus-ao-vivo: LMP2, por exemplo, nao usa energia virtual."""
    app = make_app(LMU)
    app._latest_state.energy = None
    html = screens(_payload(app), "PitWallView")
    assert "data-energy" not in html and "Autonomia" in html


def _ts(expr: str) -> Any:
    node = shutil.which("node")
    assert node
    script = f"import * as m from './frontend/src/config/format.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_filtro_online_unico_no_jogo_sem_sessao_oficial() -> None:
    """interface/so-mostra-o-que-o-jogo-tem: na Telemetria do LMU, Oficial e Nao oficial viram Online."""
    lmu = json.dumps({"capabilities": sorted(game_profile(LMU).capabilities)})
    iracing = json.dumps({"capabilities": sorted(game_profile(IRACING).capabilities)})
    envs = "['online_official', 'online_unofficial', 'offline', 'mock']"
    assert _ts(f"m.environmentFilters({lmu}).map((f) => f[1])") == ["Todas", "Online", "Offline"]
    assert _ts(f"m.environmentFilters({iracing}).map((f) => f[1])") == ["Todas", "Oficial", "Não oficial", "Offline"]
    assert _ts(f"{envs}.map((e) => m.environmentLabel(e, {lmu}))") == ["Online", "Online", "Offline", "Demonstração"]
    assert _ts(f"{envs}.map((e) => m.matchesEnvironment(e, 'online', {lmu}))") == [True, True, False, False]
    assert _ts(f"{envs}.map((e) => m.matchesEnvironment(e, 'online_official', {iracing}))") == [True, False, False, False]
    # filtro que ficou do outro jogo vale "Todas"
    assert _ts(f"{envs}.map((e) => m.matchesEnvironment(e, 'online_official', {lmu}))") == [True] * 4


def test_capacidades_das_telas_batem_com_a_tabela_do_python() -> None:
    """interface/so-mostra-o-que-o-jogo-tem: sem a lista no quadro, vale o iRacing."""
    caps = sorted(game_profile(IRACING).capabilities | game_profile(LMU).capabilities)
    for state, game in (("null", IRACING), ("{}", IRACING)):
        have = _ts(f"{json.dumps(caps)}.filter((c) => m.hasCap({state}, c))")
        assert set(have) == game_profile(game).capabilities


def test_telemetria_sem_incidentes_no_lmu(
    make_app: Callable[[str], RaceEngineerApp], screens: Callable[[dict[str, Any], str], str]
) -> None:
    """interface/so-mostra-o-que-o-jogo-tem: a tela de Telemetria usa o filtro do jogo."""
    lmu = screens(_payload(make_app(LMU)), "TelemetryView")
    iracing = screens(_payload(make_app(IRACING)), "TelemetryView")
    assert ">Online<" in lmu and ">Oficial<" not in lmu
    assert ">Oficial<" in iracing and ">Não oficial<" in iracing
    source = (ROOT / "frontend" / "src" / "views" / "TelemetryView.tsx").read_text(encoding="utf-8")
    assert source.count(".incidents}x`") == source.count("showIncidents && ` · ${") == 2


def test_interface_antiga_por_jogo(qt: Any, make_app: Callable[[str], RaceEngineerApp]) -> None:
    """interface/so-mostra-o-que-o-jogo-tem; interface/energia-e-pneus-ao-vivo: a janela em PySide6."""
    from src.ui.desktop.window import PitWallWindow

    app = make_app(IRACING)
    win = PitWallWindow(app)
    try:
        lmu_state = _state(LMU)
        lmu_state.energy = EnergyState(62.0, 8.4, 2.4)
        lmu_state.fuel.laps_remaining = 6.0
        iracing_state = _state(IRACING)
        iracing_state.sof = 2400
        for state in (iracing_state, lmu_state, iracing_state):
            own = state.game == IRACING
            app._latest_state = state
            win._refresh_ui()
            buttons = (*win._pit_buttons, *win._chat_buttons, win._tiles["motor"], win._tiles["box"])
            assert len(buttons) == 15 and all(b.isHidden() is not own for b in buttons)
            assert win._d_rep_req.isHidden() is win._d_rep_opt.isHidden() is not own
            assert ("INC:" in win._lbl_player_car.text()) is own and ("SOF" in win._lbl_top_left.text()) is own
            assert ("iRating" in win._tile_actions["rivais"]) is own and ("incidentes" in win._tile_actions["danos"]) is own
            assert win._tire_fl._live is not own and win._lbl_energy.isHidden() is own
            if not own:
                assert win._lbl_energy.text() == "ENERGIA 62% · 2,4 v" and win._lbl_fuel_laps.text() == "2.4 VOLTAS"
                assert win._lbl_fuel_range_k.text() == "AUT. ENERGIA:"
                assert (win._tire_fl._temp_c, win._tire_fl._compound, win._tire_rl._compound) == (88.0, "M", "H")
                lap = state.timing.current_lap
                assert win._banner._sub_text == f"JANELA DE PIT: VOLTAS {lap + 1}–{lap + 2}"  # a da energia, nao a do tanque
                assert win._lbl_tires_title.text() == "PNEUS (NA PISTA)"
            else:
                assert win._lbl_fuel_range_k.text() == "AUTONOMIA:"
                assert win._tire_fl._pressure == state.tires.fl.cold_pressure_bar
    finally:
        win._force_quit = True
        win.close()
