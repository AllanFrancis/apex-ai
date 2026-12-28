import React, { useEffect, useRef } from 'react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { FastTelemetry, ThemeMode } from '../types/telemetry';

export const InputsCanvas: React.FC<{
  subscribeFast: (cb: FastSubscriber) => () => void;
  theme?: ThemeMode;
}> = ({ subscribeFast, theme = 'dark' }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const speedRef = useRef<HTMLSpanElement | null>(null);
  const gearRef = useRef<HTMLSpanElement | null>(null);
  const rpmRef = useRef<HTMLSpanElement | null>(null);
  const historyRef = useRef<Array<{ t: number; b: number; c: number; abs: boolean }>>([]);
  const themeRef = useRef<ThemeMode>(theme);

  useEffect(() => {
    themeRef.current = theme;
  }, [theme]);

  useEffect(() => {
    const draw = (f: FastTelemetry) => {
      const isLight = themeRef.current === 'light';
      if (speedRef.current) speedRef.current.textContent = String(Math.round(f.speed_kph));
      if (gearRef.current) gearRef.current.textContent = f.gear < 0 ? 'R' : f.gear === 0 ? 'N' : String(f.gear);
      if (rpmRef.current) rpmRef.current.textContent = `${Math.round(f.rpm)} RPM`;

      const hist = historyRef.current;
      hist.push({ t: f.throttle, b: f.brake, c: f.clutch, abs: f.abs_active });
      if (hist.length > 130) hist.shift();

      const canvas = canvasRef.current;
      if (!canvas) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = canvas.clientWidth || 260;
      const h = canvas.clientHeight || 86;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      // Barra LED de RPM
      const leds = 14;
      const gap = 3;
      const ledW = (w - gap * (leds - 1)) / leds;
      const redline = Math.max(1000, f.rpm_redline || 8200);
      const shift = Math.max(800, f.rpm_shift || redline * 0.92);
      const frac = Math.max(0, Math.min(1, (f.rpm - redline * 0.45) / (redline * 0.55)));
      const lit = Math.round(frac * leds);
      for (let i = 0; i < leds; i++) {
        const x = i * (ledW + gap);
        let col = isLight ? 'rgba(15,23,42,0.09)' : 'rgba(255,255,255,0.08)';
        if (i < lit) {
          if (f.rpm >= shift && i >= leds - 3) col = '#ef4444';
          else if (i < 6) col = isLight ? '#16a34a' : '#2fd675';
          else if (i < 10) col = isLight ? '#d97706' : '#f5b82e';
          else col = '#ef4444';
        }
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.roundRect(x, 2, ledW, 5, 2);
        ctx.fill();
      }

      const top = 14;
      const bot = h - 4;
      const gh = bot - top;
      const barsW = 28;
      const plotW = w - barsW - 10;

      ctx.strokeStyle = isLight ? 'rgba(15,23,42,0.08)' : 'rgba(255,255,255,0.06)';
      ctx.lineWidth = 1;
      for (let p = 0; p <= 2; p++) {
        const y = top + (gh * p) / 2;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(plotW, y);
        ctx.stroke();
      }

      const drawTrace = (key: 't' | 'b', color: string, fillAlpha: string) => {
        if (hist.length < 2) return;
        ctx.beginPath();
        hist.forEach((pt, idx) => {
          const x = (idx / (130 - 1)) * plotW;
          const y = bot - Math.max(0, Math.min(1, pt[key])) * gh;
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.strokeStyle = color;
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.lineTo(((hist.length - 1) / (130 - 1)) * plotW, bot);
        ctx.lineTo(0, bot);
        ctx.closePath();
        ctx.fillStyle = fillAlpha;
        ctx.fill();
      };

      drawTrace('t', isLight ? '#16a34a' : '#2fd675', isLight ? 'rgba(22,163,74,0.12)' : 'rgba(47,214,117,0.10)');
      drawTrace(
        'b',
        f.abs_active ? (isLight ? '#d97706' : '#fbbf24') : '#e11d48',
        f.abs_active ? 'rgba(245,158,11,0.15)' : 'rgba(225,29,72,0.12)'
      );

      const bx0 = plotW + 10;
      const bw = 7;
      const drawBar = (idx: number, val: number, color: string) => {
        const x = bx0 + idx * (bw + 3);
        ctx.fillStyle = isLight ? 'rgba(15,23,42,0.08)' : 'rgba(255,255,255,0.07)';
        ctx.beginPath();
        ctx.roundRect(x, top, bw, gh, 2);
        ctx.fill();
        const fh = Math.max(0, Math.min(1, val)) * gh;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.roundRect(x, bot - fh, bw, fh, 2);
        ctx.fill();
      };
      drawBar(0, f.clutch, isLight ? '#0284c7' : '#38bdf8');
      drawBar(1, f.brake, f.abs_active ? '#d97706' : '#e11d48');
      drawBar(2, f.throttle, isLight ? '#16a34a' : '#2fd675');
    };

    return subscribeFast(draw);
  }, [subscribeFast]);

  return (
    <div className="flex-1 min-h-0 flex flex-col gap-1 2xl:gap-1.5">
      <div className="flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2">
          <span
            ref={gearRef}
            className="text-xl 2xl:text-[2rem] leading-none font-bold text-app-primary tabular w-8 h-8 2xl:w-11 2xl:h-11 inline-flex items-center justify-center panel-inset"
          >
            N
          </span>
          <div className="flex items-baseline gap-1">
            <span ref={speedRef} className="text-xl 2xl:text-[1.85rem] leading-none font-bold text-app-primary tabular">
              0
            </span>
            <span className="text-[0.65rem] 2xl:text-[0.7rem] text-app-muted font-medium">km/h</span>
          </div>
        </div>
        <span ref={rpmRef} className="text-[0.7rem] 2xl:text-sm font-semibold text-app-muted tabular">
          0 RPM
        </span>
      </div>
      <div className="relative flex-1 min-h-[60px] w-full">
        <canvas ref={canvasRef} className="absolute inset-0 w-full h-full block" />
      </div>
    </div>
  );
};
