import React, { useEffect, useRef } from 'react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { FastTelemetry, ThemeMode } from '../types/telemetry';

export const VoiceWaveCanvas: React.FC<{
  subscribeFast: (cb: FastSubscriber) => () => void;
  theme?: ThemeMode;
}> = ({ subscribeFast, theme = 'dark' }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const barsRef = useRef<number[]>(new Array(44).fill(0.06));
  const phaseRef = useRef(0);
  const themeRef = useRef<ThemeMode>(theme);

  useEffect(() => {
    themeRef.current = theme;
  }, [theme]);

  useEffect(() => {
    const draw = (f: FastTelemetry) => {
      const isLight = themeRef.current === 'light';
      const canvas = canvasRef.current;
      if (!canvas) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = canvas.clientWidth || 380;
      const h = canvas.clientHeight || 38;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      phaseRef.current += f.is_speaking ? 0.35 : 0.14;
      const bars = barsRef.current;
      const activeColor = f.is_speaking
        ? isLight
          ? '#0284c7'
          : '#38bdf8'
        : f.voice_status === 'ptt_recording' || f.voice_status === 'hearing'
        ? isLight
          ? '#059669'
          : '#2fd675'
        : f.voice_status === 'transcribing' || f.voice_status === 'processing'
        ? isLight
          ? '#d97706'
          : '#f5b82e'
        : isLight
        ? 'rgba(100,116,139,0.35)'
        : 'rgba(148,163,184,0.35)';

      const energy = f.is_speaking ? 0.55 : Math.min(1, Math.max(0.04, f.voice_rms * 14));
      const bw = 3;
      const gap = (w - bars.length * bw) / Math.max(1, bars.length - 1);
      const mid = h / 2;

      for (let i = 0; i < bars.length; i++) {
        const bell = Math.sin((i / (bars.length - 1)) * Math.PI);
        const wave = f.is_speaking
          ? 0.4 + 0.6 * Math.abs(Math.sin(phaseRef.current + i * 0.42))
          : 0.2 + 0.8 * Math.abs(Math.sin(phaseRef.current * 0.8 + i * 0.35));
        const target = Math.max(0.08, Math.min(1, energy * bell * wave * 1.45));
        bars[i] = bars[i] * 0.62 + target * 0.38;

        const bh = Math.max(3, bars[i] * (h - 6));
        ctx.fillStyle = activeColor;
        ctx.beginPath();
        ctx.roundRect(i * (bw + gap), mid - bh / 2, bw, bh, 2);
        ctx.fill();
      }
    };

    return subscribeFast(draw);
  }, [subscribeFast]);

  return <canvas ref={canvasRef} className="w-full h-[36px] block" />;
};
