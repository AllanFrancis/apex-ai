from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import threading
from typing import Any

from src.telemetry.game import IRACING
from src.telemetry.session_store import game_folder, slugify, split_track_name, track_slug
from src.telemetry.state import RaceState
from src.version import get_user_data_dir


@dataclass(frozen=True, slots=True)
class TrackMapData:
    track_name: str
    track_slug: str
    points: list[tuple[float, float]]  # 200 pontos normalizados em [0..1] x [0..1], y crescendo para baixo
    is_preset: bool = False


# overlays/mapa-mesma-orientacao: o unico valor que decide a orientacao do mapa gravado nas telas do Python
# e no HTML do OBS. Falso: o ponto guardado ja esta em coordenada de tela (y para baixo) e e desenhado como
# esta. O React repete o valor em `frontend/src/config/mapOrientation.ts`; um teste cobra os dois iguais.
MAP_FLIP_Y: bool = False

# telemetria/mapa-da-pista: arquivo de mapa sem esta marca foi gravado antes da emenda corrigida
MAP_FILE_VERSION = 2


def map_y(y: float, lo: float = 0.0, hi: float = 1.0, flip: bool | None = None) -> float:
    """Y de desenho de um ponto do mapa dentro da faixa [lo, hi] (a caixa do tracado ou 0..1)."""
    return lo + hi - y if (MAP_FLIP_Y if flip is None else flip) else y


def _preset_points(control: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """telemetria/mapa-em-coordenada-de-tela: o desenho pronto foi escrito com y para cima; aqui ele vira
    ponto guardado, de modo que `map_y` o devolva sempre com o lado de cima em cima."""
    return [(x, round(map_y(1.0 - y), 4)) for x, y in _catmull_rom_resample(control, target_n=200)]


@dataclass(frozen=True, slots=True)
class PitExitProjection:
    exit_lap_dist_pct: float
    projected_position: int
    gap_ahead_sec: float | None
    gap_behind_sec: float | None
    traffic_status: str  # "AR LIMPO" | "TRÁFEGO"
    pit_loss_sec: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "exit_lap_dist_pct": round(self.exit_lap_dist_pct, 4),
            "projected_position": self.projected_position,
            "gap_ahead_sec": round(self.gap_ahead_sec, 2) if self.gap_ahead_sec is not None else None,
            "gap_behind_sec": round(self.gap_behind_sec, 2) if self.gap_behind_sec is not None else None,
            "traffic_status": self.traffic_status,
            "pit_loss_sec": round(self.pit_loss_sec, 1),
        }


def _catmull_rom_resample(control: list[tuple[float, float]], target_n: int = 200) -> list[tuple[float, float]]:
    """Interpola e reamostra uma curva fechada em target_n pontos equidistantes normalizados."""
    n = len(control)
    if n < 3:
        return list(control)

    dense: list[tuple[float, float]] = []
    segs = 18
    for i in range(n):
        p0 = control[(i - 1) % n]
        p1 = control[i]
        p2 = control[(i + 1) % n]
        p3 = control[(i + 2) % n]
        for s in range(segs):
            t = s / float(segs)
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2.0 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2.0 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
            )
            dense.append((x, y))

    resampled = _resample_closed_polyline(dense, target_n=target_n)
    return _normalize_points(resampled)


def _resample_closed_polyline(raw_pts: list[tuple[float, float]], target_n: int = 200) -> list[tuple[float, float]]:
    if len(raw_pts) < 2:
        return list(raw_pts)
    closed = list(raw_pts) + [raw_pts[0]]
    cum: list[float] = [0.0]
    for i in range(1, len(closed)):
        dx = closed[i][0] - closed[i - 1][0]
        dy = closed[i][1] - closed[i - 1][1]
        cum.append(cum[-1] + math.hypot(dx, dy))
    total = cum[-1]
    if total <= 1e-6:
        return list(raw_pts[:target_n])

    out: list[tuple[float, float]] = []
    seg_idx = 0
    for k in range(target_n):
        dist = (k / float(target_n)) * total
        while seg_idx + 1 < len(cum) - 1 and cum[seg_idx + 1] < dist:
            seg_idx += 1
        d0, d1 = cum[seg_idx], cum[seg_idx + 1]
        frac = (dist - d0) / max(1e-9, d1 - d0)
        x = closed[seg_idx][0] + frac * (closed[seg_idx + 1][0] - closed[seg_idx][0])
        y = closed[seg_idx][1] + frac * (closed[seg_idx + 1][1] - closed[seg_idx][1])
        out.append((x, y))
    return out


def _normalize_points(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not pts:
        return []
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span = max(max_x - min_x, max_y - min_y, 1e-6)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5
    out: list[tuple[float, float]] = []
    for x, y in pts:
        nx = 0.5 + ((x - cx) / span) * 0.88
        ny = 0.5 + ((y - cy) / span) * 0.88
        out.append((round(nx, 4), round(ny, 4)))
    return out


def _close_recording(raw_pts: list[tuple[float, float]], missing_pct: float = 0.0) -> list[tuple[float, float]]:
    """telemetria/mapa-emenda-sem-degrau: distribui a deriva por igual da primeira a ultima amostra, na ordem
    em que foram gravadas. O fim deveria estar `missing_pct` da volta antes do comeco, em linha reta."""
    n = len(raw_pts)
    if n < 3:
        return list(raw_pts)
    sx, sy = raw_pts[0]
    ex, ey = raw_pts[-1]
    missing = max(0.0, min(0.05, float(missing_pct)))
    if missing > 0.0:
        length = sum(math.hypot(raw_pts[i][0] - raw_pts[i - 1][0], raw_pts[i][1] - raw_pts[i - 1][1]) for i in range(1, n))
        ahead = raw_pts[min(5, n - 1)]
        span = math.hypot(ahead[0] - sx, ahead[1] - sy)
        if span > 1e-6:
            gap = length * missing / (1.0 - missing)
            sx -= (ahead[0] - raw_pts[0][0]) / span * gap
            sy -= (ahead[1] - raw_pts[0][1]) / span * gap
    drift_x = ex - sx
    drift_y = ey - sy
    denom = float(n - 1)
    return [(x - drift_x * (i / denom), y - drift_y * (i / denom)) for i, (x, y) in enumerate(raw_pts)]


def _close_and_normalize(
    raw_pts: list[tuple[float, float]],
    target_n: int = 200,
    *,
    missing_pct: float = 0.0,
    start_at: int = 0,
) -> list[tuple[float, float]]:
    """Fecha o contorno na ordem da gravacao, gira para comecar em `start_at` e reamostra em target_n pontos."""
    if len(raw_pts) < 12:
        return []
    closed = _close_recording(raw_pts, missing_pct)
    ordered = closed[start_at:] + closed[:start_at]
    return _normalize_points(_resample_closed_polyline(ordered, target_n=target_n))


def build_interlagos_preset() -> list[tuple[float, float]]:
    """Tracado vetorial estilizado de Interlagos (200 pontos) para mock e preview."""
    ctrl = [
        (0.28, 0.80),  # Reta dos boxes / Largada
        (0.16, 0.72),  # S do Senna entrada
        (0.11, 0.58),  # S do Senna miolo
        (0.18, 0.50),  # Curva do Sol
        (0.18, 0.24),  # Reta Oposta
        (0.24, 0.14),  # Descida do Lago
        (0.45, 0.14),
        (0.56, 0.24),  # Ferradura
        (0.48, 0.36),  # Laranjinha
        (0.60, 0.44),  # Pinheirinho
        (0.52, 0.56),  # Bico de Pato
        (0.68, 0.64),  # Mergulho
        (0.84, 0.56),  # Juncao
        (0.89, 0.69),  # Subida dos boxes
        (0.76, 0.82),  # Cafe
        (0.50, 0.83),
    ]
    return _preset_points(ctrl)


def build_le_mans_preset() -> list[tuple[float, float]]:
    """Tracado estilizado de Le Mans (200 pontos), so para a previa do Le Mans Ultimate.

    Fica fora do catalogo: nele, o iRacing passaria a mostrar este desenho antes da primeira volta.
    """
    ctrl = [
        (0.30, 0.16),  # Reta dos boxes
        (0.20, 0.14),  # Dunlop
        (0.12, 0.20),  # Esses
        (0.14, 0.30),  # Tertre Rouge
        (0.24, 0.44),  # Hunaudieres, 1a chicane
        (0.40, 0.60),  # 2a chicane
        (0.58, 0.78),
        (0.72, 0.88),  # Mulsanne
        (0.80, 0.82),
        (0.82, 0.64),  # Indianapolis
        (0.88, 0.54),  # Arnage
        (0.78, 0.46),
        (0.62, 0.36),  # Curvas Porsche
        (0.48, 0.24),
        (0.40, 0.18),  # Ford
    ]
    return _preset_points(ctrl)


_INTERLAGOS_PRESET: list[tuple[float, float]] = build_interlagos_preset()


def _build_preset_catalog() -> tuple[tuple[tuple[str, ...], list[tuple[float, float]]], ...]:
    """Tracados vetoriais estilizados (200 pontos, substituidos automaticamente apos 1 volta real completa)."""
    def _cr(ctrl: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return _preset_points(ctrl)

    return (
        (("interlagos", "jose carlos pace", "jose_carlos_pace"), _INTERLAGOS_PRESET),
        (("sebring",), _cr([(0.16, 0.80), (0.36, 0.80), (0.58, 0.78), (0.78, 0.78), (0.86, 0.68), (0.82, 0.56), (0.64, 0.52), (0.56, 0.40), (0.72, 0.34), (0.86, 0.24), (0.76, 0.14), (0.52, 0.18), (0.32, 0.14), (0.16, 0.24), (0.20, 0.44), (0.12, 0.62)])),
        (("monza",), _cr([(0.20, 0.82), (0.58, 0.82), (0.84, 0.78), (0.88, 0.68), (0.80, 0.58), (0.66, 0.44), (0.56, 0.26), (0.40, 0.16), (0.24, 0.16), (0.16, 0.28), (0.26, 0.40), (0.20, 0.54), (0.12, 0.68)])),
        (("spa", "francorchamps"), _cr([(0.16, 0.78), (0.26, 0.74), (0.30, 0.60), (0.42, 0.36), (0.56, 0.16), (0.74, 0.14), (0.88, 0.24), (0.82, 0.38), (0.68, 0.44), (0.78, 0.58), (0.62, 0.70), (0.48, 0.60), (0.38, 0.72), (0.24, 0.84)])),
        (("daytona",), _cr([(0.18, 0.78), (0.56, 0.80), (0.84, 0.70), (0.88, 0.44), (0.76, 0.20), (0.50, 0.16), (0.24, 0.22), (0.14, 0.46), (0.22, 0.64), (0.34, 0.50), (0.50, 0.58), (0.62, 0.44), (0.46, 0.34), (0.30, 0.38)])),
        (("lime rock", "lime_rock"), _cr([(0.20, 0.78), (0.68, 0.78), (0.86, 0.68), (0.82, 0.48), (0.64, 0.42), (0.54, 0.24), (0.34, 0.18), (0.16, 0.30), (0.18, 0.52), (0.12, 0.68)])),
        (("okayama",), _cr([(0.22, 0.80), (0.64, 0.80), (0.84, 0.70), (0.78, 0.52), (0.60, 0.56), (0.52, 0.36), (0.68, 0.24), (0.56, 0.14), (0.34, 0.20), (0.20, 0.36), (0.30, 0.54), (0.14, 0.68)])),
        (("virginia", "vir"), _cr([(0.18, 0.78), (0.58, 0.78), (0.84, 0.70), (0.78, 0.52), (0.62, 0.46), (0.74, 0.30), (0.58, 0.16), (0.38, 0.22), (0.44, 0.40), (0.24, 0.38), (0.14, 0.54)])),
        (("laguna seca", "laguna_seca"), _cr([(0.18, 0.76), (0.48, 0.82), (0.76, 0.74), (0.86, 0.54), (0.74, 0.34), (0.58, 0.22), (0.44, 0.34), (0.32, 0.22), (0.18, 0.32), (0.22, 0.52), (0.12, 0.64)])),
        (("watkins glen", "watkins_glen"), _cr([(0.18, 0.78), (0.56, 0.82), (0.84, 0.70), (0.82, 0.44), (0.66, 0.20), (0.46, 0.16), (0.36, 0.36), (0.52, 0.48), (0.36, 0.62), (0.16, 0.52), (0.12, 0.68)])),
        (("suzuka",), _cr([(0.18, 0.78), (0.48, 0.78), (0.70, 0.68), (0.66, 0.48), (0.50, 0.44), (0.58, 0.26), (0.82, 0.20), (0.88, 0.36), (0.72, 0.50), (0.44, 0.60), (0.26, 0.34), (0.14, 0.48)])),
        (("road atlanta", "road_atlanta"), _cr([(0.16, 0.74), (0.52, 0.82), (0.84, 0.70), (0.80, 0.48), (0.60, 0.44), (0.52, 0.24), (0.30, 0.16), (0.16, 0.28), (0.26, 0.46), (0.12, 0.60)])),
        (("silverstone",), _cr([(0.18, 0.74), (0.46, 0.82), (0.76, 0.74), (0.88, 0.54), (0.76, 0.36), (0.62, 0.22), (0.42, 0.16), (0.24, 0.24), (0.14, 0.44), (0.28, 0.56), (0.14, 0.66)])),
        (("imola",), _cr([(0.14, 0.68), (0.36, 0.78), (0.66, 0.80), (0.86, 0.66), (0.82, 0.44), (0.64, 0.34), (0.48, 0.20), (0.28, 0.24), (0.18, 0.44)])),
        (("red bull ring", "red_bull_ring"), _cr([(0.16, 0.74), (0.56, 0.80), (0.84, 0.66), (0.74, 0.38), (0.58, 0.18), (0.32, 0.22), (0.40, 0.44), (0.20, 0.52)])),
        (("nurburgring", "nordschleife"), _cr([(0.16, 0.76), (0.46, 0.82), (0.78, 0.76), (0.88, 0.56), (0.74, 0.36), (0.82, 0.20), (0.56, 0.14), (0.34, 0.24), (0.20, 0.42), (0.32, 0.58), (0.14, 0.64)])),
        (("tsukuba",), _cr([(0.20, 0.74), (0.68, 0.76), (0.84, 0.58), (0.72, 0.30), (0.48, 0.22), (0.24, 0.34), (0.34, 0.54), (0.14, 0.58)])),
        (("summit point", "summit_point"), _cr([(0.18, 0.76), (0.66, 0.78), (0.84, 0.62), (0.76, 0.36), (0.52, 0.20), (0.26, 0.24), (0.16, 0.44), (0.30, 0.56), (0.14, 0.64)])),
        (("charlotte",), _cr([(0.20, 0.76), (0.74, 0.76), (0.88, 0.52), (0.74, 0.24), (0.26, 0.24), (0.12, 0.52)])),
    )


_PRESET_CATALOG = _build_preset_catalog()


def find_track_preset(track_name: str) -> list[tuple[float, float]] | None:
    base = split_track_name(track_name)[0]  # palavra do tracado nao pode casar com o nome de outra pista
    low = base.lower()
    slug = slugify(base)
    for keywords, pts in _PRESET_CATALOG:
        if any(k in low or slugify(k) in slug for k in keywords):
            return list(pts)
    return None


def compute_pit_exit_projection(
    state: RaceState,
    pit_loss_sec: float = 24.0,
) -> PitExitProjection | None:
    """Estima onde o carro voltaria na pista caso parasse agora (Pit Exit Ghost)."""
    if not state.connected or not state.is_on_track:
        return None
    if state.pit.in_pit_stall:
        return None
    ref_lap = state.timing.last_lap_time_sec or state.timing.best_lap_time_sec or 90.0
    if ref_lap <= 15.0:
        return None
    eff_loss = max(5.0, min(120.0, float(pit_loss_sec)))
    exit_pct = (state.timing.lap_dist_pct - (eff_loss / ref_lap)) % 1.0

    is_race = "race" in (state.session_type or "").lower()
    if is_race:
        player_lap_tot = float(max(0, state.timing.current_lap)) + max(0.0, state.timing.lap_dist_pct)
        on_track_rivals = [
            r for r in state.standings
            if not r.is_player and not r.is_towing and r.position > 0
        ]
        ahead_count = 0
        for r in on_track_rivals:
            # Ignora retardatarios (>= 0.75 volta atras) na contagem de posicao projetada
            if r.lap > 0 and r.lap_dist_pct >= 0.0 and state.timing.current_lap > 0:
                if (float(r.lap) + r.lap_dist_pct) - player_lap_tot <= -0.75:
                    continue
            if r.gap_to_player_sec is not None:
                if r.gap_to_player_sec >= -eff_loss:
                    ahead_count += 1
            elif state.player_position > 0 and r.position < state.player_position:
                ahead_count += 1
        proj_pos = ahead_count + 1 if (on_track_rivals or state.player_position > 0) else max(1, state.player_position or 1)
    else:
        proj_pos = max(1, state.player_position or 1)

    nearest_ahead: float | None = None
    nearest_behind: float | None = None
    for r in state.relative:
        if r.is_player or r.on_pit_road or r.is_towing or r.lap_dist_pct < 0:
            continue
        raw_diff = ((r.lap_dist_pct - exit_pct + 0.5) % 1.0) - 0.5
        gap_sec = raw_diff * ref_lap
        if gap_sec >= 0.0:
            if nearest_ahead is None or gap_sec < nearest_ahead:
                nearest_ahead = gap_sec
        else:
            behind_s = abs(gap_sec)
            if nearest_behind is None or behind_s < nearest_behind:
                nearest_behind = behind_s

    nearest_any = min(
        (g for g in (nearest_ahead, nearest_behind) if g is not None),
        default=99.0,
    )
    traffic = "AR LIMPO" if nearest_any >= 2.0 else "TRÁFEGO"
    return PitExitProjection(
        exit_lap_dist_pct=exit_pct,
        projected_position=proj_pos,
        gap_ahead_sec=nearest_ahead,
        gap_behind_sec=nearest_behind,
        traffic_status=traffic,
        pit_loss_sec=eff_loss,
    )


class TrackMapBuilder:
    """Constroi e armazena em cache o contorno 2D da pista usando VelocityX/Y + Yaw da SDK oficial."""

    def __init__(
        self, cache_dir: Path | None = None, default_pit_loss_sec: float = 24.0, game: str = IRACING
    ) -> None:
        self._root = cache_dir or (get_user_data_dir() / "cache" / "track_maps")
        self.cache_dir = game_folder(self._root, game)
        self._default_pit_loss_sec = max(5.0, float(default_pit_loss_sec))
        self._lock = threading.RLock()
        self._measured_pit_loss: dict[str, float] = {}
        self._maps_cache: dict[str, TrackMapData] = {}
        self._active_track_slug: str | None = None
        self._recording_pts: list[tuple[float, float]] = []
        self._recording_samples: list[tuple[float, float, float]] = []
        self._covered_pct: float = 0.0
        self._pos_x: float = 0.0
        self._pos_y: float = 0.0
        self._last_dist_pct: float | None = None
        self._last_ts: float | None = None
        self._recording_started: bool = False
        self._pit_entered_at: float | None = None
        self._pit_entry_dist_pct: float | None = None
        self._was_on_pit: bool = False

    def reset(self) -> None:
        with self._lock:
            self._recording_pts.clear()
            self._recording_samples.clear()
            self._covered_pct = 0.0
            self._pos_x = 0.0
            self._pos_y = 0.0
            self._last_dist_pct = None
            self._last_ts = None
            self._recording_started = False
            self._pit_entered_at = None
            self._pit_entry_dist_pct = None
            self._was_on_pit = False

    def set_game(self, game: str) -> None:
        """telemetria/historico-por-jogo: mapa e perda no box de um jogo nao valem na mesma pista do outro."""
        with self._lock:
            self.cache_dir = game_folder(self._root, game)
            self._maps_cache.clear()
            self._measured_pit_loss.clear()
            self._active_track_slug = None
            self.reset()

    def get_recording_progress(self) -> int:
        with self._lock:
            if not self._recording_started:
                return 0
            return max(0, min(99, int(round(self._covered_pct * 100.0))))

    def get_pit_loss_sec(self, track_name: str) -> float:
        slug = track_slug(track_name or "unknown")
        with self._lock:
            return self._measured_pit_loss.get(slug, self._default_pit_loss_sec)

    def get_map(self, track_name: str) -> TrackMapData | None:
        slug = track_slug(track_name or "unknown")
        with self._lock:
            if slug in self._maps_cache:
                return self._maps_cache[slug]

            data = self._load_saved_map(slug, track_name)
            if data is not None:
                self._maps_cache[slug] = data
                return data

            preset_pts = find_track_preset(track_name)
            if preset_pts is not None:
                return TrackMapData(
                    track_name=track_name or "Track",
                    track_slug=slug,
                    points=preset_pts,
                    is_preset=True,
                )
            return None

    def _load_saved_map(self, slug: str, track_name: str) -> TrackMapData | None:
        """Mapa gravado deste tracado ou, na falta dele, o da pista de quando o app nao lia o tracado."""
        base, layout = split_track_name(track_name)
        for file_slug in (slug, track_slug(base)) if layout else (slug,):
            try:
                raw = json.loads((self.cache_dir / f"{file_slug}.json").read_text(encoding="utf-8"))
                if file_slug != slug and "layout" in raw:
                    continue  # gravado ja sabendo o tracado: e de outro
                pts = [(float(p[0]), float(p[1])) for p in raw.get("points", []) if len(p) == 2]
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                continue
            if len(pts) >= 50 and all(math.isfinite(x) and math.isfinite(y) for x, y in pts):
                # O mapa antigo pode ser de outro tracado ou ter o degrau da emenda: vale como desenho pronto,
                # que a primeira volta substitui
                version = raw.get("version")
                current = isinstance(version, int) and not isinstance(version, bool) and version >= MAP_FILE_VERSION
                return TrackMapData(track_name=track_name, track_slug=slug, points=pts, is_preset=file_slug != slug or not current)
        return None

    def _save_map(self, data: TrackMapData) -> None:
        self._maps_cache[data.track_slug] = data
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            fpath = self.cache_dir / f"{data.track_slug}.json"
            tmp_path = fpath.with_suffix(".json.tmp")
            payload = {
                "track_name": data.track_name,
                "track_slug": data.track_slug,
                "layout": split_track_name(data.track_name)[1],
                "version": MAP_FILE_VERSION,
                "points": [[round(x, 4), round(y, 4)] for x, y in data.points],
            }
            tmp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_path, fpath)
        except Exception:
            pass

    def ingest_state(self, state: RaceState) -> TrackMapData | None:
        """Atualiza gravacao da volta limpa e medicao real de perda liquida no box."""
        if not state.connected or not state.track_name or state.track_name == "Unknown":
            return None

        slug = track_slug(state.track_name)
        with self._lock:
            if slug != self._active_track_slug:
                self._active_track_slug = slug
                self.reset()

            ts = float(state.timestamp_sec or 0.0)
            dist_pct = float(state.timing.lap_dist_pct or 0.0)
            if not math.isfinite(ts) or not math.isfinite(dist_pct):
                return self.get_map(state.track_name)

            # Mede perda liquida no box apenas quando entrou na pit road pela pista (nao spawn no stall)
            if not state.is_on_track:
                self._pit_entered_at = None
                self._pit_entry_dist_pct = None
            elif state.pit.on_pit_road and not self._was_on_pit and not state.pit.in_pit_stall:
                self._pit_entered_at = ts
                self._pit_entry_dist_pct = dist_pct
            elif not state.pit.on_pit_road and self._was_on_pit and self._pit_entered_at is not None:
                dur = ts - self._pit_entered_at
                ref_lap = state.timing.last_lap_time_sec or state.timing.best_lap_time_sec or 90.0
                if self._pit_entry_dist_pct is not None and ref_lap > 15.0:
                    covered = (dist_pct - self._pit_entry_dist_pct) % 1.0
                    est_track_time = covered * ref_lap if covered < 0.5 else 0.0
                    net_loss = dur - est_track_time
                else:
                    net_loss = dur
                if 10.0 <= net_loss <= 90.0:
                    self._measured_pit_loss[slug] = round(net_loss, 1)
                self._pit_entered_at = None
                self._pit_entry_dist_pct = None
            self._was_on_pit = state.pit.on_pit_road

            existing = self.get_map(state.track_name)
            if existing is not None and not existing.is_preset:
                return existing

            if state.source == "mock":
                return existing

            # Aborta gravacao parcial ao sair da pista, entrar no pit ou parar/resetar
            if not state.is_on_track or state.pit.on_pit_road:
                self._recording_pts.clear()
                self._recording_samples.clear()
                self._covered_pct = 0.0
                self._recording_started = False
                self._last_dist_pct = None
                self._last_ts = ts
                return existing

            if state.speed_kph < 10.0:
                self._last_ts = ts
                return existing

            vx = float(state.velocity_x or 0.0)
            vy = float(state.velocity_y or 0.0)
            yaw = float(state.yaw_rad or 0.0)
            if not (math.isfinite(vx) and math.isfinite(vy) and math.isfinite(yaw)):
                self._last_ts = ts
                return existing

            dt = 0.0 if self._last_ts is None else max(0.0, min(0.25, ts - self._last_ts))
            self._last_ts = ts

            # SDK iRacing: +Yaw anti-horario e +Y cartesiano para norte; tela Qt/Canvas tem +Y para baixo
            if dt > 0.0 and (abs(vx) > 0.1 or abs(vy) > 0.1):
                wx = vx * math.cos(yaw) - vy * math.sin(yaw)
                wy = -(vx * math.sin(yaw) + vy * math.cos(yaw))
                self._pos_x += wx * dt
                self._pos_y += wy * dt

            if not self._recording_started:
                self._recording_pts.clear()
                self._recording_samples.clear()
                self._covered_pct = 0.0
                self._pos_x = 0.0
                self._pos_y = 0.0
                self._recording_started = True
                self._recording_samples.append((dist_pct, 0.0, 0.0))
                self._recording_pts.append((0.0, 0.0))
                self._last_dist_pct = dist_pct
                return existing

            if self._last_dist_pct is not None:
                d_pct = (dist_pct - self._last_dist_pct) % 1.0
                if d_pct > 0.5:
                    # Salto para tras (reset de carro) -> reinicia gravacao
                    self._recording_pts.clear()
                    self._recording_samples.clear()
                    self._covered_pct = 0.0
                    self._pos_x = 0.0
                    self._pos_y = 0.0
                    self._recording_samples.append((dist_pct, 0.0, 0.0))
                    self._recording_pts.append((0.0, 0.0))
                    self._last_dist_pct = dist_pct
                    return existing
                if 0.0 < d_pct <= 0.15:
                    self._covered_pct += d_pct

            if not self._recording_pts or math.hypot(
                self._pos_x - self._recording_pts[-1][0],
                self._pos_y - self._recording_pts[-1][1],
            ) >= 4.0:
                self._recording_pts.append((self._pos_x, self._pos_y))
                self._recording_samples.append((dist_pct, self._pos_x, self._pos_y))

            if self._covered_pct >= 0.985 and len(self._recording_samples) >= 40:
                sf_idx = min(
                    range(len(self._recording_samples)),
                    key=lambda i: min(self._recording_samples[i][0], 1.0 - self._recording_samples[i][0]),
                )
                # telemetria/mapa-emenda-sem-degrau: fecha na ordem da gravacao e so depois gira para a linha
                norm_pts = _close_and_normalize(
                    [(x, y) for _d, x, y in self._recording_samples],
                    target_n=200,
                    missing_pct=1.0 - self._covered_pct,
                    start_at=sf_idx,
                )
                if len(norm_pts) == 200:
                    saved = TrackMapData(
                        track_name=state.track_name,
                        track_slug=slug,
                        points=norm_pts,
                        is_preset=False,
                    )
                    self._save_map(saved)
                    self._recording_pts.clear()
                    self._recording_samples.clear()
                    self._covered_pct = 0.0
                    self._recording_started = False
                    self._last_dist_pct = dist_pct
                    return saved

            self._last_dist_pct = dist_pct
            return existing
