from __future__ import annotations

from datetime import datetime
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from src.obs import overlay_text as ovt
from src.telemetry.irating_calc import compute_sof, format_irating_k
from src.telemetry.state import RaceState, RivalInfo
from src.ui.desktop.assets import draw_fit as _draw_fit, make_font
from src.ui.desktop.flags import (
    draw_car_logo,
    draw_country_flag,
    draw_helmet_icon,
    draw_license_irating_pill,
    draw_meatball_flag,
    draw_tire_badge,
)
from src.ui.desktop.inputs_widget import Bo2InputsWidget, InputsTelemetryWidget

__all__ = [
    "Bo2StandingsWidget",
    "Bo2RelativeWidget",
    "Bo2SpotterRejoinWidget",
    "Bo2InputsWidget",
    "InputsTelemetryWidget",
]


def _fmt_mmss(seconds: float | None) -> str:
    return ovt.session_clock(seconds)


def _fmt_lap_short(seconds: float | None) -> str:
    return ovt.lap_time(seconds)


def _sof_txt(sof: int | float | None) -> str:
    return ovt.sof_text(format_irating_k(int(sof)) if sof and sof >= 100 else None)


def _pen(p: QPainter, text: str, color: str) -> str:
    """Poe a caneta na cor do texto, ou na neutra quando ele e o marcador de vazio (overlays/vazio-unico)."""
    p.setPen(QColor(ovt.empty_color(text, color)))
    return text


def _laps_total(state: RaceState) -> int | None:
    remain = state.session_laps_remain
    return state.timing.current_lap + remain if remain is not None and remain > 0 else None




def _contrast_fg(col: QColor) -> QColor:
    lum = 0.299 * col.red() + 0.587 * col.green() + 0.114 * col.blue()
    return QColor("#090b0f") if lum > 135 else QColor("#f8fafc")


def _safe_class_color(raw: str | None) -> QColor:
    c = QColor(raw or "#38bdf8")
    if not c.isValid():
        return QColor("#38bdf8")
    return c


# Piso da escala interna: o overlay flutuante (nao compacto) encolhe junto com a janela ate a
# escala 0,75 do usuario; so o painel compacto da janela principal mantem o piso legivel antigo.
_OVERLAY_MIN_SCALE = 0.50


def standings_metrics(w: float, compact: bool = False) -> tuple[bool, float, float, float, float, float]:
    """Medidas do Standings para a largura dada: (narrow, scale, top_h, row_h, sub_h, cls_hdr_h)."""
    if compact:
        narrow = w < 490.0
        scale = max(0.88, min(1.48, w / 650.0)) if not narrow else 0.88
    else:
        narrow = False
        scale = max(_OVERLAY_MIN_SCALE, min(1.48, w / 650.0))
    if narrow:
        return True, scale, 22.0, 22.0, 19.5, 18.0
    return False, scale, float(round(25.0 * scale)), float(round(25.5 * scale)), float(round(22.0 * scale)), float(round(21.0 * scale))


def standings_height_for_rows(w: float, rows: int, compact: bool = False) -> int:
    """Altura minima do widget para caber `rows` linhas numa classe so (a mesma conta do paintEvent)."""
    _narrow, _scale, top_h, row_h, sub_h, _cls = standings_metrics(w, compact)
    return int(math.ceil(top_h + sub_h + 4.0 + max(1, int(rows)) * row_h))


def relative_metrics(w: float, compact: bool = False) -> tuple[bool, float, float, float, float]:
    """Medidas do Relative para a largura dada: (narrow, scale, hdr_h, ftr_h, row_h)."""
    if compact:
        narrow = w < 460.0
        scale = max(0.90, min(1.50, w / 540.0)) if not narrow else 0.90
    else:
        narrow = False
        scale = max(_OVERLAY_MIN_SCALE, min(1.50, w / 540.0))
    if narrow:
        return True, scale, 22.0, 20.0, 22.5
    return False, scale, float(round(25.0 * scale)), float(round(24.0 * scale)), float(round(26.0 * scale))


def relative_height_for_side(w: float, cars_each_side: int, compact: bool = False) -> int:
    """Altura minima do widget para caber o piloto e `cars_each_side` carros de cada lado."""
    _narrow, _scale, hdr_h, ftr_h, row_h = relative_metrics(w, compact)
    return int(math.ceil(hdr_h + ftr_h + (max(1, int(cars_each_side)) * 2 + 1) * row_h))


def fit_multiclass_items(
    items: list[RivalInfo | dict[str, object] | None],
    avail_h: float,
    row_h: float,
    hdr_h: float,
) -> list[RivalInfo | dict[str, object] | None]:
    """Corta o que nao cabe em `avail_h` sem tirar o piloto: saem primeiro, do fim para o comeco,
    as linhas das outras classes; depois as da classe dele; o cabecalho de classe vazia sai junto."""
    groups: list[tuple[dict[str, object], list[RivalInfo]]] = []
    for it in items:
        if isinstance(it, dict):
            groups.append((it, []))
        elif isinstance(it, RivalInfo) and groups:
            groups[-1][1].append(it)

    def _height() -> float:
        return sum(hdr_h + len(rows) * row_h for _h, rows in groups if rows)

    def _drop_last(player_class: bool) -> bool:
        for _hdr, rows in reversed(groups):
            if any(r.is_player for r in rows) != player_class:
                continue
            for i in range(len(rows) - 1, -1, -1):
                if not rows[i].is_player:
                    del rows[i]
                    return True
        return False

    while _height() > avail_h + 1.0:
        if not (_drop_last(False) or _drop_last(True)):
            break
    out: list[RivalInfo | dict[str, object] | None] = []
    for hdr, rows in groups:
        if rows:
            out.append(hdr)
            out.extend(rows)
    return out


class Bo2StandingsWidget(QWidget):
    """Multi-class leaderboard widget with flags, manufacturer logos, license pills and live ±iR."""

    def __init__(self, compact: bool = False, max_rows: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._compact = compact
        self._max_rows = max_rows
        self._state: RaceState | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(320 if compact else 420, 175 if compact else 180)

    def set_state(self, state: RaceState) -> None:
        self._state = state
        self.update()

    def set_max_rows(self, max_rows: int) -> None:
        clamped = max(4, min(24, int(max_rows)))
        if clamped != self._max_rows:
            self._max_rows = clamped
            self.update()

    def _select_rows(self, standings: list[RivalInfo], max_rows: int) -> list[RivalInfo | None]:
        if len(standings) <= max_rows:
            return list(standings)
        top = standings[:3]
        player_idx = next((i for i, e in enumerate(standings) if e.is_player), 0)
        if player_idx < 3:
            return list(standings[:max_rows])
        rem_slots = max(1, max_rows - 3)
        start = max(3, player_idx - rem_slots // 2)
        end = start + rem_slots
        if end > len(standings):
            end = len(standings)
            start = max(3, end - rem_slots)
        result: list[RivalInfo | None] = list(top)
        if start > 3:
            result.append(None)
        result.extend(standings[start:end])
        return result

    def _build_multiclass_items(
        self,
        standings: list[RivalInfo],
        max_rows: int,
    ) -> list[RivalInfo | dict[str, object] | None]:
        class_order: list[int] = []
        by_class: dict[int, list[RivalInfo]] = {}
        for entry in standings:
            cid = entry.car_class_id
            if cid not in by_class:
                class_order.append(cid)
                by_class[cid] = []
            by_class[cid].append(entry)

        if len(class_order) <= 1:
            return list(self._select_rows(standings, max_rows))

        # Ordena classes pela melhor posicao geral e seleciona fatia equilibrada garantindo Top 3 das outras classes e piloto visivel
        class_order.sort(key=lambda cid: min(e.position or 999 for e in by_class[cid]))
        selected_ids: set[int] = set()
        player = next((e for e in standings if e.is_player), None)
        if player is not None:
            selected_ids.add(player.car_idx)

        # Garante o lider de cada classe primeiro
        for cid in class_order:
            if len(selected_ids) < max_rows:
                selected_ids.add(by_class[cid][0].car_idx)

        # Reserva ate Top 3 das demais classes (visual estilo iOverlay/SimHub)
        for cid in class_order:
            if player is not None and cid == player.car_class_id:
                continue
            for e in by_class[cid][1:3]:
                if len(selected_ids) < max_rows:
                    selected_ids.add(e.car_idx)

        # Completa priorizando a classe do piloto ao redor dele, depois demais classes
        if player is not None:
            p_cls = by_class.get(player.car_class_id, [])
            p_idx = next((i for i, e in enumerate(p_cls) if e.is_player), 0)
            for dist in range(1, len(p_cls)):
                for cand in (p_idx - dist, p_idx + dist):
                    if 0 <= cand < len(p_cls) and len(selected_ids) < max_rows:
                        selected_ids.add(p_cls[cand].car_idx)
        for cid in class_order:
            for e in by_class[cid]:
                if len(selected_ids) < max_rows:
                    selected_ids.add(e.car_idx)

        items: list[RivalInfo | dict[str, object] | None] = []
        for cid in class_order:
            cls_all = by_class[cid]
            cls_sel = [e for e in cls_all if e.car_idx in selected_ids]
            if not cls_sel:
                continue
            sample = cls_all[0]
            cls_sof = compute_sof([e.irating for e in cls_all if e.irating and e.irating >= 100])
            items.append(
                {
                    "kind": "class_header",
                    "name": sample.car_class_name or sample.car_screen_name or f"{ovt.LABELS['class']} {cid}",
                    "color": sample.car_class_color or "#38bdf8",
                    "count": len(cls_all),
                    "sof": cls_sof,
                }
            )
            items.extend(cls_sel)
        return items

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        state = self._state

        narrow, scale, top_h, row_h, sub_single_h, cls_hdr_base_h = standings_metrics(w, self._compact)

        if state is None or not state.standings:
            p.fillRect(QRectF(0, 0, w, h), QColor(10, 12, 16, 246))
            p.setPen(QColor("#8b99ab"))
            p.setFont(make_font(pixel_size=13, weight=QFont.Weight.Medium))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Aguardando grid da sessão...")
            return

        standings = state.standings
        n_classes = len({e.car_class_id for e in standings})
        is_multiclass = n_classes > 1
        sub_h = 0.0 if is_multiclass else sub_single_h
        cls_hdr_h = cls_hdr_base_h if is_multiclass else 0.0
        usable_h = max(row_h, h - top_h - sub_h - 4 - (n_classes * cls_hdr_h if is_multiclass else 0.0))
        # Sem piso: prometer linha que nao cabe faz o laco cortar o fim da lista, onde pode estar o piloto.
        avail_rows = max(1, int(usable_h // row_h))
        effective_max = min(max(self._max_rows, 14), avail_rows) if self._compact else min(self._max_rows, avail_rows)
        if is_multiclass:
            rows = fit_multiclass_items(
                self._build_multiclass_items(standings, effective_max), h - top_h - 1.0, row_h, cls_hdr_h
            )
        else:
            rows = list(self._select_rows(standings, effective_max))

        # Fundo obsidian de alto contraste + barra de sessao
        p.fillRect(QRectF(0, 0, w, top_h), QColor(8, 10, 14, 250))
        p.fillRect(QRectF(0, top_h - 1.0, w, 1.0), QColor(255, 255, 255, 24))
        p.setPen(QColor("#f8fafc"))
        p.setFont(make_font(pixel_size=max(11, int(round(13.2 * scale))), weight=QFont.Weight.DemiBold))

        sess_lbl = ovt.session_label(state.session_type)
        lap_txt = ovt.lap_progress(state.timing.current_lap, _laps_total(state))
        p.drawText(QRectF(9, 0, w * 0.36, top_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sess_lbl)
        p.drawText(QRectF(0, 0, w, top_h), Qt.AlignmentFlag.AlignCenter, lap_txt)
        p.drawText(QRectF(w * 0.65, 0, w * 0.35 - 9, top_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, _pen(p, _fmt_mmss(state.session_time_remain_sec), "#f8fafc"))

        show_best = w >= 590.0
        show_last = w >= 485.0
        show_delta = w >= 660.0

        col_pos_w = round(25.0 * scale) if not narrow else 20.0
        col_chg_w = round(26.0 * scale) if not narrow else 20.0
        col_num_w = round(38.0 * scale) if not narrow else 30.0
        # overlays/so-mostra-o-que-o-jogo-tem: a coluna que o jogo nao tem fecha e o espaco vai para o nome
        has_flag, has_rating = state.supports("country"), state.supports("rating")
        col_flg_w = (round(22.0 * scale) if not narrow else 18.0) if has_flag else 0.0
        col_logo_w = round(22.0 * scale) if not narrow else 18.0
        col_pill_w = (round(84.0 * scale) if not narrow else 68.0) if has_rating else 0.0
        col_gap_w = round(42.0 * scale) if not narrow else 34.0
        col_best_w = round(64.0 * scale) if show_best else 0.0
        col_last_w = round(62.0 * scale) if show_last else 0.0
        col_delta_w = round(38.0 * scale) if show_delta else 0.0
        col_stint_w = round(46.0 * scale) if not narrow else 38.0

        x_stint = w - col_stint_w
        x_delta = x_stint - col_delta_w
        x_gap = x_delta - col_gap_w
        x_last = x_gap - col_last_w
        x_best = x_last - col_best_w
        x_pill = x_best - col_pill_w - 4.0
        x_logo = x_pill - col_logo_w - 3.0

        x_pos = 0.0
        x_chg = x_pos + col_pos_w
        x_num = x_chg + col_chg_w
        x_flg = x_num + col_num_w + 4.0
        x_name = x_flg + col_flg_w + 5.0
        name_w = max(56.0, x_logo - x_name - 4.0)

        def _draw_col_headers(y_hdr: float, h_hdr: float) -> None:
            p.setPen(QColor("#cbd5e1"))
            px_hdr, wt_hdr, mid = max(8, int(round(9.4 * scale))), QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignCenter
            if show_best:
                _draw_fit(p, QRectF(x_best, y_hdr, col_best_w, h_hdr), mid, ovt.LABELS["best"], px_hdr, wt_hdr)
            if show_last:
                _draw_fit(p, QRectF(x_last, y_hdr, col_last_w, h_hdr), mid, ovt.LABELS["last"], px_hdr, wt_hdr)
            _draw_fit(p, QRectF(x_gap, y_hdr, col_gap_w, h_hdr), mid, ovt.LABELS["gap"], px_hdr, wt_hdr)
            if show_delta:
                _draw_fit(p, QRectF(x_delta, y_hdr, col_delta_w, h_hdr), mid, "Δ", px_hdr, wt_hdr)
            _draw_fit(p, QRectF(x_stint, y_hdr, col_stint_w, h_hdr), mid, ovt.LABELS["stint"], px_hdr, wt_hdr)

        y = top_h + 1.0
        if not is_multiclass:
            p.fillRect(QRectF(0, y, w, sub_h), QColor(12, 14, 18, 248))
            class_name = standings[0].car_class_name or state.car_name or ovt.LABELS["class"]
            max_cls_chars = 15 if narrow else int(20 * scale)
            if len(class_name) > max_cls_chars:
                class_name = class_name[: max_cls_chars - 1] + "…"
            cls_bg = _safe_class_color(standings[0].car_class_color or "#38bdf8")
            cls_w = min(w * 0.30, (104.0 if narrow else 132.0 * scale))
            p.fillRect(QRectF(0, y, cls_w, sub_h), cls_bg)
            p.setPen(_contrast_fg(cls_bg))
            p.setFont(make_font(pixel_size=max(9, int(round(11.2 * scale))), weight=QFont.Weight.Bold))
            p.drawText(QRectF(7, y, cls_w - 8, sub_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, class_name)

            sx = cls_w + 7.0
            hx = sx + 6.0 * scale
            f_info = make_font(pixel_size=max(9, int(round(11.0 * scale))), weight=QFont.Weight.DemiBold)
            p.setFont(f_info)
            if has_rating:
                sof_box_w = 24.0 * scale
                sof_box = QRectF(sx, y + 3.5, sof_box_w, sub_h - 7.0)
                p.setPen(QPen(QColor("#94a3b8"), 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(sof_box, 2.0, 2.0)
                p.setPen(QColor("#f1f5f9"))
                p.setFont(make_font(pixel_size=max(8, int(round(8.6 * scale))), weight=QFont.Weight.Bold))
                p.drawText(sof_box, Qt.AlignmentFlag.AlignCenter, "SOF")

                p.setFont(f_info)
                sof_txt = _pen(p, _sof_txt(state.sof), "#f1f5f9")
                p.drawText(QRectF(sx + sof_box_w + 5, y, 44 * scale, sub_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sof_txt)
                hx = sx + sof_box_w + 42.0 * scale
            draw_helmet_icon(p, hx, y + sub_h * 0.5, 9.5 * scale, QColor("#e5e7eb"))
            p.setPen(QColor("#f1f5f9"))
            p.drawText(QRectF(hx + 8 * scale, y, 28 * scale, sub_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(len(standings)))
            _draw_col_headers(y, sub_h)
            y += sub_h

        best_overall = min((e.best_lap_time_sec for e in standings if e.best_lap_time_sec), default=None)
        class_best_map: dict[int, float] = {}
        for e in standings:
            if e.best_lap_time_sec and e.best_lap_time_sec > 5.0:
                cid = e.car_class_id
                if cid not in class_best_map or e.best_lap_time_sec < class_best_map[cid]:
                    class_best_map[cid] = e.best_lap_time_sec
        player_last = state.timing.last_lap_time_sec

        px_pos = max(10, int(round(12.2 * scale)))
        px_chg = max(9, int(round(10.5 * scale)))
        px_num = max(10, int(round(11.5 * scale)))
        px_name = max(10, int(round(12.4 * scale)))
        px_pill = max(8, int(round(9.8 * scale)))
        px_last = max(9, int(round(11.2 * scale)))
        first_cls_hdr = True

        for idx_row, entry in enumerate(rows):
            if entry is None:
                p.fillRect(QRectF(0, y, w, 3.0), QColor(8, 10, 14, 248))
                y += 3.0
                continue
            if isinstance(entry, dict) and entry.get("kind") == "class_header":
                hdr_h = cls_hdr_h
                if y + hdr_h > h + 1.0:
                    break
                c_col = _safe_class_color(str(entry.get("color") or "#38bdf8"))
                p.fillRect(QRectF(0, y, w, hdr_h), QColor(11, 13, 18, 250))
                tag_w = min(w * 0.34, max(98.0, 132.0 * scale))
                p.fillRect(QRectF(0, y, tag_w, hdr_h), c_col)
                p.fillRect(QRectF(0, y + hdr_h - 1.5, w, 1.5), c_col)
                p.setPen(_contrast_fg(c_col))
                p.setFont(make_font(pixel_size=max(8, int(round(10.2 * scale))), weight=QFont.Weight.Bold))
                cname_txt = str(entry.get("name", "")).upper()
                elided_cls = p.fontMetrics().elidedText(cname_txt, Qt.TextElideMode.ElideRight, int(tag_w - 10))
                p.drawText(QRectF(6, y, tag_w - 8, hdr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided_cls)

                c_sof = int(entry.get("sof") or 0)
                c_sof_txt = f"SOF {_sof_txt(c_sof)}"
                info_x = tag_w + 7.0
                p.setPen(QColor("#e2e8f0"))
                p.setFont(make_font(pixel_size=max(8, int(round(9.4 * scale))), weight=QFont.Weight.DemiBold))
                if has_rating:
                    p.drawText(QRectF(info_x, y, 64 * scale, hdr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, _pen(p, c_sof_txt, "#e2e8f0"))
                p.setPen(QColor("#e2e8f0"))
                hx = info_x + (62.0 if has_rating else 6.0) * scale
                draw_helmet_icon(p, hx, y + hdr_h * 0.5, 9.0 * scale, QColor("#e2e8f0"))
                p.drawText(QRectF(hx + 7 * scale, y, 28 * scale, hdr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(entry.get("count", 0)))

                if first_cls_hdr:
                    _draw_col_headers(y, hdr_h)
                    first_cls_hdr = False
                y += hdr_h
                continue
            if y + row_h > h + 1.0:
                break

            cls_col = _safe_class_color(entry.car_class_color)
            bg = (
                QColor(176, 122, 16, 246)
                if entry.is_player
                else (QColor(14, 17, 22, 246) if idx_row % 2 == 0 else QColor(19, 23, 30, 246))
            )
            p.fillRect(QRectF(0, y, w, row_h), bg)
            if entry.is_player:
                p.fillRect(QRectF(0, y, 3.5, row_h), QColor("#fde047"))
            elif is_multiclass:
                p.fillRect(QRectF(0, y, 3.0, row_h), cls_col)
            p.setPen(QPen(QColor(255, 255, 255, 20), 0.7))
            p.drawLine(QPointF(0, y + row_h - 0.35), QPointF(w, y + row_h - 0.35))

            disp_pos = (entry.class_position or entry.position) if is_multiclass else entry.position
            p.setPen(QColor("#ffffff"))
            p.setFont(make_font(pixel_size=px_pos, weight=QFont.Weight.Bold if entry.is_player else QFont.Weight.DemiBold))
            p.drawText(QRectF(x_pos, y, col_pos_w, row_h), Qt.AlignmentFlag.AlignCenter, str(disp_pos))

            if entry.pos_delta != 0:
                chg_bg = QColor(22, 120, 62, 240) if entry.pos_delta > 0 else QColor(160, 48, 48, 240)
                p.fillRect(QRectF(x_chg, y + 1, col_chg_w, row_h - 2), chg_bg)
                tri_s = max(3.0, 3.8 * scale)
                tri_cx = x_chg + col_chg_w * 0.29
                tri_cy = y + row_h * 0.50
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffffff"))
                if entry.pos_delta > 0:
                    tri = QPolygonF([
                        QPointF(tri_cx, tri_cy - tri_s * 0.7),
                        QPointF(tri_cx - tri_s * 0.85, tri_cy + tri_s * 0.65),
                        QPointF(tri_cx + tri_s * 0.85, tri_cy + tri_s * 0.65),
                    ])
                else:
                    tri = QPolygonF([
                        QPointF(tri_cx, tri_cy + tri_s * 0.7),
                        QPointF(tri_cx - tri_s * 0.85, tri_cy - tri_s * 0.65),
                        QPointF(tri_cx + tri_s * 0.85, tri_cy - tri_s * 0.65),
                    ])
                p.drawPolygon(tri)
                p.setPen(QColor("#ffffff"))
                p.setFont(make_font(pixel_size=px_chg, weight=QFont.Weight.DemiBold))
                p.drawText(
                    QRectF(x_chg + col_chg_w * 0.44, y, col_chg_w * 0.52, row_h),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    str(abs(entry.pos_delta)),
                )

            p.fillRect(QRectF(x_num, y + 1, col_num_w, row_h - 2), cls_col)
            p.setPen(_contrast_fg(cls_col))
            p.setFont(make_font(pixel_size=px_num, weight=QFont.Weight.Bold))
            num_txt = f"#{entry.car_number}" if entry.car_number else f"#{entry.car_idx}"
            p.drawText(QRectF(x_num, y, col_num_w, row_h), Qt.AlignmentFlag.AlignCenter, num_txt)

            flg_h = min(row_h - 8.0, (13.0 * scale) if not narrow else 11.0)
            if has_flag:
                draw_country_flag(p, QRectF(x_flg, y + (row_h - flg_h) * 0.5, col_flg_w - 2.0, flg_h), entry.country_code)

            draw_name_w = name_w
            if entry.has_meatball and state.supports("repair_flag") and draw_name_w > 54:
                mb_w, mb_h = 15.0 * scale, 10.5 * scale
                draw_meatball_flag(p, QRectF(x_name + draw_name_w - mb_w - 2, y + (row_h - mb_h) * 0.5, mb_w, mb_h))
                draw_name_w -= mb_w + 5.0

            p.setPen(QColor("#ffffff"))
            p.setFont(make_font(pixel_size=px_name, weight=QFont.Weight.Bold if entry.is_player else QFont.Weight.Medium))
            elided_name = p.fontMetrics().elidedText(entry.driver_name, Qt.TextElideMode.ElideRight, int(draw_name_w))
            p.drawText(QRectF(x_name, y, draw_name_w, row_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided_name)

            logo_pad = 3.0 if narrow else 3.5
            draw_car_logo(p, QRectF(x_logo, y + logo_pad, col_logo_w, row_h - logo_pad * 2.0), entry.car_screen_name, entry.car_class_name)

            pill_h = row_h - (5.0 if narrow else 6.0 * scale)
            if has_rating:
                draw_license_irating_pill(
                    p,
                    QRectF(x_pill, y + (row_h - pill_h) * 0.5, col_pill_w, pill_h),
                    entry.license_letter,
                    entry.license_str,
                    entry.irating,
                    entry.irating_delta,
                    pixel_size=px_pill,
                )

            if show_best:
                best_col = QColor("#e2e8f0")
                cls_best = class_best_map.get(entry.car_class_id)
                if entry.best_lap_time_sec:
                    if best_overall and abs(entry.best_lap_time_sec - best_overall) < 0.005:
                        best_col = QColor("#d8b4fe")
                    elif cls_best and abs(entry.best_lap_time_sec - cls_best) < 0.005:
                        best_col = QColor("#4ade80")
                p.setFont(make_font(pixel_size=px_last, weight=QFont.Weight.Medium))
                p.drawText(QRectF(x_best, y, col_best_w, row_h), Qt.AlignmentFlag.AlignCenter, _pen(p, _fmt_lap_short(entry.best_lap_time_sec), best_col.name()))

            if show_last:
                last_col = QColor("#cbd5e1")
                if entry.last_lap_time_sec:
                    if best_overall and abs(entry.last_lap_time_sec - best_overall) < 0.005:
                        last_col = QColor("#d8b4fe")
                    elif entry.best_lap_time_sec and abs(entry.last_lap_time_sec - entry.best_lap_time_sec) < 0.005:
                        last_col = QColor("#4ade80")
                p.setFont(make_font(pixel_size=px_last, weight=QFont.Weight.Normal))
                p.drawText(QRectF(x_last, y, col_last_w, row_h), Qt.AlignmentFlag.AlignCenter, _pen(p, _fmt_lap_short(entry.last_lap_time_sec), last_col.name()))

            # overlays/gap-margem-tendencia: o lider mostra a volta ("V12"); vazio e "--" em cor neutra
            gap_txt = ovt.standings_gap(disp_pos, entry.lap, entry.gap_to_leader_sec)
            p.setPen(QColor(ovt.NEUTRAL_COLOR if gap_txt == ovt.NO_DATA else "#f8fafc"))
            p.setFont(make_font(pixel_size=px_last, weight=QFont.Weight.DemiBold))
            p.drawText(QRectF(x_gap, y, col_gap_w, row_h), Qt.AlignmentFlag.AlignCenter, gap_txt)

            if show_delta and not entry.is_player and entry.last_lap_time_sec and player_last:
                d_sec = entry.last_lap_time_sec - player_last
                p.setPen(QColor("#4ade80" if d_sec > 0 else "#f87171"))
                p.setFont(make_font(pixel_size=px_chg, weight=QFont.Weight.DemiBold))
                p.drawText(QRectF(x_delta, y, col_delta_w, row_h), Qt.AlignmentFlag.AlignCenter, ovt.format_gap(d_sec, signed=True))

            tire_r = (7.2 * scale) if not narrow else 6.0
            draw_tire_badge(p, x_stint + tire_r + 2.0, y + row_h * 0.5, tire_r, entry.tire_compound)
            st_rect = QRectF(x_stint + tire_r * 2 + 3.0, y + 2.5, col_stint_w - tire_r * 2 - 4.0, row_h - 5.0)
            px_badge = max(8, int(round(9.4 * scale)))
            if entry.is_towing and state.supports("towing"):
                # "REBOQUE" nao cabe ao lado do pneu: o selo toma a coluna inteira
                st_rect = QRectF(x_stint + 1.0, y + 2.5, col_stint_w - 2.0, row_h - 5.0)
                p.fillRect(st_rect, QColor("#dc2626"))
                p.setPen(QColor("#ffffff"))
                _draw_fit(p, st_rect, Qt.AlignmentFlag.AlignCenter, ovt.LABELS["tow"], px_badge, QFont.Weight.Bold, min_px=6)
            elif entry.on_pit_road:
                p.fillRect(st_rect, QColor("#ea580c"))
                p.setPen(QColor("#ffffff"))
                _draw_fit(p, st_rect, Qt.AlignmentFlag.AlignCenter, ovt.LABELS["pit"], px_badge, QFont.Weight.Bold)
            elif entry.out_lap:
                p.fillRect(st_rect, QColor("#2563eb"))
                p.setPen(QColor("#ffffff"))
                _draw_fit(p, st_rect, Qt.AlignmentFlag.AlignCenter, ovt.LABELS["out"], px_badge, QFont.Weight.Bold)
            else:
                p.setPen(QColor("#facc15"))
                _draw_fit(p, st_rect, Qt.AlignmentFlag.AlignCenter, ovt.stint_text(entry.stint_laps), px_last, QFont.Weight.DemiBold)

            y += row_h


class Bo2RelativeWidget(QWidget):
    """On-track proximity relative table with lap-delta color coding and car logos."""

    def __init__(self, compact: bool = False, cars_each_side: int = 4, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._compact = compact
        self._cars_each_side = cars_each_side
        self._state: RaceState | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(320 if compact else 340, 165 if compact else 165)

    def set_state(self, state: RaceState) -> None:
        self._state = state
        self.update()

    def set_cars_each_side(self, count: int) -> None:
        clamped = max(1, min(8, int(count)))
        if clamped != self._cars_each_side:
            self._cars_each_side = clamped
            self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        state = self._state

        narrow, scale, hdr_h, ftr_h, row_h = relative_metrics(w, self._compact)

        if state is None or not state.relative:
            p.fillRect(QRectF(0, 0, w, h), QColor(14, 16, 20, 236))
            p.setPen(QColor("#8b99ab"))
            p.setFont(make_font(pixel_size=13, weight=QFont.Weight.Medium))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Aguardando carros na pista...")
            return

        p.fillRect(QRectF(0, 0, w, hdr_h), QColor(8, 10, 14, 250))
        p.setPen(QColor("#f8fafc"))
        f_hdr = make_font(pixel_size=max(9, int(round(11.4 * scale))), weight=QFont.Weight.DemiBold)
        p.setFont(f_hdr)
        p.drawText(QRectF(8, 0, w * 0.24, hdr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{ovt.LABELS['track']} {ovt.format_number(state.weather.track_temp_c, 0)}°C")
        if state.supports("rating"):
            p.drawText(QRectF(w * 0.24, 0, w * 0.26, hdr_h), Qt.AlignmentFlag.AlignCenter, _pen(p, f"SOF {_sof_txt(state.sof)}", "#f8fafc"))
        p.setPen(QColor("#f8fafc"))
        if state.supports("incidents"):
            inc_txt = ovt.incidents_text(state.incidents.my_incident_count, state.incidents.incident_limit)
            p.drawText(QRectF(w * 0.50, 0, w * 0.24, hdr_h), Qt.AlignmentFlag.AlignCenter, inc_txt)
        p.drawText(QRectF(w * 0.74, 0, w * 0.26 - 8, hdr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, datetime.now().strftime("%H:%M"))

        rel = state.relative
        is_multiclass = len({r.car_class_id for r in rel}) > 1
        p_idx = next((i for i, r in enumerate(rel) if r.is_player), len(rel) // 2)
        max_rows_fit = max(3, int((h - hdr_h - ftr_h) // row_h))
        side = min(self._cars_each_side, max(1, (max_rows_fit - 1) // 2))
        window = rel[max(0, p_idx - side) : min(len(rel), p_idx + side + 1)]

        show_last = w >= 460.0
        col_pos_w = round(25.0 * scale) if not narrow else 21.0
        col_num_w = round(38.0 * scale) if not narrow else 30.0
        # overlays/so-mostra-o-que-o-jogo-tem: a coluna que o jogo nao tem fecha e o espaco vai para o nome
        has_flag, has_rating = state.supports("country"), state.supports("rating")
        col_flg_w = (round(22.0 * scale) if not narrow else 18.0) if has_flag else 0.0
        col_logo_w = round(22.0 * scale) if not narrow else 18.0
        col_pill_w = (round(84.0 * scale) if not narrow else 68.0) if has_rating else 0.0
        col_last_w = round(62.0 * scale) if show_last else 0.0
        col_tire_w = round(22.0 * scale) if not narrow else 18.0
        col_gap_w = round(42.0 * scale) if not narrow else 34.0

        x_gap = w - col_gap_w
        x_tire = x_gap - col_tire_w
        x_last = x_tire - col_last_w
        x_pill = x_last - col_pill_w - 4.0
        x_logo = x_pill - col_logo_w - 3.0

        x_pos = 0.0
        x_num = x_pos + col_pos_w
        x_flg = x_num + col_num_w + 4.0
        x_name = x_flg + col_flg_w + 5.0
        name_w = max(54.0, x_logo - x_name - 4.0)

        px_txt = max(10, int(round(12.2 * scale)))
        px_pill = max(8, int(round(9.8 * scale)))
        px_last = max(9, int(round(11.2 * scale)))

        y = hdr_h
        for idx_r, entry in enumerate(window):
            if y + row_h > h - ftr_h + 1.0:
                break
            cls_col = _safe_class_color(entry.car_class_color)
            bg = (
                QColor(176, 122, 16, 246)
                if entry.is_player
                else (QColor(14, 17, 22, 246) if idx_r % 2 == 0 else QColor(19, 23, 30, 246))
            )
            p.fillRect(QRectF(0, y, w, row_h), bg)
            if entry.is_player:
                p.fillRect(QRectF(0, y, 3.5, row_h), QColor("#fde047"))
            elif is_multiclass:
                p.fillRect(QRectF(0, y, 4.0, row_h), cls_col)
            p.setPen(QPen(QColor(255, 255, 255, 20), 0.7))
            p.drawLine(QPointF(0, y + row_h - 0.35), QPointF(w, y + row_h - 0.35))

            txt_col = (
                QColor("#ffffff")
                if entry.is_player
                else (QColor("#fb7185") if entry.lap_rel > 0 else (QColor("#60a5fa") if entry.lap_rel < 0 else QColor("#f8fafc")))
            )

            disp_pos = (entry.class_position or entry.position) if is_multiclass else entry.position
            p.setPen(txt_col)
            p.setFont(make_font(pixel_size=px_txt, weight=QFont.Weight.Bold if entry.is_player else QFont.Weight.DemiBold))
            p.drawText(QRectF(x_pos, y, col_pos_w, row_h), Qt.AlignmentFlag.AlignCenter, str(disp_pos or ovt.NO_DATA))

            p.fillRect(QRectF(x_num, y + 1, col_num_w, row_h - 2), cls_col)
            p.setPen(_contrast_fg(cls_col))
            p.setFont(make_font(pixel_size=max(10, int(round(11.5 * scale))), weight=QFont.Weight.Bold))
            p.drawText(QRectF(x_num, y, col_num_w, row_h), Qt.AlignmentFlag.AlignCenter, f"#{entry.car_number}")

            flg_h = min(row_h - 8.0, (13.0 * scale) if not narrow else 11.0)
            if has_flag:
                draw_country_flag(p, QRectF(x_flg, y + (row_h - flg_h) * 0.5, col_flg_w - 2.0, flg_h), entry.country_code)

            dw = name_w
            # overlays/cor-com-sinal: volta a mais ou a menos vai escrita, alem da cor do nome
            rel_mark = "" if entry.is_player else ovt.lap_rel_mark(entry.lap_rel)
            if rel_mark and dw > 58:
                mark_w = 26.0 * scale
                m_rect = QRectF(x_name + dw - mark_w - 2, y + (row_h - 13.0 * scale) * 0.5, mark_w, 13.0 * scale)
                p.setPen(QPen(txt_col, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(m_rect, 2.5, 2.5)
                _draw_fit(p, m_rect, Qt.AlignmentFlag.AlignCenter, rel_mark, max(7, int(round(8.2 * scale))), QFont.Weight.Bold)
                dw -= mark_w + 5.0
            if (entry.on_pit_road or entry.out_lap) and dw > 58:
                badge_w = 30.0 * scale
                b_rect = QRectF(x_name + dw - badge_w - 2, y + (row_h - 13.0 * scale) * 0.5, badge_w, 13.0 * scale)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ea580c" if entry.on_pit_road else "#2563eb"))
                p.drawRoundedRect(b_rect, 2.5, 2.5)
                p.setPen(QColor("#ffffff"))
                badge_txt = ovt.LABELS["pit"] if entry.on_pit_road else ovt.LABELS["out"]
                _draw_fit(p, b_rect, Qt.AlignmentFlag.AlignCenter, badge_txt, max(7, int(round(8.2 * scale))), QFont.Weight.Bold)
                dw -= badge_w + 5.0
            if entry.has_meatball and state.supports("repair_flag") and dw > 50:
                mb_w, mb_h = 15.0 * scale, 10.5 * scale
                draw_meatball_flag(p, QRectF(x_name + dw - mb_w - 2, y + (row_h - mb_h) * 0.5, mb_w, mb_h))
                dw -= mb_w + 5.0
            p.setPen(txt_col)
            p.setFont(make_font(pixel_size=px_txt, weight=QFont.Weight.Bold if entry.is_player else QFont.Weight.Medium))
            elided = p.fontMetrics().elidedText(entry.driver_name, Qt.TextElideMode.ElideRight, int(dw))
            p.drawText(QRectF(x_name, y, dw, row_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

            logo_pad = 3.0 if narrow else 3.5
            draw_car_logo(p, QRectF(x_logo, y + logo_pad, col_logo_w, row_h - logo_pad * 2.0), entry.car_screen_name, entry.car_class_name)

            pill_h = row_h - (5.0 if narrow else 6.0 * scale)
            if has_rating:
                draw_license_irating_pill(
                    p,
                    QRectF(x_pill, y + (row_h - pill_h) * 0.5, col_pill_w, pill_h),
                    entry.license_letter,
                    entry.license_str,
                    entry.irating,
                    entry.irating_delta,
                    pixel_size=px_pill,
                )

            if show_last:
                p.setFont(make_font(pixel_size=px_last, weight=QFont.Weight.Normal))
                p.drawText(QRectF(x_last, y, col_last_w, row_h), Qt.AlignmentFlag.AlignCenter, _pen(p, _fmt_lap_short(entry.last_lap_time_sec), "#cbd5e1"))

            draw_tire_badge(p, x_tire + col_tire_w * 0.5, y + row_h * 0.5, (7.6 * scale) if not narrow else 6.4, entry.tire_compound)

            if not entry.is_player:
                # overlays/gap-margem-tendencia: a cor do gap e a mesma dos outros overlays; a volta vai no selo
                p.setPen(QColor(ovt.COLORS[ovt.gap_tone(entry.gap_to_player_sec)]))
                p.setFont(make_font(pixel_size=px_last, weight=QFont.Weight.Medium))
                p.drawText(QRectF(x_gap, y, col_gap_w - 4, row_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, ovt.relative_gap(entry.gap_to_player_sec))

            y += row_h

        fy = y
        p.fillRect(QRectF(0, fy, w, ftr_h), QColor(14, 16, 20, 248))
        p.setPen(QColor("#f8fafc"))
        p.setFont(f_hdr)
        p.drawText(QRectF(8, fy, w * 0.25, ftr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, ovt.session_label(state.session_type))
        draw_helmet_icon(p, w * 0.34, fy + ftr_h * 0.5, 10.0 * scale, QColor("#e5e7eb"))
        p.drawText(QRectF(w * 0.34 + 9 * scale, fy, 36 * scale, ftr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(state.total_cars))
        p.drawText(QRectF(w * 0.48, fy, w * 0.28, ftr_h), Qt.AlignmentFlag.AlignCenter, ovt.lap_progress(state.timing.current_lap, _laps_total(state)))
        p.drawText(QRectF(w * 0.76, fy, w * 0.24 - 8, ftr_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, _pen(p, _fmt_mmss(state.session_time_remain_sec), "#f8fafc"))


class Bo2SpotterRejoinWidget(QWidget):
    """Side-by-side spotter proximity bars (CarLeftRight) + safe rejoin pill."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: RaceState | None = None
        self._preview_mode = False
        self.setMinimumSize(330, 54)

    def set_preview_mode(self, enabled: bool) -> None:
        self._preview_mode = enabled
        self.update()

    def set_state(self, state: RaceState) -> None:
        self._state = state
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        state = self._state

        lr = state.car_left_right if state else 0
        rejoin_active = state.rejoin_active if state else False
        rejoin_status = state.rejoin_status if state else "inactive"
        rejoin_gap = state.rejoin_gap_sec if state else None

        if self._preview_mode:
            if lr in (0, 1):
                lr = 3
            if not rejoin_active:
                rejoin_active, rejoin_status, rejoin_gap = True, "clear", 7.0

        bar_w, bar_h = 13.0, h - 10.0
        left_on, right_on = lr in (2, 4, 5), lr in (3, 4, 6)
        left_crit, right_crit = lr in (4, 5), lr in (4, 6)

        if left_on:
            col = QColor("#ff3b30") if left_crit else QColor("#ff9f1c")
            p.setPen(QPen(QColor("#111111"), 1.6))
            p.setBrush(col)
            p.drawRoundedRect(QRectF(4, 5, bar_w, bar_h), 6.0, 6.0)
            if left_crit:
                p.drawRoundedRect(QRectF(21, 10, bar_w * 0.75, bar_h - 10), 4.5, 4.5)

        if right_on:
            col = QColor("#ff3b30") if right_crit else QColor("#ff9f1c")
            p.setPen(QPen(QColor("#111111"), 1.6))
            p.setBrush(col)
            p.drawRoundedRect(QRectF(w - bar_w - 4, 5, bar_w, bar_h), 6.0, 6.0)
            if right_crit:
                p.drawRoundedRect(QRectF(w - bar_w - 21, 10, bar_w * 0.75, bar_h - 10), 4.5, 4.5)

        if rejoin_active:
            pill_w, pill_h = 172.0, 34.0
            pill_rect = QRectF((w - pill_w) * 0.5, 6.0, pill_w, pill_h)
            label = ovt.rejoin_label(rejoin_status)
            if rejoin_status == "hold":
                bg, fg = QColor("#ff453a"), QColor("#ffffff")
            elif rejoin_status == "caution":
                bg, fg = QColor("#f5c542"), QColor("#0a0a0c")
            else:
                bg, fg = QColor("#52e067"), QColor("#0a0a0c")

            p.setBrush(bg)
            p.setPen(QPen(QColor("#0a0a0c"), 2.4))
            p.drawRoundedRect(pill_rect, 7.0, 7.0)

            gap_txt = ovt.rejoin_gap(rejoin_gap)
            p.setPen(fg)
            p.setFont(make_font(pixel_size=15, weight=QFont.Weight.Bold))
            p.drawText(pill_rect.adjusted(12, 0, -12, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            p.drawText(pill_rect.adjusted(12, 0, -12, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, gap_txt)
