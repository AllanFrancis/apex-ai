import React, { useEffect, useRef } from 'react';
import { mapY } from '../config/mapOrientation';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { FastTelemetry, PitExitProjection, RivalRow, ThemeMode } from '../types/telemetry';

export interface TrackMapPalette {
  trackOuter?: string;
  trackInner?: string;
  startFinish?: string;
  player?: string;
  playerStroke?: string;
  pitGhost?: string;
  pitGhostText?: string;
  mutedText?: string;
  rivalDefault?: string;
}

function contrastText(hex: string): string {
  const c = hex.replace('#', '');
  if (c.length !== 6) return '#090b0f';
  const r = parseInt(c.slice(0, 2), 16);
  const g = parseInt(c.slice(2, 4), 16);
  const b = parseInt(c.slice(4, 6), 16);
  return 0.299 * r + 0.587 * g + 0.114 * b > 135 ? '#090b0f' : '#f8fafc';
}

/** interface/letra-minima-11px: o menor texto do mapa (número do carro e etiqueta da saída do box), em rem. */
const MAP_LABEL_REM = 0.6875;

/** interface/texto-segue-escala-de-fonte: a escala que o app grava no `:root`; o canvas não herda rem sozinho. */
function rootFontScale(): number {
  const scale = parseFloat(document.documentElement.style.getPropertyValue('--font-scale'));
  return Number.isFinite(scale) && scale > 0 ? scale : 1;
}

function canvasFont(weight: string, rem: number, scale: number): string {
  return `${weight} ${rem * 16 * scale}px "Google Sans", sans-serif`;
}

function modDelta(target: number, current: number): number {
  let d = (target - current) % 1;
  if (d > 0.5) d -= 1;
  if (d < -0.5) d += 1;
  return d;
}

export const TrackMapCanvas: React.FC<{
  points: Array<[number, number]> | null;
  rivals: RivalRow[];
  pitExit: PitExitProjection | null;
  height?: number;
  className?: string;
  theme?: ThemeMode;
  palette?: TrackMapPalette;
  showCarNumbers?: boolean;
  subscribeFast?: (cb: FastSubscriber) => () => void;
  recordingProgress?: number;
}> = ({
  points,
  rivals,
  pitExit,
  height,
  className = '',
  theme = 'dark',
  palette,
  showCarNumbers = false,
  subscribeFast,
  recordingProgress = 0,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const propsRef = useRef({ points, rivals, pitExit, height, theme, palette, showCarNumbers, recordingProgress });
  const carPosRef = useRef<Map<number, { cur: number; target: number }>>(new Map());
  const pitGhostPosRef = useRef<{ cur: number; target: number } | null>(null);

  propsRef.current = { points, rivals, pitExit, height, theme, palette, showCarNumbers, recordingProgress };

  // Synchronize pit exit ghost target whenever pitExit prop updates (5 Hz fallback)
  useEffect(() => {
    if (pitExit && typeof pitExit.exit_lap_dist_pct === 'number' && Number.isFinite(pitExit.exit_lap_dist_pct)) {
      const pct = ((pitExit.exit_lap_dist_pct % 1) + 1) % 1;
      if (!pitGhostPosRef.current) {
        pitGhostPosRef.current = { cur: pct, target: pct };
      } else {
        pitGhostPosRef.current.target = pct;
      }
    } else {
      pitGhostPosRef.current = null;
    }
  }, [pitExit]);

  // Synchronize latest target positions whenever rivals prop changes
  useEffect(() => {
    const map = carPosRef.current;
    const seen = new Set<number>();
    rivals.forEach((r, idx) => {
      const id = r.car_idx ?? idx;
      seen.add(id);
      const pct = ((r.dist_pct % 1) + 1) % 1;
      const entry = map.get(id);
      if (!entry) {
        map.set(id, { cur: pct, target: pct });
      } else {
        entry.target = pct;
      }
    });
    for (const k of Array.from(map.keys())) {
      if (!seen.has(k)) map.delete(k);
    }
  }, [rivals]);

  // 30 Hz fast position updates from WebSocket
  useEffect(() => {
    if (!subscribeFast) return;
    return subscribeFast((f: FastTelemetry) => {
      if (typeof f.pit_exit_pct === 'number' && Number.isFinite(f.pit_exit_pct)) {
        const gPct = ((f.pit_exit_pct % 1) + 1) % 1;
        if (!pitGhostPosRef.current) {
          pitGhostPosRef.current = { cur: gPct, target: gPct };
        } else {
          pitGhostPosRef.current.target = gPct;
        }
      }
      const cars = f.track_cars;
      if (!cars || !cars.length) return;
      const map = carPosRef.current;
      for (const [carIdx, rawPct] of cars) {
        if (!Number.isFinite(rawPct) || rawPct < 0) continue;
        const pct = ((rawPct % 1) + 1) % 1;
        const entry = map.get(carIdx);
        if (!entry) {
          map.set(carIdx, { cur: pct, target: pct });
        } else {
          entry.target = pct;
        }
      }
    });
  }, [subscribeFast]);

  // 60 FPS interpolated Canvas render loop
  useEffect(() => {
    let rafId = 0;
    let lastTs = performance.now();

    const drawFrame = (ts: number) => {
      const dt = Math.min(0.1, Math.max(0.001, (ts - lastTs) / 1000));
      lastTs = ts;
      const smooth = 1 - Math.exp(-16 * dt);

      const {
        points: pts,
        rivals: rList,
        pitExit: pExit,
        height: hProp,
        theme: th,
        palette: pal,
        showCarNumbers: showNums,
        recordingProgress: recProg,
      } = propsRef.current;

      const isLight = th === 'light';
      const canvas = canvasRef.current;
      if (canvas) {
        const dpr = Math.min(2, window.devicePixelRatio || 1);
        const w = canvas.clientWidth || 300;
        const h = canvas.clientHeight || hProp || 210;
        const bw = Math.round(w * dpr);
        const bh = Math.round(h * dpr);
        if (canvas.width !== bw || canvas.height !== bh) {
          canvas.width = bw;
          canvas.height = bh;
        }
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          ctx.clearRect(0, 0, w, h);
          const fs = rootFontScale();

          if (!pts || pts.length < 6) {
            ctx.fillStyle = pal?.mutedText ?? (isLight ? '#64748b' : '#7d8ea3');
            ctx.font = canvasFont('600', 0.75, fs);
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            const msg = recProg > 0 ? `Mapeando traçado da pista... ${recProg}%` : 'Mapeando traçado da pista...';
            ctx.fillText(msg, w / 2, h / 2);
          } else {
            let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
            for (const [x, y] of pts) {
              if (x < minX) minX = x;
              if (x > maxX) maxX = x;
              if (y < minY) minY = y;
              if (y > maxY) maxY = y;
            }
            const pad = showNums ? 26 : 22;
            const spanX = Math.max(1e-4, maxX - minX);
            const spanY = Math.max(1e-4, maxY - minY);
            const scale = Math.min((w - pad * 2) / spanX, (h - pad * 2) / spanY);
            const offX = (w - spanX * scale) / 2;
            const offY = (h - spanY * scale) / 2;

            // Sub-segment linear interpolation for buttery 60 FPS dot motion
            const n = pts.length;
            const toXY = (pct: number): [number, number] => {
              const norm = (((pct % 1) + 1) % 1) * n;
              const i0 = Math.floor(norm) % n;
              const i1 = (i0 + 1) % n;
              const frac = norm - Math.floor(norm);
              const px = pts[i0][0] + (pts[i1][0] - pts[i0][0]) * frac;
              const py = pts[i0][1] + (pts[i1][1] - pts[i0][1]) * frac;
              return [offX + (px - minX) * scale, offY + (mapY(py, minY, maxY) - minY) * scale];
            };

            // Track ribbon
            ctx.beginPath();
            pts.forEach(([x, y], i) => {
              const sx = offX + (x - minX) * scale;
              const sy = offY + (mapY(y, minY, maxY) - minY) * scale;
              if (i === 0) ctx.moveTo(sx, sy);
              else ctx.lineTo(sx, sy);
            });
            ctx.closePath();
            ctx.lineJoin = 'round';
            ctx.lineCap = 'round';
            ctx.strokeStyle = pal?.trackOuter ?? (isLight ? 'rgba(15,23,42,0.14)' : 'rgba(255,255,255,0.14)');
            ctx.lineWidth = showNums ? 10 : 7.5;
            ctx.stroke();
            ctx.strokeStyle = pal?.trackInner ?? (isLight ? '#94a3b8' : '#475569');
            ctx.lineWidth = showNums ? 2.6 : 2.1;
            ctx.stroke();

            // Start/Finish perpendicular tick
            const [sf0x, sf0y] = toXY(0);
            const [sf1x, sf1y] = toXY(1 / n);
            const dx = sf1x - sf0x;
            const dy = sf1y - sf0y;
            const dlen = Math.max(1e-4, Math.hypot(dx, dy));
            const nx = -dy / dlen;
            const ny = dx / dlen;
            ctx.strokeStyle = pal?.startFinish ?? (isLight ? '#0f172a' : '#f8fafc');
            ctx.lineWidth = 2.5;
            ctx.beginPath();
            ctx.moveTo(sf0x - nx * 7, sf0y - ny * 7);
            ctx.lineTo(sf0x + nx * 7, sf0y + ny * 7);
            ctx.stroke();

            // Pit exit projection ghost (60 FPS smooth interpolation)
            if (pExit && typeof pExit.exit_lap_dist_pct === 'number') {
              const gEntry = pitGhostPosRef.current;
              let ghostPct = pExit.exit_lap_dist_pct;
              if (gEntry) {
                const gDelta = modDelta(gEntry.target, gEntry.cur);
                if (Math.abs(gDelta) > 0.25) {
                  gEntry.cur = gEntry.target;
                } else {
                  gEntry.cur = (((gEntry.cur + gDelta * smooth) % 1) + 1) % 1;
                }
                ghostPct = gEntry.cur;
              }
              const [gx, gy] = toXY(ghostPct);
              const ghostStroke = pal?.pitGhost ?? (isLight ? '#0284c7' : '#38bdf8');
              ctx.save();
              ctx.strokeStyle = ghostStroke;
              ctx.fillStyle = isLight ? 'rgba(2,132,199,0.2)' : 'rgba(56,189,248,0.22)';
              ctx.lineWidth = 2;
              ctx.setLineDash([3, 2]);
              ctx.beginPath();
              ctx.arc(gx, gy, 8.5 * fs, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();
              ctx.setLineDash([]);
              ctx.fillStyle = pal?.pitGhostText ?? (isLight ? '#0369a1' : '#bae6fd');
              ctx.font = canvasFont('bold', MAP_LABEL_REM, fs);
              ctx.textAlign = 'center';
              ctx.textBaseline = 'bottom';
              ctx.fillText(pExit.projected_position ? `P${pExit.projected_position}` : 'PIT', gx, gy - 10 * fs);
              ctx.restore();
            }

            // Advance smooth positions
            const posMap = carPosRef.current;
            for (const entry of posMap.values()) {
              const delta = modDelta(entry.target, entry.cur);
              if (Math.abs(delta) > 0.25) {
                entry.cur = entry.target;
              } else {
                entry.cur = (((entry.cur + delta * smooth) % 1) + 1) % 1;
              }
            }

            // Draw rivals colored by class with position number
            rList.forEach((r, idx) => {
              if (r.is_player) return;
              const entry = posMap.get(r.car_idx ?? idx);
              const pct = entry ? entry.cur : r.dist_pct;
              const [rx, ry] = toXY(pct);
              const fill = r.in_pit
                ? '#64748b'
                : r.class_color || pal?.rivalDefault || (isLight ? '#475569' : '#e2e8f0');
              ctx.save();
              if (r.in_pit) ctx.globalAlpha = 0.65;
              ctx.fillStyle = fill;
              ctx.beginPath();
              ctx.arc(rx, ry, (showNums ? 10.5 : 4.5) * fs, 0, Math.PI * 2);
              ctx.fill();
              if (showNums) {
                ctx.strokeStyle = pal?.playerStroke ?? (isLight ? '#ffffff' : '#090b0f');
                ctx.lineWidth = 1.25;
                ctx.stroke();
                ctx.fillStyle = contrastText(fill);
                ctx.font = canvasFont('bold', MAP_LABEL_REM, fs);
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(String(r.class_pos || r.pos || r.num || ''), rx, ry + 0.5);
              }
              ctx.restore();
            });

            // Draw player car on top with luminous halo
            const meIdx = rList.findIndex((r) => r.is_player);
            if (meIdx >= 0) {
              const me = rList[meIdx];
              const entry = posMap.get(me.car_idx ?? meIdx);
              const pct = entry ? entry.cur : me.dist_pct;
              const [mx, my] = toXY(pct);
              const pFill = pal?.player ?? '#f59e0b';
              ctx.fillStyle = 'rgba(245, 158, 11, 0.28)';
              ctx.beginPath();
              ctx.arc(mx, my, showNums ? 15 : 10.5, 0, Math.PI * 2);
              ctx.fill();

              ctx.fillStyle = pFill;
              ctx.strokeStyle = pal?.playerStroke ?? (isLight ? '#ffffff' : '#090c10');
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.arc(mx, my, (showNums ? 12 : 6.4) * fs, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();
              if (showNums) {
                ctx.fillStyle = contrastText(pFill);
                ctx.font = canvasFont('bold', MAP_LABEL_REM, fs);
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(String(me.class_pos || me.pos || me.num || ''), mx, my + 0.5);
              }
            }
          }
        }
      }
      rafId = window.requestAnimationFrame(drawFrame);
    };

    rafId = window.requestAnimationFrame(drawFrame);
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  return (
    <canvas
      ref={canvasRef}
      style={height ? { height } : undefined}
      className={`w-full block ${height ? '' : 'h-full'} ${className}`}
    />
  );
};
