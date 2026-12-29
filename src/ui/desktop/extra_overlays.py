from __future__ import annotations

import math
import time
from typing import Any

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from src.telemetry.state import RaceState
from src.ui.desktop.assets import make_font


class PitLaneBarWidget(QWidget):
    """Overlay compacto de pit road: velocidade vs limite, limitador, reparos e timer de parada."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(320, 62)
        self._state: RaceState | None = None
        self._preview_mode = False
        self._stop_started_at: float | None = None
        self._last_stop_sec: float = 0.0
        self._last_sig: tuple | None = None

    def set_preview_mode(self, enabled: bool) -> None:
        if self._preview_mode != bool(enabled):
            self._preview_mode = bool(enabled)
            self._last_sig = None
            self.update()

    def set_state(self, state: RaceState) -> None:
        now = time.monotonic()
        if state.pit.in_pit_stall:
            if self._stop_started_at is None:
                self._stop_started_at = now
            self._last_stop_sec = max(0.0, now - self._stop_started_at)
        else:
            self._stop_started_at = None
            if not state.pit.on_pit_road:
                self._last_stop_sec = 0.0
        self._state = state
        if self._preview_mode:
            return
        flash_bucket = int(now * 4) % 2
        sig = (
            round(state.speed_kph, 0),
            state.pit.pit_speed_limit_kph,
            state.pit.pit_limiter_on,
            state.pit.in_pit_stall,
            round(state.diagnostics.pit_repair_left_sec, 0),
            round(state.diagnostics.pit_opt_repair_left_sec, 0),
            round(self._last_stop_sec, 1),
            flash_bucket,
        )
        if sig != self._last_sig:
            self._last_sig = sig
            self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        sc = max(0.75, min(1.50, w / 460.0))

        if self._preview_mode and (self._state is None or not (self._state.pit.on_pit_road or self._state.pit.in_pit_stall)):
            speed = 58.0
            limit = 60.0
            limiter_on = True
            rep_req = 0.0
            rep_opt = 14.0
            stop_sec = 6.4
            in_stall = False
        elif self._state is not None:
            speed = float(self._state.speed_kph or 0.0)
            limit = float(self._state.pit.pit_speed_limit_kph or 60.0)
            limiter_on = bool(self._state.pit.pit_limiter_on)
            rep_req = float(self._state.diagnostics.pit_repair_left_sec or 0.0)
            rep_opt = float(self._state.diagnostics.pit_opt_repair_left_sec or 0.0)
            stop_sec = self._last_stop_sec
            in_stall = bool(self._state.pit.in_pit_stall)
        else:
            return

        over = speed > limit + 2.0
        warn = (limit - 1.5) <= speed <= (limit + 2.0)
        flash_on = (int(time.monotonic() * 4) % 2) == 0

        if over and flash_on:
            bg = QColor(127, 29, 29, 238)
            brd = QColor("#ef4444")
        else:
            bg = QColor(12, 16, 22, 236)
            brd = QColor("#ef4444" if over else ("#f59e0b" if warn else "#2b3849"))

        panel = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        p.setBrush(bg)
        p.setPen(QPen(brd, 1.6))
        p.drawRoundedRect(panel, 9.0 * sc, 9.0 * sc)

        pad_x = 12.0 * sc
        top_y = 9.0 * sc
        row_h = 26.0 * sc

        # Velocidade atual vs limite
        spd_font = make_font(pixel_size=max(13, int(round(19.0 * sc))), weight=QFont.Weight.Bold)
        p.setFont(spd_font)
        p.setPen(QColor("#fecaca" if over else "#f8fafc"))
        spd_txt = f"{speed:.0f}"
        spd_w = float(p.fontMetrics().horizontalAdvance(spd_txt))
        p.drawText(QRectF(pad_x, top_y, spd_w + 8.0 * sc, row_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, spd_txt)
        p.setFont(make_font(pixel_size=max(9, int(round(10.5 * sc))), weight=QFont.Weight.Medium))
        p.setPen(QColor("#94a3b8"))
        p.drawText(
            QRectF(pad_x + spd_w + 6.0 * sc, top_y + 2.0 * sc, 90.0 * sc, row_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"/ {limit:.0f} km/h",
        )

        # Badge do limitador
        badge_w = 114.0 * sc
        badge_h = 22.0 * sc
        badge_x = (w - badge_w) * 0.5
        badge_rect = QRectF(badge_x, top_y + 2.0 * sc, badge_w, badge_h)
        p.setPen(Qt.PenStyle.NoPen)
        if limiter_on:
            p.setBrush(QColor("#14532d"))
            p.setPen(QPen(QColor("#22c55e"), 1.0))
            b_fg, b_txt = QColor("#86efac"), "LIMITADOR ON"
        else:
            p.setBrush(QColor("#7f1d1d" if over else "#451a03"))
            p.setPen(QPen(QColor("#ef4444" if over else "#f59e0b"), 1.0))
            b_fg = QColor("#fecaca" if over else "#fde68a")
            b_txt = "LIMITADOR OFF"
        p.drawRoundedRect(badge_rect, 5.0 * sc, 5.0 * sc)
        p.setPen(b_fg)
        p.setFont(make_font(pixel_size=max(8, int(round(9.8 * sc))), weight=QFont.Weight.Bold))
        p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, b_txt)

        # Direita: reparos ou cronometro de parada
        right_rect = QRectF(w - 134.0 * sc - pad_x, top_y, 134.0 * sc, row_h)
        if rep_req > 0:
            r_txt, r_col = f"OBR {rep_req:.0f}s", QColor("#f87171")
        elif rep_opt > 0:
            r_txt, r_col = f"OPC {rep_opt:.0f}s", QColor("#fbbf24")
        elif in_stall or stop_sec > 0.05:
            r_txt, r_col = f"BOX {stop_sec:.1f}s", QColor("#38bdf8")
        else:
            r_txt, r_col = "SEM REPAROS", QColor("#94a3b8")
        p.setPen(r_col)
        p.setFont(make_font(pixel_size=max(9, int(round(11.0 * sc))), weight=QFont.Weight.Bold))
        p.drawText(right_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, r_txt)

        # Barra de progresso velocidade / limite
        bar_y = h - 32.0 * sc
        bar_h = 12.0 * sc
        bar_rect = QRectF(pad_x, bar_y, w - pad_x * 2.0, bar_h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(30, 41, 59, 230))
        p.drawRoundedRect(bar_rect, 6.0 * sc, 6.0 * sc)

        ratio = max(0.0, min(1.0, speed / max(1.0, limit * 1.15)))
        fill_w = bar_rect.width() * ratio
        if fill_w > 1.0:
            fill_rect = QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_rect.height())
            grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
            if over:
                grad.setColorAt(0.0, QColor("#f59e0b"))
                grad.setColorAt(1.0, QColor("#ef4444"))
            elif warn:
                grad.setColorAt(0.0, QColor("#22c55e"))
                grad.setColorAt(1.0, QColor("#f59e0b"))
            else:
                grad.setColorAt(0.0, QColor("#0ea5e9"))
                grad.setColorAt(1.0, QColor("#22c55e"))
            p.setBrush(grad)
            p.drawRoundedRect(fill_rect, 6.0 * sc, 6.0 * sc)

        # Marcador vertical exatamente no limite do pit
        lim_x = bar_rect.left() + bar_rect.width() * (1.0 / 1.15)
        p.setPen(QPen(QColor("#f8fafc"), 2.0))
        p.drawLine(int(lim_x), int(bar_rect.top() - 3.0), int(lim_x), int(bar_rect.bottom() + 3.0))

        # Rodape mini
        ftr_y = h - 17.0 * sc
        p.setFont(make_font(pixel_size=max(7, int(round(8.5 * sc))), weight=QFont.Weight.Medium))
        p.setPen(QColor("#94a3b8"))
        sub_left = "PARADO NO BOX" if in_stall else "PIT ROAD"
        if stop_sec > 0.05 and (rep_req > 0 or rep_opt > 0):
            sub_right = f"STOP {stop_sec:.1f}s"
        elif rep_req > 0 and rep_opt > 0:
            sub_right = f"OPC {rep_opt:.0f}s"
        else:
            sub_right = f"LIM {limit:.0f}"
        p.drawText(QRectF(pad_x, ftr_y, w * 0.45, 12.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub_left)
        p.drawText(QRectF(w * 0.55, ftr_y, w * 0.45 - pad_x, 12.0 * sc), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, sub_right)


class DeltaBarWidget(QWidget):
    """Barra horizontal estilo F1 de Delta ao vivo (verde = mais rápido, vermelho = mais lento)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(250, 52)
        self._state: RaceState | None = None
        self._preview_mode = False
        self._last_sig: tuple | None = None

    def set_preview_mode(self, enabled: bool) -> None:
        if self._preview_mode != bool(enabled):
            self._preview_mode = bool(enabled)
            self._last_sig = None
            self.update()

    def set_state(self, state: RaceState) -> None:
        self._state = state
        if self._preview_mode:
            return
        sig = (
            round(state.timing.delta_to_best_sec, 3) if state.timing.delta_to_best_sec is not None else None,
            round(state.timing.delta_to_optimal_sec, 3) if state.timing.delta_to_optimal_sec is not None else None,
        )
        if sig != self._last_sig:
            self._last_sig = sig
            self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        sc = max(0.75, min(1.50, w / 360.0))

        if self._preview_mode and (self._state is None or self._state.timing.delta_to_best_sec is None):
            d_best: float | None = -0.342
            d_opt: float | None = -0.118
        elif self._state is not None:
            d_best = self._state.timing.delta_to_best_sec
            d_opt = self._state.timing.delta_to_optimal_sec
        else:
            return

        is_fast = d_best is not None and d_best <= 0.0
        is_slow = d_best is not None and d_best > 0.0
        brd = QColor("#22c55e" if is_fast else ("#ef4444" if is_slow else "#2c394b"))

        panel = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        p.setBrush(QColor(12, 16, 22, 236))
        p.setPen(QPen(brd, 1.5))
        p.drawRoundedRect(panel, 9.0 * sc, 9.0 * sc)

        pad_x = 12.0 * sc
        # Valor central do delta
        val_txt = f"{d_best:+.3f}s" if d_best is not None else "--.---"
        val_col = QColor("#4ade80" if is_fast else ("#f87171" if is_slow else "#94a3b8"))
        p.setPen(val_col)
        p.setFont(make_font(pixel_size=max(14, int(round(21.0 * sc))), weight=QFont.Weight.Bold))
        p.drawText(QRectF(pad_x, 5.0 * sc, w - pad_x * 2.0, 26.0 * sc), Qt.AlignmentFlag.AlignCenter, val_txt)

        # Barra estilo F1 centrada (esquerda = verde / mais rapido, direita = vermelho / mais lento)
        bar_y = 33.0 * sc
        bar_h = 12.0 * sc
        bar_rect = QRectF(pad_x, bar_y, w - pad_x * 2.0, bar_h)
        cx = bar_rect.center().x()
        half_w = bar_rect.width() * 0.5
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(30, 41, 59, 230))
        p.drawRoundedRect(bar_rect, 6.0 * sc, 6.0 * sc)

        if d_best is not None:
            mag = max(0.0, min(1.0, abs(d_best) / 1.5))
            span = half_w * mag
            if d_best <= 0.0:
                fill = QRectF(cx - span, bar_rect.top(), span, bar_rect.height())
                p.setBrush(QColor("#22c55e"))
            else:
                fill = QRectF(cx, bar_rect.top(), span, bar_rect.height())
                p.setBrush(QColor("#ef4444"))
            p.drawRoundedRect(fill, 4.0 * sc, 4.0 * sc)

        p.setPen(QPen(QColor("#f8fafc"), 1.6))
        p.drawLine(int(cx), int(bar_rect.top() - 2.0), int(cx), int(bar_rect.bottom() + 2.0))

        # Rodape: Melhor vs Otimo
        ftr_y = h - 22.0 * sc
        p.setFont(make_font(pixel_size=max(8, int(round(9.8 * sc))), weight=QFont.Weight.Medium))
        p.setPen(QColor("#cbd5e1"))
        best_lbl = f"MELHOR {d_best:+.3f}" if d_best is not None else "MELHOR --"
        opt_lbl = f"ÓTIMO {d_opt:+.3f}" if d_opt is not None else "ÓTIMO --"
        p.drawText(QRectF(pad_x, ftr_y, w * 0.5 - pad_x, 16.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, best_lbl)
        p.drawText(QRectF(w * 0.5, ftr_y, w * 0.5 - pad_x, 16.0 * sc), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, opt_lbl)


class MiniFuelWidget(QWidget):
    """Pill compacto de combustível: tanque atual, autonomia, margem e box programado."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(210, 62)
        self._state: RaceState | None = None
        self._preview_mode = False
        self._last_sig: tuple | None = None

    def set_preview_mode(self, enabled: bool) -> None:
        if self._preview_mode != bool(enabled):
            self._preview_mode = bool(enabled)
            self._last_sig = None
            self.update()

    def set_state(self, state: RaceState) -> None:
        self._state = state
        if self._preview_mode:
            return
        sig = (
            round(state.fuel.level_l, 1),
            round(state.fuel.laps_remaining, 1) if state.fuel.laps_remaining is not None else None,
            round(state.fuel.avg_per_lap_l, 2) if state.fuel.avg_per_lap_l is not None else None,
            state.session_laps_remain,
            round(state.pit.pit_sv_fuel_l, 1) if (state.pit.pit_sv_flags & 0x10) else 0.0,
        )
        if sig != self._last_sig:
            self._last_sig = sig
            self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        sc = max(0.75, min(1.50, w / 300.0))

        if self._preview_mode and (self._state is None or not self._state.connected):
            tank = 18.4
            laps_rem: float | None = 6.5
            sess_rem: int | None = 5
            pit_fuel = 12.0
            avg_l = 2.85
        elif self._state is not None:
            tank = float(self._state.fuel.level_l or 0.0)
            laps_rem = self._state.fuel.laps_remaining
            sess_rem = self._state.session_laps_remain
            pit_fuel = float(self._state.pit.pit_sv_fuel_l or 0.0) if (self._state.pit.pit_sv_flags & 0x10) else 0.0
            avg_l = self._state.fuel.avg_per_lap_l
        else:
            return

        margin: float | None = (laps_rem - sess_rem) if (laps_rem is not None and sess_rem is not None) else None
        if margin is not None:
            m_col = QColor("#4ade80" if margin >= 0.5 else ("#fbbf24" if margin >= -1.0 else "#f87171"))
            brd = QColor("#22c55e" if margin >= 0.5 else ("#f59e0b" if margin >= -1.0 else "#ef4444"))
            m_txt = f"{margin:+.1f}v"
        elif laps_rem is not None and laps_rem <= 1.5:
            m_col, brd, m_txt = QColor("#f87171"), QColor("#ef4444"), "CRÍTICO"
        else:
            m_col, brd, m_txt = QColor("#94a3b8"), QColor("#2b3849"), "--"

        panel = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        p.setBrush(QColor(12, 16, 22, 236))
        p.setPen(QPen(brd, 1.5))
        p.drawRoundedRect(panel, 9.0 * sc, 9.0 * sc)

        pad_x = 12.0 * sc
        col_w = (w - pad_x * 2.0) / 3.0
        lbl_f = make_font(pixel_size=max(7, int(round(8.8 * sc))), weight=QFont.Weight.Bold)
        val_f = make_font(pixel_size=max(12, int(round(16.5 * sc))), weight=QFont.Weight.Bold)

        # Coluna 1: Tanque
        p.setFont(lbl_f)
        p.setPen(QColor("#8ba0b8"))
        p.drawText(QRectF(pad_x, 8.0 * sc, col_w, 14.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "TANQUE")
        p.setFont(val_f)
        p.setPen(QColor("#f8fafc"))
        p.drawText(QRectF(pad_x, 22.0 * sc, col_w, 24.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"{tank:.1f} L")

        # Coluna 2: Autonomia
        c2x = pad_x + col_w
        p.setFont(lbl_f)
        p.setPen(QColor("#8ba0b8"))
        p.drawText(QRectF(c2x, 8.0 * sc, col_w, 14.0 * sc), Qt.AlignmentFlag.AlignCenter, "AUTONOMIA")
        p.setFont(val_f)
        p.setPen(QColor("#38bdf8"))
        auto_txt = f"{laps_rem:.1f}v" if laps_rem is not None else "--"
        p.drawText(QRectF(c2x, 22.0 * sc, col_w, 24.0 * sc), Qt.AlignmentFlag.AlignCenter, auto_txt)

        # Coluna 3: Margem
        c3x = pad_x + col_w * 2.0
        p.setFont(lbl_f)
        p.setPen(QColor("#8ba0b8"))
        p.drawText(QRectF(c3x, 8.0 * sc, col_w, 14.0 * sc), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "MARGEM")
        p.setFont(val_f)
        p.setPen(m_col)
        p.drawText(QRectF(c3x, 22.0 * sc, col_w, 24.0 * sc), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, m_txt)

        # Divisor + linha de rodape (box programado e consumo medio)
        p.setPen(QPen(QColor(45, 58, 76, 180), 1.0))
        p.drawLine(int(pad_x), int(h - 26.0 * sc), int(w - pad_x), int(h - 26.0 * sc))
        p.setFont(make_font(pixel_size=max(8, int(round(9.8 * sc))), weight=QFont.Weight.Bold))
        if pit_fuel > 0:
            p.setPen(QColor("#fbbf24"))
            p.drawText(QRectF(pad_x, h - 23.0 * sc, w * 0.56 - pad_x, 18.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"BOX: +{pit_fuel:.0f} L")
        else:
            p.setPen(QColor("#64748b"))
            p.drawText(QRectF(pad_x, h - 23.0 * sc, w * 0.56 - pad_x, 18.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "BOX: SEM FUEL")
        p.setPen(QColor("#94a3b8"))
        p.setFont(make_font(pixel_size=max(8, int(round(9.5 * sc))), weight=QFont.Weight.Medium))
        avg_txt = f"{avg_l:.2f} L/v" if avg_l else "-- L/v"
        p.drawText(QRectF(w * 0.56, h - 23.0 * sc, w * 0.44 - pad_x, 18.0 * sc), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, avg_txt)


class ApexAIOverlayWidget(QWidget):
    """Overlay nativo flutuante da orbe animada do Apex AI com ultima pergunta, resposta e acao."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(320, 92)
        self._state: RaceState | None = None
        self._live: dict[str, Any] = {}
        self._preview_mode = False
        self._phase = 0.0
        self._smooth_level = 0.0

    def set_preview_mode(self, enabled: bool) -> None:
        if self._preview_mode != bool(enabled):
            self._preview_mode = bool(enabled)
            self.update()

    def set_live_data(self, state: RaceState, live: dict[str, Any] | None = None) -> None:
        self._state = state
        self._live = dict(live) if isinstance(live, dict) else {}
        self._phase += 0.14
        connected = bool(state.connected)
        is_speaking = connected and bool(self._live.get("is_speaking", False))
        v_status = str(self._live.get("voice_status") or "disabled")
        is_ptt = connected and v_status == "ptt_recording"
        in_rms = float(self._live.get("voice_rms") or 0.0)
        out_rms = float(self._live.get("output_rms") or 0.0)
        if not connected:
            target = 0.08
        elif is_speaking:
            target = max(0.22, min(1.0, out_rms * 4.5 + 0.18))
        elif is_ptt:
            target = max(0.28, min(1.0, in_rms * 6.0))
        elif v_status != "disabled":
            target = min(1.0, in_rms * 5.0)
        else:
            target = 0.04
        self._smooth_level += (target - self._smooth_level) * 0.25
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            w, h = float(self.width()), float(self.height())
            if w < 10 or h < 10:
                return
            sc = max(0.75, min(1.45, w / 420.0))

            connected = bool(self._state and self._state.connected)
            live = self._live
            v_enabled = bool(live.get("voice_enabled", False))
            v_status = str(live.get("voice_status") or ("listening" if v_enabled else "disabled"))
            is_speaking = connected and bool(live.get("is_speaking", False))
            is_ptt = connected and v_status == "ptt_recording"

            if not connected:
                status_txt, accent = "EM ESPERA", QColor("#64748b")
                brd_col = QColor("#475569")
                orb_hi, orb_mid, orb_lo = QColor("#cbd5e1"), QColor("#64748b"), QColor("#334155")
            elif is_speaking:
                status_txt, accent = "FALANDO", QColor("#38bdf8")
                brd_col = QColor("#38bdf8")
                orb_hi, orb_mid, orb_lo = QColor("#e0f2fe"), QColor("#38bdf8"), QColor("#4f46e5")
            elif is_ptt:
                status_txt, accent = "PTT ATIVO", QColor("#10b981")
                brd_col = QColor("#10b981")
                orb_hi, orb_mid, orb_lo = QColor("#d1fae5"), QColor("#10b981"), QColor("#0d9488")
            elif v_status != "disabled" and v_enabled:
                status_txt, accent = "ESCUTANDO", QColor("#2fd675")
                brd_col = QColor("#10b981")
                orb_hi, orb_mid, orb_lo = QColor("#a7f3d0"), QColor("#10b981"), QColor("#0369a1")
            else:
                status_txt, accent = "PAUSADO", QColor("#94a3b8")
                brd_col = QColor("#475569")
                orb_hi, orb_mid, orb_lo = QColor("#cbd5e1"), QColor("#64748b"), QColor("#1e293b")

            panel = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
            p.setBrush(QColor(11, 15, 22, 232))
            p.setPen(QPen(brd_col, 1.5))
            p.drawRoundedRect(panel, 12.0 * sc, 12.0 * sc)

            # Orbe animada a esquerda
            orb_area = min(h - 14.0 * sc, 78.0 * sc)
            cx = 12.0 * sc + orb_area * 0.5
            cy = h * 0.5
            breath = math.sin(self._phase * 0.65) * 1.6 * sc
            base_r = max(12.0, min(orb_area * 0.34, 24.0 * sc)) + breath * 0.5 + self._smooth_level * 6.0 * sc

            halo_r = base_r + 12.0 * sc
            halo = QRadialGradient(cx, cy, halo_r)
            h_col = QColor(accent)
            h_col.setAlpha(int(round(65 + self._smooth_level * 85)))
            h_end = QColor(accent)
            h_end.setAlpha(0)
            halo.setColorAt(0.0, h_col)
            halo.setColorAt(1.0, h_end)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QRectF(cx - halo_r, cy - halo_r, halo_r * 2.0, halo_r * 2.0))

            ring_r = base_r + 4.0 * sc + math.sin(self._phase) * (1.2 + self._smooth_level * 3.0) * sc
            ring_col = QColor(accent)
            ring_col.setAlpha(130 if connected else 80)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(ring_col, 1.4))
            p.drawEllipse(QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0))

            orb = QRadialGradient(cx - base_r * 0.28, cy - base_r * 0.28, base_r * 1.25)
            orb.setColorAt(0.0, orb_hi)
            orb.setColorAt(0.5, orb_mid)
            orb.setColorAt(1.0, orb_lo)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(orb)
            p.drawEllipse(QRectF(cx - base_r, cy - base_r, base_r * 2.0, base_r * 2.0))

            # Textos a direita
            tx = cx + orb_area * 0.5 + 8.0 * sc
            tw = max(80.0, w - tx - 12.0 * sc)
            last_pilot = live.get("last_pilot") if isinstance(live.get("last_pilot"), dict) else None
            last_reply = live.get("last_reply") if isinstance(live.get("last_reply"), dict) else None
            last_action = live.get("last_action") if isinstance(live.get("last_action"), dict) else None

            pilot_txt = str(last_pilot.get("text") or "").strip() if last_pilot else ""
            reply_txt = str(last_reply.get("text") or "").strip() if last_reply else ""
            action_txt = str(last_action.get("text") or "").strip() if last_action else ""

            if self._preview_mode and not reply_txt and not pilot_txt:
                status_txt, accent = "FALANDO", QColor("#38bdf8")
                pilot_txt = "como está o combustível?"
                reply_txt = "Você tem 22 litros no tanque, autonomia para cerca de 7 voltas."
                action_txt = "barra de delta ativado"

            top_y = 10.0 * sc
            # Cabecalho: APEX AI + badge de status + acao
            p.setFont(make_font(pixel_size=max(8, int(round(9.8 * sc))), weight=QFont.Weight.Bold))
            p.setPen(QColor("#e2e8f0"))
            p.drawText(QRectF(tx, top_y, 64.0 * sc, 16.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "APEX AI")

            badge_x = tx + 58.0 * sc
            p.setFont(make_font(pixel_size=max(7, int(round(8.2 * sc))), weight=QFont.Weight.Bold))
            st_w = min(tw * 0.42, float(p.fontMetrics().horizontalAdvance(status_txt)) + 12.0 * sc)
            st_rect = QRectF(badge_x, top_y + 1.0 * sc, st_w, 14.0 * sc)
            st_bg = QColor(accent)
            st_bg.setAlpha(42)
            st_brd = QColor(accent)
            st_brd.setAlpha(140)
            p.setBrush(st_bg)
            p.setPen(QPen(st_brd, 1.0))
            p.drawRoundedRect(st_rect, 4.0 * sc, 4.0 * sc)
            p.setPen(accent)
            p.drawText(st_rect, Qt.AlignmentFlag.AlignCenter, status_txt)

            if action_txt:
                act_x = st_rect.right() + 6.0 * sc
                act_w = max(0.0, tx + tw - act_x)
                if act_w > 46.0 * sc:
                    p.setFont(make_font(pixel_size=max(7, int(round(7.8 * sc))), weight=QFont.Weight.Bold))
                    act_elided = p.fontMetrics().elidedText(action_txt.upper(), Qt.TextElideMode.ElideRight, int(act_w - 10.0 * sc))
                    a_rect = QRectF(act_x, top_y + 1.0 * sc, act_w, 14.0 * sc)
                    p.setBrush(QColor(245, 158, 11, 36))
                    p.setPen(QPen(QColor(245, 158, 11, 130), 1.0))
                    p.drawRoundedRect(a_rect, 4.0 * sc, 4.0 * sc)
                    p.setPen(QColor("#fbbf24"))
                    p.drawText(a_rect, Qt.AlignmentFlag.AlignCenter, act_elided)

            cur_y = top_y + 20.0 * sc
            if pilot_txt:
                pf = make_font(pixel_size=max(8, int(round(9.5 * sc))), weight=QFont.Weight.Medium)
                pf.setItalic(True)
                p.setFont(pf)
                p.setPen(QColor("#94a3b8"))
                elided_p = p.fontMetrics().elidedText(f"“{pilot_txt}”", Qt.TextElideMode.ElideRight, int(tw))
                p.drawText(QRectF(tx, cur_y, tw, 15.0 * sc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided_p)
                cur_y += 16.0 * sc

            if not reply_txt:
                reply_txt = (
                    "Pronto no rádio, piloto. Diga “Apex” ou use o PTT."
                    if connected
                    else "Aguardando sessão do iRacing (modo espera)."
                )
            p.setFont(make_font(pixel_size=max(9, int(round(11.2 * sc))), weight=QFont.Weight.DemiBold))
            p.setPen(QColor("#f8fafc" if connected or self._preview_mode else "#cbd5e1"))
            reply_rect = QRectF(tx, cur_y, tw, max(20.0, h - cur_y - 8.0 * sc))
            p.drawText(reply_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, reply_txt)
        finally:
            p.end()
