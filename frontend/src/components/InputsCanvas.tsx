import React, { useEffect, useRef } from 'react';
import type { FastTelemetry } from '../types/telemetry';
import type { FastSubscriber } from '../hooks/useApexBridge';

export const InputsCanvas: React.FC<{
  subscribeFast: (cb: FastSubscriber) => () => void;
}> = ({ subscribeFast }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const speedRef = useRef<HTMLSpanElement | null>(null);
  const gearRef = useRef<HTMLSpanElement | null>(null);
  const rpmRef = useRef<HTMLSpanElement | null>(null);
  const historyRef = useRef<Array<{ t: number; b: number; c: number; abs: boolean }>>([]);

  useEffect(() => {
    const draw = (f: FastTelemetry) => {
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
      const h = canvas.clientHeight || 96;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      // 1) Barra LED de RPM no topo
      const leds = 14;
      const gap = 3;
      const ledW = (w - gap * (leds - 1)) / leds;
      const redline = Math.max(1000, f.rpm_redline || 8200);
      const shift = Math.max(800, f.rpm_shift || redline * 0.92);
      const frac = Math.max(0, Math.min(1, (f.rpm - redline * 0.45) / (redline * 0.55)));
      const lit = Math.round(frac * leds);
      for (let i = 0; i < leds; i++) {
        const x = i * (ledW + gap);
        let col = 'rgba(255,255,255,0.07)';
        if (i < lit) {
          if (f.rpm >= shift && i >= leds - 3) col = '#ef4444';
          else if (i < 6) col = '#2fd675';
          else if (i < 10) col = '#f5b82e';
          else col = '#ef4444';
        }
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.roundRect(x, 2, ledW, 5, 2);
        ctx.fill();
      }

      // 2) Area do grafico de pedais
      const top = 14;
      const bot = h - 4;
      const gh = bot - top;
      const barsW = 28;
      const plotW = w - barsW - 8;

      ctx.strokeStyle = 'rgba(255,255,255,0.05)';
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

      drawTrace('t', '#2fd675', 'rgba(47,214,117,0.10)');
      drawTrace('b', f.abs_active ? '#fbbf24' : '#ef4444', f.abs_active ? 'rgba(251,191,36,0.14)' : 'rgba(239,68,68,0.12)');

      // 3) Barras verticais instantaneas (C / B / T)
      const bx0 = plotW + 8;
      const bw = 7;
      const drawBar = (idx: number, val: number, color: string) => {
        const x = bx0 + idx * (bw + 3);
        ctx.fillStyle = 'rgba(255,255,255,0.06)';
        ctx.beginPath();
        ctx.roundRect(x, top, bw, gh, 2);
        ctx.fill();
        const fh = Math.max(0, Math.min(1, val)) * gh;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.roundRect(x, bot - fh, bw, fh, 2);
        ctx.fill();
      };
      drawBar(0, f.clutch, '#38bdf8');
      drawBar(1, f.brake, f.abs_active ? '#fbbf24' : '#ef4444');
      drawBar(2, f.throttle, '#2fd675');
    };

    return subscribeFast(draw);
  }, [subscribeFast]);

  return (
    <div className="space-y-2">
      <div className="flex items-end justify-between">
        <div className="flex items-baseline gap-2.5">
          <span
            ref={gearRef}
            className="text-[28px] leading-none font-bold text-white tabular w-7 text-center bg-white/[0.04] border border-white/[0.08] rounded-lg py-1"
          >
            N
          </span>
          <div className="flex items-baseline gap-1">
            <span ref={speedRef} className="text-[24px] leading-none font-bold text-slate-100 tabular">
              0
            </span>
            <span className="text-[10.5px] text-slate-500 font-medium">km/h</span>
          </div>
        </div>
        <span ref={rpmRef} className="text-[11px] font-medium text-slate-400 tabular">
          0 RPM
        </span>
      </div>
      <canvas ref={canvasRef} className="w-full h-[86px] block" />
    </div>
  );
};
