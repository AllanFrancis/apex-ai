from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget

from src.obs import overlay_text as ovt
from src.telemetry.state import RaceState
from src.ui.desktop.assets import draw_fit
from src.ui.desktop.bo2_widgets import (
    Bo2InputsWidget,
    Bo2RelativeWidget,
    Bo2SpotterRejoinWidget,
    Bo2StandingsWidget,
    relative_height_for_side,
    standings_height_for_rows,
)
from src.ui.desktop.extra_overlays import (
    ApexAIOverlayWidget,
    DeltaBarWidget,
    GapRivalsWidget,
    MiniFuelWidget,
    PitLaneBarWidget,
)
from src.ui.desktop.radar_widget import ForzaRadarWidget
from src.obs.radio_caption import OVERLAY_TITLE
from src.ui.desktop.track_map_widget import TrackMapWidget


DEFAULT_OVERLAY_CONFIG: dict[str, Any] = {
    "locked": True,
    "scale": 1.0,
    "opacity": 0.96,
    "standings_rows": 10,
    "relative_each_side": 4,
    "standings": {"enabled": False, "x": None, "y": None, "w": 650, "h": 318},
    "relative": {"enabled": False, "x": None, "y": None, "w": 530, "h": 276},
    "spotter_rejoin": {"enabled": False, "x": None, "y": None, "w": 480, "h": 78},
    "inputs": {"enabled": False, "wheel_model": "auto", "x": None, "y": None, "w": 540, "h": 116},
    "radar": {"enabled": False, "x": None, "y": None, "w": 260, "h": 260, "opacity": 0.80},
    "pit_lane": {"enabled": False, "x": None, "y": None, "w": 460, "h": 88},
    "delta_bar": {"enabled": False, "x": None, "y": None, "w": 360, "h": 74},
    "gap_rivals": {"enabled": False, "x": None, "y": None, "w": 340, "h": 96},
    "mini_fuel": {"enabled": False, "x": None, "y": None, "w": 300, "h": 84},
    "track_map": {"enabled": False, "x": None, "y": None, "w": 320, "h": 260},
    "apex_ai": {"enabled": False, "show_context_cards": False, "x": None, "y": None, "w": 420, "h": 148},
}

_CONTAINER_MARGIN = 4
# Coluna do centro, de cima para baixo: na escala 1,0 ficam em y 18, 104 e 186.
# A barra do box fica na base, logo acima de Pedais e Volante, para nao descer sobre o radar.
CENTER_STACK: tuple[str, ...] = ("spotter_rejoin", "delta_bar", "gap_rivals")
BOTTOM_MARGIN = 26
CENTER_STACK_TOP = 18
CENTER_STACK_GAP = 8
# Etiqueta do overlay destravado: duas linhas
UNLOCK_TAG_W = 300
UNLOCK_TAG_H = 34

_META_KEYS = frozenset({"locked", "scale", "opacity", "standings_rows", "relative_each_side"})
_PREVIEWABLE_TYPES = (
    Bo2SpotterRejoinWidget,
    ForzaRadarWidget,
    PitLaneBarWidget,
    DeltaBarWidget,
    GapRivalsWidget,
    MiniFuelWidget,
    TrackMapWidget,
    ApexAIOverlayWidget,
)


class OverlayContainerWindow(QWidget):
    """Janela flutuante nativa PySide6: transparente, sempre no topo e, travada, deixa o clique passar para o jogo."""

    def __init__(
        self,
        overlay_id: str,
        title: str,
        content: QWidget,
        on_moved: Callable[[str, int, int], None] | None = None,
    ) -> None:
        super().__init__(None)
        self.overlay_id = overlay_id
        self.overlay_title = title
        self.content = content
        self._on_moved = on_moved
        self._locked = True
        self._drag_offset: QPoint | None = None

        self.setWindowTitle(f"Apex AI — {title}")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(_CONTAINER_MARGIN, _CONTAINER_MARGIN, _CONTAINER_MARGIN, _CONTAINER_MARGIN)
        lay.setSpacing(0)
        lay.addWidget(content)

        self._apply_window_flags(locked=True, reshow=False)

    def _apply_window_flags(self, locked: bool, reshow: bool = True) -> None:
        was_visible = self.isVisible()
        self._locked = locked
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if locked:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)
        self.setCursor(Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.OpenHandCursor)
        if isinstance(self.content, _PREVIEWABLE_TYPES):
            self.content.set_preview_mode(not locked)
        if reshow and was_visible:
            self.show()
        self.update()

    def set_locked(self, locked: bool) -> None:
        if locked != self._locked:
            self._apply_window_flags(locked=locked, reshow=True)

    def paintEvent(self, _event) -> None:
        if self._locked:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0)
        p.setBrush(QColor(14, 24, 36, 95))
        pen = QPen(QColor("#38bdf8"), 2.0, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawRoundedRect(r, 6.0, 6.0)

        # overlays/destravado-ensina-a-travar: duas linhas, a segunda diz como travar de novo
        drag_txt, lock_txt = ovt.lock_hint(self.overlay_title)
        tag_r = QRectF(8, 2, min(UNLOCK_TAG_W, self.width() - 16), UNLOCK_TAG_H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0284c7"))
        p.drawRoundedRect(tag_r, 4.0, 4.0)
        p.setPen(QColor("#ffffff"))
        line_h = UNLOCK_TAG_H / 2.0
        draw_fit(p, QRectF(tag_r.left() + 4, tag_r.top(), tag_r.width() - 8, line_h), Qt.AlignmentFlag.AlignCenter, drag_txt, 11, QFont.Weight.Bold)
        draw_fit(p, QRectF(tag_r.left() + 4, tag_r.top() + line_h, tag_r.width() - 8, line_h), Qt.AlignmentFlag.AlignCenter, lock_txt, 11, QFont.Weight.Medium)

    def mousePressEvent(self, event) -> None:
        if not self._locked and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if not self._locked and self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if not self._locked and self._drag_offset is not None:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self._on_moved is not None:
                pos = self.pos()
                self._on_moved(self.overlay_id, pos.x(), pos.y())
            event.accept()


class OverlayManager:
    """Gerencia os mini-overlays nativos (BO2, Forza Radar, Pit Lane, Delta, Combustível) para o Monitor 1."""

    def __init__(
        self,
        get_state: Callable[[], RaceState],
        initial_config: dict[str, Any] | None = None,
        on_position_changed: Callable[[str, int, int], None] | None = None,
        get_track_points: Callable[[str], list[tuple[float, float]] | None] | None = None,
        get_apex_live: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._get_state = get_state
        self._on_position_changed = on_position_changed
        self._get_track_points = get_track_points
        self._get_apex_live = get_apex_live
        self._locked = True

        self.standings_widget = Bo2StandingsWidget(compact=False, max_rows=10)
        self.relative_widget = Bo2RelativeWidget(compact=False, cars_each_side=4)
        self.spotter_widget = Bo2SpotterRejoinWidget()
        self.inputs_widget = Bo2InputsWidget()
        self.radar_widget = ForzaRadarWidget()
        self.pit_lane_widget = PitLaneBarWidget()
        self.delta_widget = DeltaBarWidget()
        self.gap_rivals_widget = GapRivalsWidget()
        self.mini_fuel_widget = MiniFuelWidget()
        self.track_map_widget = TrackMapWidget()
        self.apex_ai_widget = ApexAIOverlayWidget()

        self.windows: dict[str, OverlayContainerWindow] = {
            "standings": OverlayContainerWindow("standings", ovt.overlay_name("standings").upper(), self.standings_widget, self._handle_move),
            "relative": OverlayContainerWindow("relative", ovt.overlay_name("relative").upper(), self.relative_widget, self._handle_move),
            "spotter_rejoin": OverlayContainerWindow("spotter_rejoin", ovt.overlay_name("spotter_rejoin").upper(), self.spotter_widget, self._handle_move),
            "inputs": OverlayContainerWindow("inputs", ovt.overlay_name("inputs").upper(), self.inputs_widget, self._handle_move),
            "radar": OverlayContainerWindow("radar", ovt.overlay_name("radar").upper(), self.radar_widget, self._handle_move),
            "pit_lane": OverlayContainerWindow("pit_lane", ovt.overlay_name("pit_lane").upper(), self.pit_lane_widget, self._handle_move),
            "delta_bar": OverlayContainerWindow("delta_bar", ovt.overlay_name("delta_bar").upper(), self.delta_widget, self._handle_move),
            "gap_rivals": OverlayContainerWindow("gap_rivals", ovt.overlay_name("gap_rivals").upper(), self.gap_rivals_widget, self._handle_move),
            "mini_fuel": OverlayContainerWindow("mini_fuel", ovt.overlay_name("mini_fuel").upper(), self.mini_fuel_widget, self._handle_move),
            "track_map": OverlayContainerWindow("track_map", ovt.overlay_name("track_map").upper(), self.track_map_widget, self._handle_move),
            "apex_ai": OverlayContainerWindow("apex_ai", OVERLAY_TITLE.upper(), self.apex_ai_widget, self._handle_move),
        }

        self._enabled: dict[str, bool] = {k: False for k in self.windows}
        self._config: dict[str, Any] = self._merge_config(initial_config or {})

        self._fast_timer = QTimer()
        self._fast_timer.timeout.connect(self._tick_fast)
        self._fast_timer.start(33)  # ~30 Hz suave para Inputs, Spotter, Radar, Delta e Pit

        self._slow_timer = QTimer()
        self._slow_timer.timeout.connect(self._tick_slow)
        self._slow_timer.start(200)  # 5 Hz para Standings, Relative e Mini-Fuel

        self.apply_config(self._config)

    @staticmethod
    def _merge_config(raw: dict[str, Any]) -> dict[str, Any]:
        scale = float(raw.get("scale", DEFAULT_OVERLAY_CONFIG["scale"]) or 1.0)
        opacity = float(raw.get("opacity", DEFAULT_OVERLAY_CONFIG["opacity"]) or 0.95)
        st_rows = int(raw.get("standings_rows", DEFAULT_OVERLAY_CONFIG["standings_rows"]) or 10)
        rel_side = int(raw.get("relative_each_side", DEFAULT_OVERLAY_CONFIG["relative_each_side"]) or 4)
        merged: dict[str, Any] = {
            "locked": bool(raw.get("locked", True)),
            "scale": round(max(0.75, min(1.50, scale)), 2),
            "opacity": round(max(0.35, min(1.0, opacity)), 2),
            "standings_rows": max(6, min(20, st_rows)),
            "relative_each_side": max(2, min(6, rel_side)),
        }
        for oid, spec in DEFAULT_OVERLAY_CONFIG.items():
            if oid in _META_KEYS or not isinstance(spec, dict):
                continue
            base = dict(spec)
            if isinstance(raw.get(oid), dict):
                base.update(raw[oid])
            merged[oid] = base
        return merged

    def _center_stack_y(self, oid: str) -> int:
        """Altura de fabrica na coluna do centro, empilhada pela altura de quem vem antes.

        overlays/posicoes-de-fabrica-sem-sobreposicao: spotter, delta e Frente & Tras nao se cobrem
        em nenhuma escala.
        """
        scale = float(getattr(self, "_config", DEFAULT_OVERLAY_CONFIG).get("scale", 1.0) or 1.0)
        y = CENTER_STACK_TOP
        for other in CENTER_STACK:
            if other == oid:
                break
            y += self._compute_target_size(other, DEFAULT_OVERLAY_CONFIG[other], scale)[1] + CENTER_STACK_GAP
        return y

    def _default_position(self, oid: str, w: int, h: int) -> tuple[int, int]:
        screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry() if screen is not None else QRectF(0, 0, 1920, 1080).toRect()
        if oid in CENTER_STACK:
            return geo.x() + max(20, (geo.width() - w) // 2), geo.y() + self._center_stack_y(oid)
        if oid == "pit_lane":
            scale = float(getattr(self, "_config", DEFAULT_OVERLAY_CONFIG).get("scale", 1.0) or 1.0)
            inputs_h = self._compute_target_size("inputs", DEFAULT_OVERLAY_CONFIG["inputs"], scale)[1]
            y = geo.height() - BOTTOM_MARGIN - inputs_h - CENTER_STACK_GAP - h
            return geo.x() + max(20, (geo.width() - w) // 2), geo.y() + max(20, y)
        if oid == "standings":
            return geo.x() + 24, geo.y() + 34
        if oid == "relative":
            return geo.x() + max(20, geo.width() - w - 24), geo.y() + max(20, geo.height() - h - 24)
        if oid == "radar":
            return geo.x() + max(20, (geo.width() - w) // 2), geo.y() + max(20, (geo.height() - h) // 2)
        if oid == "mini_fuel":
            return geo.x() + 24, geo.y() + max(20, geo.height() - h - 26)
        if oid == "track_map":
            return geo.x() + 24, geo.y() + max(20, (geo.height() - h) // 2)
        if oid == "apex_ai":
            return geo.x() + max(20, geo.width() - w - 24), geo.y() + 24
        return geo.x() + max(20, (geo.width() - w) // 2), geo.y() + max(20, geo.height() - h - BOTTOM_MARGIN)

    @staticmethod
    def _is_rect_visible_on_any_screen(x: int, y: int, w: int, h: int) -> bool:
        screens = QGuiApplication.screens()
        if not screens:
            return True
        rect = QRectF(float(x), float(y), float(max(1, w)), float(max(1, h))).toRect()
        min_w = min(40, max(1, w))
        min_h = min(40, max(1, h))
        for scr in screens:
            inter = scr.availableGeometry().intersected(rect)
            if inter.width() >= min_w and inter.height() >= min_h:
                return True
        return False

    def _handle_move(self, oid: str, x: int, y: int) -> None:
        if oid in self._config and isinstance(self._config[oid], dict):
            self._config[oid]["x"] = x
            self._config[oid]["y"] = y
        if self._on_position_changed is not None:
            self._on_position_changed(oid, x, y)

    def _should_show_overlay(self, oid: str, state: RaceState) -> bool:
        if not self._enabled.get(oid, False):
            return False
        if not self._locked:
            return True
        if not state.connected:
            return False
        if oid == "apex_ai":
            return True
        if oid == "pit_lane":
            return bool(state.pit.on_pit_road or state.pit.in_pit_stall)
        if oid in ("inputs", "spotter_rejoin", "radar", "delta_bar", "gap_rivals", "mini_fuel", "track_map") and not state.is_on_track:
            return False
        return True

    def _sync_visibility(self, state: RaceState) -> None:
        for oid, win in self.windows.items():
            want = self._should_show_overlay(oid, state)
            if want and not win.isVisible():
                win.show()
            elif not want and win.isVisible():
                win.hide()

    def _compute_target_size(self, oid: str, ocfg: dict[str, Any], scale: float) -> tuple[int, int]:
        base_w = int(ocfg.get("w") or DEFAULT_OVERLAY_CONFIG[oid]["w"])
        target_w = max(120, int(round(base_w * scale)))
        # O widget ocupa a janela menos a margem do container; a altura nunca fica abaixo do que
        # ele precisa para as linhas configuradas, na escala que ele mesmo usa para desenhar.
        min_h = 0
        if oid == "standings":
            rows = int(self._config.get("standings_rows", 10))
            base_h = 58 + rows * 27
            min_h = standings_height_for_rows(target_w - _CONTAINER_MARGIN * 2, rows) + _CONTAINER_MARGIN * 2
        elif oid == "relative":
            side = int(self._config.get("relative_each_side", 4))
            base_h = 54 + (side * 2 + 1) * 26
            min_h = relative_height_for_side(target_w - _CONTAINER_MARGIN * 2, side) + _CONTAINER_MARGIN * 2
        elif oid == "apex_ai":
            base_h = (
                self.apex_ai_widget.desired_base_height()
                if bool(ocfg.get("show_context_cards", False))
                else self.apex_ai_widget.BASE_HEIGHT_COMPACT
            )
        else:
            base_h = int(ocfg.get("h") or DEFAULT_OVERLAY_CONFIG[oid]["h"])
        return target_w, max(48, min_h, int(round(base_h * scale)))

    def apply_config(self, cfg: dict[str, Any]) -> None:
        self._config = self._merge_config(cfg)
        self._locked = bool(self._config.get("locked", True))
        scale = float(self._config["scale"])
        opacity = float(self._config["opacity"])
        self.standings_widget.set_max_rows(int(self._config["standings_rows"]))
        self.relative_widget.set_cars_each_side(int(self._config["relative_each_side"]))
        self.apex_ai_widget.set_show_context_cards(bool(self._config["apex_ai"].get("show_context_cards", False)))
        self.inputs_widget.set_wheel_model(str(self._config["inputs"].get("wheel_model", "auto") or "auto"))

        state = self._get_state()
        for oid, win in self.windows.items():
            ocfg = self._config[oid]
            w, h = self._compute_target_size(oid, ocfg, scale)
            win.content.setMinimumSize(0, 0)
            win.resize(w, h)
            x, y = ocfg.get("x"), ocfg.get("y")
            needs_reset = x is None or y is None
            if not needs_reset:
                try:
                    ix, iy = int(x), int(y)
                    needs_reset = not self._is_rect_visible_on_any_screen(ix, iy, w, h)
                except (TypeError, ValueError):
                    needs_reset = True
            if needs_reset:
                ix, iy = self._default_position(oid, w, h)
                self._config[oid]["x"] = ix
                self._config[oid]["y"] = iy
            win.move(int(ix), int(iy))
            win.set_locked(self._locked)
            if oid == "radar":
                rad_op = float(ocfg.get("opacity", 0.80))
                self.radar_widget.set_radar_opacity(rad_op)
                win.setWindowOpacity(1.0)
            else:
                win.setWindowOpacity(opacity)
            self._enabled[oid] = bool(ocfg.get("enabled", False))
        self._sync_visibility(state)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self._config["locked"] = locked
        for win in self.windows.values():
            win.set_locked(locked)
        self._sync_visibility(self._get_state())

    def set_overlay_enabled(self, oid: str, enabled: bool) -> None:
        if oid not in self.windows:
            return
        self._enabled[oid] = enabled
        self._config[oid]["enabled"] = enabled
        self._sync_visibility(self._get_state())

    def reset_positions(self) -> dict[str, Any]:
        scale = float(self._config.get("scale", 1.0))
        for oid, win in self.windows.items():
            base_w = int(DEFAULT_OVERLAY_CONFIG[oid]["w"])
            w, h = self._compute_target_size(oid, DEFAULT_OVERLAY_CONFIG[oid], scale)
            x, y = self._default_position(oid, w, h)
            self._config[oid]["x"] = x
            self._config[oid]["y"] = y
            self._config[oid]["w"] = base_w
            self._config[oid]["h"] = int(round(h / max(0.5, scale)))
            win.content.setMinimumSize(0, 0)
            win.resize(w, h)
            win.move(x, y)
        return self.get_config()

    def get_config(self) -> dict[str, Any]:
        return {
            "locked": self._locked,
            "scale": float(self._config.get("scale", 1.0)),
            "opacity": float(self._config.get("opacity", 0.95)),
            "standings_rows": int(self._config.get("standings_rows", 10)),
            "relative_each_side": int(self._config.get("relative_each_side", 4)),
            **{oid: dict(self._config[oid]) for oid in self.windows},
        }

    def any_enabled(self) -> bool:
        return any(self._enabled.values())

    def _tick_fast(self) -> None:
        fast_ids = ("inputs", "spotter_rejoin", "radar", "pit_lane", "delta_bar", "track_map", "apex_ai")
        if not any(self._enabled.get(oid) for oid in fast_ids):
            return
        state = self._get_state()
        for oid in fast_ids:
            win = self.windows[oid]
            want = self._should_show_overlay(oid, state)
            if want and not win.isVisible():
                win.show()
            elif not want and win.isVisible():
                win.hide()
                if oid == "inputs":
                    self.inputs_widget.clear()
        if self._enabled.get("inputs") and self.windows["inputs"].isVisible():
            if state.connected:
                self.inputs_widget.push_state(state)
            else:
                self.inputs_widget.clear()
        if self._enabled.get("spotter_rejoin") and self.windows["spotter_rejoin"].isVisible():
            self.spotter_widget.set_state(state)
        if self._enabled.get("radar") and self.windows["radar"].isVisible():
            self.radar_widget.set_state(state)
        if self._enabled.get("pit_lane") and self.windows["pit_lane"].isVisible():
            self.pit_lane_widget.set_state(state)
        if self._enabled.get("delta_bar") and self.windows["delta_bar"].isVisible():
            self.delta_widget.set_state(state)
        if self._enabled.get("track_map") and self.windows["track_map"].isVisible():
            pts = self._get_track_points(state.track_name) if self._get_track_points is not None else None
            self.track_map_widget.set_state(state, track_points=pts)
        if self._enabled.get("apex_ai") and self.windows["apex_ai"].isVisible():
            live = self._get_apex_live() if self._get_apex_live is not None else None
            pts = (
                self._get_track_points(state.track_name)
                if (self._get_track_points is not None and self.apex_ai_widget.needs_track_points())
                else None
            )
            self.apex_ai_widget.set_live_data(state, live, track_points=pts)
            win = self.windows["apex_ai"]
            if win._drag_offset is None:
                scale = float(self._config.get("scale", 1.0))
                target_w, target_h = self._compute_target_size("apex_ai", self._config["apex_ai"], scale)
                if abs(win.height() - target_h) >= 4:
                    win.content.setMinimumSize(0, 0)
                    win.resize(target_w, target_h)

    def _tick_slow(self) -> None:
        state = self._get_state()
        self._sync_visibility(state)
        if self._enabled.get("standings") and self.windows["standings"].isVisible():
            self.standings_widget.set_state(state)
        if self._enabled.get("relative") and self.windows["relative"].isVisible():
            self.relative_widget.set_state(state)
        if self._enabled.get("gap_rivals") and self.windows["gap_rivals"].isVisible():
            self.gap_rivals_widget.set_state(state)
        if self._enabled.get("mini_fuel") and self.windows["mini_fuel"].isVisible():
            self.mini_fuel_widget.set_state(state)

    def close_all(self) -> None:
        self._fast_timer.stop()
        self._slow_timer.stop()
        for win in self.windows.values():
            win.close()
