"""Revisão geral, T3: overlays Qt e interface antiga (SPEC-20261231-1522-revisao-geral)."""

from __future__ import annotations

import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from src.telemetry.state import RaceState, RivalInfo, display_fuel_margin_laps
from src.ui.desktop import bo2_widgets, extra_overlays, update_dialog
from src.ui.desktop.bo2_widgets import fit_multiclass_items
from src.ui.desktop.extra_overlays import ApexAIOverlayWidget, GapRivalsWidget
from src.ui.desktop.overlays import DEFAULT_OVERLAY_CONFIG, _META_KEYS, OverlayManager
from src.ui.desktop.radar_widget import ForzaRadarWidget
from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS
from src.ui.desktop.window import PitWallWindow, fuel_margin_label
from src.updater.updater import ReleaseInfo

PLAYER_IR = 4242


@pytest.fixture()
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def _car(idx: int, pos: int, **kw) -> RivalInfo:
    base = dict(car_idx=idx, driver_name=f"Piloto {idx}", car_number=str(idx), position=pos, lap_dist_pct=0.5, on_pit_road=False, irating=1500)
    base.update(kw)
    return RivalInfo(**base)


def _single_class_state(n: int = 30, player_pos: int = 15) -> RaceState:
    grid = [_car(i, i, class_position=i, car_class_id=1, car_class_name="GT3") for i in range(1, n + 1)]
    grid[player_pos - 1].is_player = True
    grid[player_pos - 1].irating = PLAYER_IR
    rel = [_car(i, i, car_class_id=1, gap_to_player_sec=float(player_pos - i)) for i in range(1, n + 1)]
    rel[player_pos - 1].is_player = True
    rel[player_pos - 1].irating = PLAYER_IR
    return RaceState(connected=True, is_on_track=True, session_type="Race", standings=grid, relative=rel)


def _multiclass_state(n_classes: int, per_class: int = 5) -> RaceState:
    grid: list[RivalInfo] = []
    pos = 0
    for c in range(n_classes):
        for k in range(per_class):
            pos += 1
            grid.append(_car(pos, pos, class_position=k + 1, car_class_id=10 + c, car_class_name=f"C{c}"))
    grid[-1].is_player = True  # último carro da última classe: o primeiro a sumir num corte pelo fim
    grid[-1].irating = PLAYER_IR
    return RaceState(connected=True, is_on_track=True, session_type="Race", standings=grid)


def _painted_iratings(monkeypatch, widget) -> list[int | None]:
    """Uma chamada da pílula de licença por linha realmente pintada; devolve o iRating de cada uma."""
    seen: list[int | None] = []
    monkeypatch.setattr(bo2_widgets, "draw_license_irating_pill", lambda _p, _r, _l, _s, irating, *_a, **_k: seen.append(irating))
    widget.grab()
    return seen


def _manager(qapp, state: RaceState, scale: float, rows: int = 10, side: int = 4) -> OverlayManager:
    mgr = OverlayManager(
        get_state=lambda: state,
        initial_config={
            "scale": scale,
            "standings_rows": rows,
            "relative_each_side": side,
            "standings": {"enabled": True},
            "relative": {"enabled": True},
        },
    )
    qapp.processEvents()
    mgr.standings_widget.set_state(state)
    mgr.relative_widget.set_state(state)
    return mgr


# --- overlays/linhas-em-escala-baixa -------------------------------------------------------


@pytest.mark.parametrize("scale", [0.75, 0.80, 1.0, 1.5])
@pytest.mark.parametrize("rows", [6, 10, 14, 20])
def test_standings_pinta_as_linhas_configuradas_em_qualquer_escala(qapp, monkeypatch, scale, rows) -> None:
    """overlays/linhas-em-escala-baixa: conta as linhas pintadas na janela que o gerenciador dimensionou."""
    mgr = _manager(qapp, _single_class_state(), scale, rows=rows)
    try:
        widget = mgr.standings_widget
        assert widget.height() == mgr.windows["standings"].height() - 8
        painted = _painted_iratings(monkeypatch, widget)
        assert len(painted) == rows
        assert PLAYER_IR in painted
    finally:
        mgr.close_all()


@pytest.mark.parametrize("scale", [0.75, 0.80, 1.0, 1.5])
@pytest.mark.parametrize("side", [2, 4, 6])
def test_relative_pinta_os_carros_de_cada_lado_em_qualquer_escala(qapp, monkeypatch, scale, side) -> None:
    """overlays/linhas-em-escala-baixa: piloto mais `side` carros de cada lado, sem perder nenhum."""
    mgr = _manager(qapp, _single_class_state(), scale, side=side)
    try:
        painted = _painted_iratings(monkeypatch, mgr.relative_widget)
        assert len(painted) == side * 2 + 1
        assert painted[side] == PLAYER_IR
    finally:
        mgr.close_all()


def test_altura_minima_e_o_limite_exato_das_linhas() -> None:
    """overlays/linhas-em-escala-baixa: na altura calculada cabem N linhas; um pixel a menos, N-1."""
    for w in (390.0, 479.0, 642.0, 967.0):
        _n, _s, top_h, row_h, sub_h, _c = bo2_widgets.standings_metrics(w)
        h = bo2_widgets.standings_height_for_rows(w, 10)
        assert int((h - top_h - sub_h - 4) // row_h) == 10
        assert int((h - row_h - top_h - sub_h - 4) // row_h) == 9
        _n, _s, hdr_h, ftr_h, r_row = bo2_widgets.relative_metrics(w)
        rh = bo2_widgets.relative_height_for_side(w, 4)
        assert int((rh - hdr_h - ftr_h) // r_row) == 9
        assert int((rh - r_row - hdr_h - ftr_h) // r_row) == 8


def test_painel_compacto_da_janela_antiga_mantem_o_piso(qapp) -> None:
    """overlays/linhas-em-escala-baixa: só o overlay flutuante encolhe; o painel compacto segue igual."""
    assert bo2_widgets.standings_metrics(400.0, compact=True) == (True, 0.88, 22.0, 22.0, 19.5, 18.0)
    assert bo2_widgets.relative_metrics(400.0, compact=True) == (True, 0.90, 22.0, 20.0, 22.5)
    assert bo2_widgets.standings_metrics(400.0, compact=False)[0] is False
    # Na escala 1,0 o overlay flutuante desenha como antes.
    assert bo2_widgets.standings_metrics(642.0)[1] == pytest.approx(642.0 / 650.0)


@pytest.mark.parametrize("n_classes", [3, 4])
@pytest.mark.parametrize("scale", [0.75, 0.80, 1.0, 1.5])
def test_multiclasse_mostra_o_piloto_da_ultima_classe(qapp, monkeypatch, n_classes, scale) -> None:
    """overlays/linhas-em-escala-baixa e overlays/standings-multiclasse: 6 linhas, piloto na última classe."""
    mgr = _manager(qapp, _multiclass_state(n_classes), scale, rows=6)
    try:
        painted = _painted_iratings(monkeypatch, mgr.standings_widget)
        assert PLAYER_IR in painted
        assert 1 <= len(painted) <= 6
    finally:
        mgr.close_all()


def test_corte_do_multiclasse_poupa_o_piloto_e_a_classe_dele() -> None:
    """overlays/linhas-em-escala-baixa: o corte tira primeiro as outras classes, nunca o piloto."""
    st = _multiclass_state(3, per_class=3)
    widget_items = bo2_widgets.Bo2StandingsWidget._build_multiclass_items(None, st.standings, 9)  # type: ignore[arg-type]
    row_h, hdr_h = 20.0, 15.0

    full = fit_multiclass_items(widget_items, 3 * hdr_h + 9 * row_h, row_h, hdr_h)
    assert full == widget_items  # cabe tudo: nada muda

    tight = fit_multiclass_items(widget_items, hdr_h + 2 * row_h, row_h, hdr_h)
    rows = [x for x in tight if isinstance(x, RivalInfo)]
    headers = [x for x in tight if isinstance(x, dict)]
    assert [h["name"] for h in headers] == ["C2"]
    assert len(rows) == 2 and rows[-1].is_player

    minimal = fit_multiclass_items(widget_items, 1.0, row_h, hdr_h)
    assert [x.is_player for x in minimal if isinstance(x, RivalInfo)] == [True]


# --- overlays/gap-frente-e-tras ------------------------------------------------------------


def _gap_state(*rel: RivalInfo, **kw) -> RaceState:
    return RaceState(connected=True, is_on_track=True, relative=list(rel), **kw)


def test_tendencia_do_gap_recomeca_quando_o_carro_muda(qapp, monkeypatch) -> None:
    """overlays/gap-frente-e-tras: +3,00 s de um carro e +0,40 s de outro não viram "-2.60s"."""
    clock = [100.0]
    monkeypatch.setattr(extra_overlays.time, "monotonic", lambda: clock[0])
    w = GapRivalsWidget()

    w.set_state(_gap_state(_car(7, 2, gap_to_player_sec=3.00), _car(9, 4, gap_to_player_sec=-2.00)))
    clock[0] += 1.0
    w.set_state(_gap_state(_car(7, 2, gap_to_player_sec=2.90), _car(9, 4, gap_to_player_sec=-1.90)))
    assert w._ahead_hist[-1][1] - w._ahead_hist[0][1] == pytest.approx(-0.10)

    clock[0] += 1.0
    w.set_state(_gap_state(_car(8, 2, gap_to_player_sec=0.40), _car(9, 4, gap_to_player_sec=-1.80)))
    assert [g for _t, g in w._ahead_hist] == [0.40]  # recomeçou com o carro novo
    assert len(w._behind_hist) == 3  # o de trás é o mesmo carro: histórico preservado

    clock[0] += 1.0
    w.set_state(_gap_state(_car(8, 2, gap_to_player_sec=0.35), _car(9, 4, gap_to_player_sec=-1.70)))
    assert w._ahead_hist[-1][1] - w._ahead_hist[0][1] == pytest.approx(-0.05)

    # O carro antigo volta a ser o mais próximo: também recomeça, sem herdar o que era dele antes.
    clock[0] += 1.0
    w.set_state(_gap_state(_car(7, 2, gap_to_player_sec=0.20), _car(8, 3, gap_to_player_sec=0.30)))
    assert [g for _t, g in w._ahead_hist] == [0.20]


def test_gap_ignora_carro_no_pit_road_e_rebocado() -> None:
    """overlays/gap-frente-e-tras: carro no pit road ou rebocado não é o "mais próximo"."""
    st = _gap_state(
        _car(1, 1, gap_to_player_sec=0.3, on_pit_road=True),
        _car(2, 2, gap_to_player_sec=0.6, is_towing=True),
        _car(3, 3, gap_to_player_sec=1.5),
        _car(4, 5, gap_to_player_sec=-0.2, on_pit_road=True),
        _car(5, 6, gap_to_player_sec=-2.5),
    )
    ahead, behind = GapRivalsWidget._pick_on_track(st)
    assert (ahead.car_idx, behind.car_idx) == (3, 5)

    # Sem ninguém válido no relative, o rival de posição também só vale se estiver correndo.
    only_pit = _gap_state(
        rival_ahead=_car(1, 1, gap_to_player_sec=4.0, on_pit_road=True),
        rival_behind=_car(2, 3, gap_to_player_sec=-4.0, is_towing=True),
    )
    assert GapRivalsWidget._pick_on_track(only_pit) == (None, None)
    racing = _gap_state(rival_ahead=_car(1, 1, gap_to_player_sec=4.0), rival_behind=_car(2, 3, gap_to_player_sec=-4.0))
    ahead, behind = GapRivalsWidget._pick_on_track(racing)
    assert (ahead.car_idx, behind.car_idx) == (1, 2)


# --- overlays/destravado-mostra-tudo-ligado ------------------------------------------------


def test_radar_destravado_usa_exemplo_so_sem_dado_real(qapp) -> None:
    """overlays/destravado-mostra-tudo-ligado: conectado, na pista e com tráfego, vale o dado real."""
    radar = ForzaRadarWidget()
    radar.set_preview_mode(True)
    sample = (True, True, True, False)

    assert radar._scene_to_draw()[1:] == sample  # sem estado nenhum

    radar.set_state(RaceState(connected=True, is_on_track=True, car_left_right=3))  # só à direita
    blips, wl, wr, _dl, _dr = radar._scene_to_draw()
    assert (wl, wr) == (False, True)
    assert {b.side for b in blips} == {"right"}

    for st in (
        RaceState(connected=False, is_on_track=True, car_left_right=3),
        RaceState(connected=True, is_on_track=False, car_left_right=3),
        RaceState(connected=True, is_on_track=True, car_left_right=1),  # sem tráfego
    ):
        radar.set_state(st)
        scene = radar._scene_to_draw()
        assert scene[1:] == sample and len(scene[0]) == 2

    # Travado nada muda: sem tráfego não desenha, com tráfego desenha o real.
    radar.set_preview_mode(False)
    assert radar._scene_to_draw() is None
    radar.set_state(RaceState(connected=True, is_on_track=True, car_left_right=2))
    assert radar._scene_to_draw()[1:3] == (True, False)


def test_radar_destravado_repinta_quando_o_trafego_real_muda(qapp) -> None:
    """overlays/destravado-mostra-tudo-ligado: em preview o set_state deixou de ser ignorado."""
    radar = ForzaRadarWidget()
    radar.set_preview_mode(True)
    radar.set_state(RaceState(connected=True, is_on_track=True, car_left_right=2))
    sig_left = radar._last_sig
    radar.set_state(RaceState(connected=True, is_on_track=True, car_left_right=3))
    assert sig_left is not None and radar._last_sig != sig_left
    radar.grab()  # pinta sem erro com o dado real


# --- overlays/cartao-mapa-sem-fora-do-mundo ------------------------------------------------


def _paint_map_card(standings: list[RivalInfo]) -> QImage:
    card = ApexAIOverlayWidget()
    card._active_card = "map"
    card._state = RaceState(connected=True, is_on_track=True, standings=standings)
    card._state.timing.lap_dist_pct = 0.5
    card._track_points = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 5.0)]
    img = QImage(400, 260, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    card._draw_context_card(p, QRectF(10, 10, 380, 240), 1.0, QColor("#38bdf8"))
    p.end()
    return img


def test_cartao_mapa_nao_desenha_carro_fora_do_mundo_nem_rebocado(qapp) -> None:
    """overlays/cartao-mapa-sem-fora-do-mundo: carro na garagem não vira ponto na linha de chegada."""
    garage = _car(1, 1, lap_dist_pct=-1.0)
    towed = _car(2, 2, lap_dist_pct=0.25, is_towing=True)
    on_track = _car(3, 3, lap_dist_pct=0.25)
    edge = _car(4, 4, lap_dist_pct=0.0)  # exatamente na linha: está no mundo

    kept = extra_overlays._map_card_cars(RaceState(standings=[garage, towed, on_track, edge]))
    assert [r.car_idx for r in kept] == [3, 4]

    empty = _paint_map_card([])
    assert _paint_map_card([garage, towed]) == empty  # nenhum ponto a mais
    assert _paint_map_card([on_track]) != empty
    assert _paint_map_card([edge]) != empty


# --- overlays/reset-de-posicoes ------------------------------------------------------------


def test_reset_da_interface_antiga_volta_escala_e_opacidade(qapp) -> None:
    """overlays/reset-de-posicoes: o menu antigo passa pelo reset do app (escala 1,0 e opacidade 0,95)."""
    st = RaceState()
    mgr = OverlayManager(get_state=lambda: st, initial_config={"scale": 1.4, "opacity": 0.5, "standings": {"x": 300, "y": 200}})
    calls: list[str] = []

    def _app_reset() -> dict:
        calls.append("reset")
        cfg = mgr.get_config()
        cfg.update({"scale": 1.0, "opacity": 0.95})
        for oid in mgr.windows:
            cfg[oid] = {**cfg[oid], "x": None, "y": None}
        return cfg

    fake = SimpleNamespace(
        overlays=mgr,
        app=SimpleNamespace(reset_overlay_positions=_app_reset),
        _sync_overlay_menu_state=lambda: calls.append("sync"),
    )
    try:
        assert mgr.get_config()["scale"] == 1.4
        PitWallWindow._reset_overlay_positions(fake)  # type: ignore[arg-type]
        cfg = mgr.get_config()
        assert calls == ["reset", "sync"]
        assert (cfg["scale"], cfg["opacity"]) == (1.0, 0.95)
        assert mgr.windows["standings"].width() == 650
        assert (cfg["standings"]["x"], cfg["standings"]["y"]) != (300, 200)
    finally:
        mgr.close_all()


# --- overlays/margem-de-combustivel --------------------------------------------------------


def test_margem_da_janela_antiga_e_a_mesma_dos_overlays() -> None:
    """overlays/margem-de-combustivel: mesma conta de display_fuel_margin_laps, e "--" quando não há."""
    practice = RaceState(connected=True, session_type="Practice", session_laps_remain=8)
    practice.fuel.laps_remaining = 10.0
    assert fuel_margin_label(practice) == ("+2.0 VOLTAS", "#2fd675")

    practice.fuel.laps_remaining = 7.5
    assert fuel_margin_label(practice) == ("-0.5 VOLTAS", "#f5b82e")
    practice.fuel.laps_remaining = 6.0
    assert fuel_margin_label(practice) == ("-2.0 VOLTAS", "#e03c4a")

    # Sessão sem limite de voltas (32767): a conta antiga mostrava "-32757.0 VOLTAS".
    practice.session_laps_remain = 32767
    assert display_fuel_margin_laps(practice) is None
    assert fuel_margin_label(practice) == ("--", "#64748b")
    practice.session_laps_remain = None
    assert fuel_margin_label(practice) == ("--", "#64748b")

    race = RaceState(connected=True, is_on_track=True, session_type="Race", session_laps_remain=10)
    race.fuel.level_l = 40.0
    race.fuel.avg_per_lap_l = 2.5
    race.fuel.laps_remaining = 16.0
    race.timing.current_lap = 3
    race.timing.lap_dist_pct = 0.5
    race.timing.best_lap_time_sec = 90.0
    expected = display_fuel_margin_laps(race)
    assert expected is not None
    text, _color = fuel_margin_label(race)
    assert text == f"{'+' if expected >= 0 else ''}{expected:.1f} VOLTAS"
    assert expected != pytest.approx(16.0 - 10)  # não é mais a subtração simples da janela antiga


# --- interface antiga lista os 11 overlays -------------------------------------------------


def test_interface_antiga_lista_os_11_overlays() -> None:
    """legada-lista-os-11: menu da janela e tela de configurações usam a mesma lista, com os 11."""
    ids = [oid for oid, _lbl in LEGACY_OVERLAY_LABELS]
    expected = [k for k in DEFAULT_OVERLAY_CONFIG if k not in _META_KEYS]
    assert len(ids) == len(set(ids)) == 11
    assert set(ids) == set(expected)
    assert {"gap_rivals", "apex_ai"} <= set(ids)
    assert all(lbl.strip() for _oid, lbl in LEGACY_OVERLAY_LABELS)
    for src in ("src/ui/desktop/window.py", "src/ui/desktop/settings_dialog.py"):
        text = (Path(__file__).resolve().parents[1] / src).read_text(encoding="utf-8")
        assert "in LEGACY_OVERLAY_LABELS" in text or "enumerate(LEGACY_OVERLAY_LABELS)" in text


# --- distribuicao/fechar-o-dialogo-cancela -------------------------------------------------


def _release() -> ReleaseInfo:
    return ReleaseInfo(
        version="9.9.9",
        tag_name="v9.9.9",
        title="Teste",
        changelog="notas",
        release_url="https://example.invalid/release",
        installer_name="setup.exe",
        installer_url="https://example.invalid/setup.exe",
        manifest_url="https://example.invalid/manifest.json",
    )


def _dialog_with_fake_download(monkeypatch):
    gate = threading.Event()
    launched: list[Path] = []
    restarted: list[bool] = []

    def _fake_download(_release, on_progress=None, on_stage=None):
        gate.wait(5.0)
        return Path("C:/tmp/setup.exe")

    monkeypatch.setattr(update_dialog, "download_and_verify_update", _fake_download)
    monkeypatch.setattr(update_dialog, "launch_verified_installer", lambda path: launched.append(path))
    dlg = update_dialog.UpdateDialog(_release(), on_ready_to_restart=lambda: restarted.append(True))
    return dlg, gate, launched, restarted


def _finish_download(qapp, dlg, gate) -> None:
    gate.set()
    deadline = time.monotonic() + 5.0
    while dlg._downloading and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert not dlg._downloading


def _wait_restart(qapp, gate, restarted) -> None:
    gate.set()
    deadline = time.monotonic() + 5.0
    while not restarted and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)


@pytest.mark.parametrize("how", ["reject", "close"])
def test_fechar_o_dialogo_durante_o_download_cancela(qapp, monkeypatch, how) -> None:
    """distribuicao/fechar-o-dialogo-cancela: Esc (reject) ou o X (close) não instalam nem reiniciam."""
    dlg, gate, launched, restarted = _dialog_with_fake_download(monkeypatch)
    dlg.show()
    dlg._start_auto_update()
    assert dlg._downloading and not dlg.btn_later.isEnabled()
    getattr(dlg, how)()
    assert dlg._cancelled
    _finish_download(qapp, dlg, gate)
    assert launched == [] and restarted == []
    assert dlg.btn_update.isEnabled() and dlg.btn_later.isEnabled()

    # Pedir de novo depois do cancelamento volta a instalar normalmente.
    gate.clear()
    dlg._start_auto_update()
    assert not dlg._cancelled
    _wait_restart(qapp, gate, restarted)
    assert launched == [Path("C:/tmp/setup.exe")] and restarted == [True]


def test_download_sem_cancelar_instala_e_reinicia(qapp, monkeypatch) -> None:
    """distribuicao/fechar-o-dialogo-cancela: sem fechar, o fluxo de sempre continua."""
    dlg, gate, launched, restarted = _dialog_with_fake_download(monkeypatch)
    dlg._start_auto_update()
    _wait_restart(qapp, gate, restarted)
    assert launched == [Path("C:/tmp/setup.exe")] and restarted == [True]


def test_fechar_antes_do_download_nao_marca_cancelado_e_erro_cancelado_fica_mudo(qapp, monkeypatch) -> None:
    """distribuicao/fechar-o-dialogo-cancela: "Depois" sem download é só fechar; erro após cancelar não reaparece."""
    dlg, _gate, launched, restarted = _dialog_with_fake_download(monkeypatch)
    dlg.reject()
    assert not dlg._cancelled

    dlg._downloading = True
    dlg.reject()
    dlg._on_download_error("falhou")
    assert not dlg._downloading and dlg.lbl_status.text() == ""
    assert launched == [] and restarted == []
