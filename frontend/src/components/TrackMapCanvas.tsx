import React, { useEffect, useRef } from 'react';
import type { PitExitProjection, RivalRow } from '../types/telemetry';

export const TrackMapCanvas: React.FC<{
  points: Array<[number, number]> | null;
  rivals: RivalRow[];
  pitExit: PitExitProjection | null;
  height?: number;
}> = ({ points, rivals, pitExit, height = 210 }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = canvas.clientWidth || 300;
    const h = canvas.clientHeight || height;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    if (!points || points.length < 6) {
      ctx.fillStyle = '#64748b';
      ctx.font = '12px "Google Sans", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Mapeando traçado da pista...', w / 2, h / 2);
      return;
    }

    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const [x, y] of points) {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
    const pad = 20;
    const spanX = Math.max(1e-4, maxX - minX);
    const spanY = Math.max(1e-4, maxY - minY);
    const scale = Math.min((w - pad * 2) / spanX, (h - pad * 2) / spanY);
    const offX = (w - spanX * scale) / 2;
    const offY = (h - spanY * scale) / 2;

    const toXY = (pct: number): [number, number] => {
      const idx = Math.floor((((pct % 1) + 1) % 1) * points.length) % points.length;
      const [px, py] = points[idx];
      return [offX + (px - minX) * scale, h - (offY + (py - minY) * scale)];
    };

    // Tracado base
    ctx.beginPath();
    points.forEach(([x, y], i) => {
      const sx = offX + (x - minX) * scale;
      const sy = h - (offY + (y - minY) * scale);
      if (i === 0) ctx.moveTo(sx, sy);
      else ctx.lineTo(sx, sy);
    });
    ctx.closePath();
    ctx.strokeStyle = 'rgba(255,255,255,0.12)';
    ctx.lineWidth = 7;
    ctx.lineJoin = 'round';
    ctx.stroke();
    ctx.strokeStyle = '#334155';
    ctx.lineWidth = 2;
    ctx.stroke();

    // Linha de chegada
    const [sfX, sfY] = toXY(0);
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(sfX, sfY, 4, 0, Math.PI * 2);
    ctx.fill();

    // Pit Exit Ghost
    if (pitExit && typeof pitExit.exit_lap_dist_pct === 'number') {
      const [gx, gy] = toXY(pitExit.exit_lap_dist_pct);
      ctx.save();
      ctx.strokeStyle = '#38bdf8';
      ctx.fillStyle = 'rgba(56,189,248,0.22)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(gx, gy, 7.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#bae6fd';
      ctx.font = 'bold 9px "Google Sans", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(
        pitExit.projected_position ? `P${pitExit.projected_position}` : 'PIT',
        gx,
        gy - 11
      );
      ctx.restore();
    }

    // Carros rivais e jogador
    for (const r of rivals) {
      if (r.is_player) continue;
      const [rx, ry] = toXY(r.dist_pct);
      ctx.fillStyle = r.in_pit ? '#64748b' : r.class_color || '#94a3b8';
      ctx.beginPath();
      ctx.arc(rx, ry, 4.2, 0, Math.PI * 2);
      ctx.fill();
    }
    const me = rivals.find((r) => r.is_player);
    if (me) {
      const [mx, my] = toXY(me.dist_pct);
      ctx.fillStyle = '#f5b82e';
      ctx.strokeStyle = '#090c10';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(mx, my, 6.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  }, [points, rivals, pitExit, height]);

  return <canvas ref={canvasRef} style={{ height }} className="w-full block" />;
};
