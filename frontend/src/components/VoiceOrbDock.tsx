import React, { useEffect, useRef, useState } from 'react';
import {
  ChevronUp,
  Download,
  Loader2,
  Mic,
  MicOff,
  Volume1,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { ApexState, FastTelemetry, ThemeMode, VoiceOption } from '../types/telemetry';
import { gameName } from '../config/format';
import { heldSliderValue } from '../config/uiGuards';
import {
  VOICE_PHASE_LABELS,
  VOICE_PHASE_TONES,
  VOICE_TONE_STYLES,
  voiceCaption,
  voicePhaseOf,
} from '../config/voiceState';

const SLIDER_SETTLE_MS = 400;

/**
 * Slider cujo valor também muda fora da tela: mostra o valor local enquanto há arrasto, espera ou envio
 * pendente (senão o polegar volta a cada resposta do app) e só então volta a seguir o valor do app.
 */
export function useHeldSlider(
  serverValue: number,
  send: (value: number) => Promise<unknown> | void,
  delayMs = 150
) {
  const [local, setLocal] = useState<number>(serverValue);
  const [held, setHeld] = useState(false);
  const sendRef = useRef(send);
  sendRef.current = send;
  const draggingRef = useRef(false);
  const inFlightRef = useRef(0);
  const waitingRef = useRef<{ timer: number; value: number } | null>(null);
  const settleRef = useRef<number | null>(null);

  useEffect(() => {
    setLocal((prev) => heldSliderValue(prev, serverValue, held));
  }, [serverValue, held]);

  const releaseIfIdle = () => {
    if (settleRef.current !== null) window.clearTimeout(settleRef.current);
    settleRef.current = null;
    if (draggingRef.current || inFlightRef.current > 0 || waitingRef.current) return;
    // O estado do app chega pelo WebSocket um pouco depois da resposta do envio
    settleRef.current = window.setTimeout(() => {
      settleRef.current = null;
      setHeld(false);
    }, SLIDER_SETTLE_MS);
  };

  const flush = async (value: number) => {
    waitingRef.current = null;
    inFlightRef.current += 1;
    try {
      await sendRef.current(value);
    } catch {
      // Falhou: ao soltar, o slider volta ao valor que o app realmente tem
    } finally {
      inFlightRef.current -= 1;
      releaseIfIdle();
    }
  };

  const change = (value: number) => {
    setLocal(value);
    setHeld(true);
    if (settleRef.current !== null) window.clearTimeout(settleRef.current);
    settleRef.current = null;
    if (waitingRef.current) window.clearTimeout(waitingRef.current.timer);
    waitingRef.current = { value, timer: window.setTimeout(() => void flush(value), delayMs) };
  };

  const dragStart = () => {
    draggingRef.current = true;
    setHeld(true);
    const end = () => {
      window.removeEventListener('pointerup', end);
      window.removeEventListener('pointercancel', end);
      draggingRef.current = false;
      releaseIfIdle();
    };
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
  };

  useEffect(
    () => () => {
      if (settleRef.current !== null) window.clearTimeout(settleRef.current);
      const waiting = waitingRef.current;
      if (waiting) {
        // Saiu da tela antes da espera acabar: o último valor escolhido ainda é enviado
        window.clearTimeout(waiting.timer);
        waitingRef.current = null;
        void Promise.resolve(sendRef.current(waiting.value)).catch(() => {});
      }
    },
    []
  );

  return { value: local, change, dragStart };
}

export const VoiceOrbDock: React.FC<{
  state: ApexState | null;
  theme: ThemeMode;
  subscribeFast: (cb: FastSubscriber) => () => void;
  onToggleMic: () => void;
  onSelectVoice: (voiceId: string) => Promise<unknown>;
  onVolumeChange: (pct: number) => Promise<unknown> | void;
  onOpenPitWall: () => void;
  voices: VoiceOption[];
  selectingVoiceId: string | null;
  voiceError: string;
}> = ({
  state,
  theme,
  subscribeFast,
  onToggleMic,
  onSelectVoice,
  onVolumeChange,
  onOpenPitWall,
  voices,
  selectingVoiceId,
  voiceError,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fastStateRef = useRef<FastTelemetry | null>(null);
  const themeRef = useRef<ThemeMode>(theme);
  const ecoRef = useRef<boolean>(Boolean(state?.performance?.economy_mode));
  const [menuOpen, setMenuOpen] = useState(false);
  const volume = useHeldSlider(state?.voice.volume ?? 100, onVolumeChange);
  const localVol = volume.value;
  const lastNonZeroVolRef = useRef<number>(85);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const menuButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    themeRef.current = theme;
  }, [theme]);

  useEffect(() => {
    ecoRef.current = Boolean(state?.performance?.economy_mode);
  }, [state?.performance?.economy_mode]);

  useEffect(() => {
    if (typeof state?.voice.volume === 'number' && state.voice.volume > 0) {
      lastNonZeroVolRef.current = state.voice.volume;
    }
  }, [state?.voice.volume]);

  useEffect(() => {
    if (!menuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    // interface/esc-fecha-menus: Esc fecha o menu e devolve o foco ao botão que o abriu
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      setMenuOpen(false);
      menuButtonRef.current?.focus();
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [menuOpen]);

  useEffect(() => {
    const unsub = subscribeFast((f) => {
      fastStateRef.current = f;
    });

    let rafId = 0;
    let phase = 0;
    let smoothLevel = 0;
    let lastDrawMs = 0;
    let stopped = false;

    const render = (now: number) => {
      if (stopped || document.hidden) {
        rafId = 0;
        return;
      }
      const fNow = fastStateRef.current;
      const isConnNow = Boolean(fNow?.connected);
      const isEcoNow = Boolean(fNow?.economy_mode ?? ecoRef.current);
      const minIntervalMs = isEcoNow ? 250 : !isConnNow ? 66 : 0;
      if (minIntervalMs > 0 && lastDrawMs > 0 && now - lastDrawMs < minIntervalMs) {
        rafId = window.requestAnimationFrame(render);
        return;
      }
      lastDrawMs = now;
      phase += isEcoNow ? 0.14 : !isConnNow ? 0.08 : 0.055;
      const canvas = canvasRef.current;
      if (canvas) {
        const dpr = Math.min(2, window.devicePixelRatio || 1);
        const w = 56;
        const h = 56;
        if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
          canvas.width = w * dpr;
          canvas.height = h * dpr;
        }
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          ctx.clearRect(0, 0, w, h);

          const f = fastStateRef.current;
          const isConnected = Boolean(f?.connected);
          const isSpeaking = isConnected && Boolean(f?.is_speaking);
          const isPtt = isConnected && f?.voice_status === 'ptt_recording';
          const isListening = isConnected && Boolean(f && f.voice_status !== 'disabled');
          const isLight = themeRef.current === 'light';

          const targetRms = !isConnected
            ? 0.04
            : isSpeaking
            ? Math.max(0.18, f?.output_rms ?? 0.22)
            : isPtt
            ? Math.max(0.24, (f?.voice_rms ?? 0) * 6.0)
            : isListening
            ? Math.min(1, (f?.voice_rms ?? 0) * 5.0)
            : 0;
          smoothLevel += (Math.min(1, targetRms) - smoothLevel) * 0.24;

          const cx = w / 2;
          const cy = h / 2;
          const breath = !isConnected
            ? Math.sin(phase * 0.65) * 1.1
            : Math.sin(phase * 0.85) * 0.85;
          const baseR = 16.0 + breath * 0.75 + smoothLevel * 4.8;

          const haloGrad = ctx.createRadialGradient(cx, cy, baseR * 0.35, cx, cy, baseR + 9.0);
          if (!isConnected) {
            haloGrad.addColorStop(0, isLight ? 'rgba(100, 116, 139, 0.26)' : 'rgba(148, 163, 184, 0.28)');
            haloGrad.addColorStop(1, 'rgba(148, 163, 184, 0)');
          } else if (isSpeaking) {
            haloGrad.addColorStop(0, 'rgba(56, 189, 248, 0.58)');
            haloGrad.addColorStop(0.55, 'rgba(99, 102, 241, 0.28)');
            haloGrad.addColorStop(1, 'rgba(56, 189, 248, 0)');
          } else if (isPtt || (isListening && smoothLevel > 0.08)) {
            haloGrad.addColorStop(0, 'rgba(16, 185, 129, 0.52)');
            haloGrad.addColorStop(0.55, 'rgba(45, 212, 191, 0.24)');
            haloGrad.addColorStop(1, 'rgba(16, 185, 129, 0)');
          } else if (isListening) {
            haloGrad.addColorStop(0, isLight ? 'rgba(5, 150, 105, 0.26)' : 'rgba(47, 214, 117, 0.26)');
            haloGrad.addColorStop(1, 'rgba(16, 185, 129, 0)');
          } else {
            haloGrad.addColorStop(0, isLight ? 'rgba(100, 116, 139, 0.20)' : 'rgba(148, 163, 184, 0.20)');
            haloGrad.addColorStop(1, 'rgba(148, 163, 184, 0)');
          }
          ctx.fillStyle = haloGrad;
          ctx.beginPath();
          ctx.arc(cx, cy, baseR + 9.0, 0, Math.PI * 2);
          ctx.fill();

          ctx.beginPath();
          const pts = 40;
          for (let i = 0; i <= pts; i++) {
            const ang = (i / pts) * Math.PI * 2;
            const amp = !isConnected ? 0.55 : smoothLevel;
            const wave = !isConnected
              ? Math.sin(ang * 3 + phase * 1.05) * amp + Math.cos(ang * 4 - phase * 0.7) * (amp * 0.45)
              : Math.sin(ang * 3 + phase * 1.9) * (smoothLevel * 2.8) +
                Math.cos(ang * 5 - phase * 1.3) * (smoothLevel * 1.2);
            const r = baseR + wave;
            const x = cx + Math.cos(ang) * r;
            const y = cy + Math.sin(ang) * r;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          ctx.closePath();

          const orbGrad = ctx.createRadialGradient(cx - 5, cy - 5, 2.5, cx, cy, baseR + 3);
          if (!isConnected) {
            orbGrad.addColorStop(0, isLight ? '#e2e8f0' : '#cbd5e1');
            orbGrad.addColorStop(0.55, isLight ? '#94a3b8' : '#64748b');
            orbGrad.addColorStop(1, isLight ? '#475569' : '#334155');
          } else if (isSpeaking) {
            orbGrad.addColorStop(0, '#e0f2fe');
            orbGrad.addColorStop(0.45, '#38bdf8');
            orbGrad.addColorStop(1, '#4f46e5');
          } else if (isPtt) {
            orbGrad.addColorStop(0, '#d1fae5');
            orbGrad.addColorStop(0.5, '#10b981');
            orbGrad.addColorStop(1, '#0d9488');
          } else if (isListening) {
            orbGrad.addColorStop(0, isLight ? '#6ee7b7' : '#a7f3d0');
            orbGrad.addColorStop(0.55, isLight ? '#059669' : '#10b981');
            orbGrad.addColorStop(1, isLight ? '#0284c7' : '#0369a1');
          } else {
            orbGrad.addColorStop(0, isLight ? '#cbd5e1' : '#64748b');
            orbGrad.addColorStop(1, isLight ? '#64748b' : '#1e293b');
          }
          ctx.fillStyle = orbGrad;
          ctx.fill();
        }
      }
      if (!stopped && !document.hidden) {
        rafId = window.requestAnimationFrame(render);
      } else {
        rafId = 0;
      }
    };

    const onVisibility = () => {
      if (document.hidden) {
        if (rafId) {
          window.cancelAnimationFrame(rafId);
          rafId = 0;
        }
      } else if (!stopped && !rafId) {
        lastDrawMs = 0;
        rafId = window.requestAnimationFrame(render);
      }
    };

    document.addEventListener('visibilitychange', onVisibility);
    if (!document.hidden) {
      rafId = window.requestAnimationFrame(render);
    }
    return () => {
      stopped = true;
      document.removeEventListener('visibilitychange', onVisibility);
      if (rafId) window.cancelAnimationFrame(rafId);
      unsub();
    };
  }, [subscribeFast]);

  const micOn = Boolean(state?.voice.enabled);
  // interface/fase-da-voz-em-toda-tela: rótulo e cor vêm do mapa único
  const phase = voicePhaseOf(state?.voice);
  const statusLabel = VOICE_PHASE_LABELS[phase];
  const statusStyle = { color: VOICE_TONE_STYLES[VOICE_PHASE_TONES[phase]].color };

  const activeVoiceId = state?.voice.active_voice_id || 'piper:pt_BR-faber-medium';
  const activeVoice = voices.find((v) => v.id === activeVoiceId);
  const shortVoiceLabel = activeVoice ? activeVoice.label.split('(')[0].trim() : 'Faber';

  const voiceCap = voiceCaption(state?.voice, state?.feed, Boolean(state?.session.connected), gameName(state));
  const captionIsError = Boolean(voiceError) || voiceCap.isError;
  const caption = voiceError ? voiceError : selectingVoiceId ? 'Preparando voz selecionada...' : voiceCap.text;
  const captionHeard = voiceError || selectingVoiceId ? null : voiceCap.heard;

  const handleSlider = (val: number) => {
    if (val > 0) lastNonZeroVolRef.current = val;
    volume.change(val);
  };

  const handleMuteToggle = () => {
    if (localVol > 0) {
      lastNonZeroVolRef.current = localVol;
      handleSlider(0);
    } else {
      handleSlider(Math.max(15, lastNonZeroVolRef.current || 80));
    }
  };

  return (
    <footer className="h-[72px] shrink-0 bg-app-chrome border-t border-app px-4 lg:px-5 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-4 z-20">
      <div className="flex items-center gap-2.5 min-w-0">
        <button
          onClick={onToggleMic}
          title="Ligar / Pausar Microfone"
          aria-label="Ligar ou pausar o microfone"
          aria-pressed={micOn}
          className="h-9 px-3 rounded-xl flex items-center gap-1.5 text-[0.6875rem] font-semibold border transition active:scale-95 shrink-0"
          style={
            micOn
              ? {
                  background: 'var(--accent-good-soft)',
                  borderColor: 'var(--accent-good-border)',
                  color: 'var(--accent-good)',
                }
              : {
                  background: 'var(--bg-tile)',
                  borderColor: 'var(--border-app)',
                  color: 'var(--text-muted)',
                }
          }
        >
          {micOn ? <Mic className="w-3.5 h-3.5" /> : <MicOff className="w-3.5 h-3.5" />}
          <span className="hidden sm:inline">{micOn ? 'MIC ON' : 'MIC'}</span>
        </button>

        <div className="relative" ref={menuRef}>
          <button
            onClick={() => setMenuOpen((o) => !o)}
            disabled={Boolean(selectingVoiceId)}
            ref={menuButtonRef}
            aria-label="Trocar voz da IA"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            className="h-9 px-3 rounded-xl action-tile flex items-center gap-2 text-[0.71875rem] font-medium max-w-[195px]"
          >
            {selectingVoiceId ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" style={{ color: 'var(--accent-sky)' }} />
            ) : (
              <span
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{
                  background: activeVoice?.mode === 'online' ? 'var(--accent-warn)' : 'var(--accent-good)',
                }}
              />
            )}
            <span className="truncate">{selectingVoiceId ? 'Baixando...' : `Voz: ${shortVoiceLabel}`}</span>
            <ChevronUp className={`w-3 h-3 text-app-muted shrink-0 transition-transform ${menuOpen ? 'rotate-180' : ''}`} />
          </button>

          {menuOpen && (
            <div
              className="animate-modal-enter absolute bottom-12 left-0 w-72 panel-card p-1.5 shadow-xl z-50 space-y-0.5"
              role="menu"
            >
              <div className="px-2 py-1 text-min font-semibold uppercase tracking-wider text-app-muted">
                Escolher Voz do Engenheiro
              </div>
              {voices.map((v) => {
                const active = v.id === activeVoiceId;
                return (
                  <button
                    key={v.id}
                    role="menuitem"
                    disabled={Boolean(selectingVoiceId)}
                    onClick={async () => {
                      setMenuOpen(false);
                      await onSelectVoice(v.id);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg text-left flex items-center justify-between gap-2 text-[0.71875rem] transition hover:bg-[var(--bg-hover)]"
                    style={
                      active
                        ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                        : { color: 'var(--text-primary)' }
                    }
                  >
                    <div className="min-w-0">
                      <div className="font-semibold truncate">{v.label}</div>
                      <div className="text-min text-app-muted">
                        {v.mode === 'offline' ? 'Offline local' : 'Online Edge'} · {v.lang}
                      </div>
                    </div>
                    {!v.installed && v.provider === 'piper' ? (
                      <span className="inline-flex items-center gap-1 text-min font-semibold text-app-muted shrink-0">
                        <Download className="w-3 h-3" /> {v.size_mb}MB
                      </span>
                    ) : active ? (
                      <span className="w-2 h-2 rounded-full shrink-0" style={{ background: 'var(--accent-sky)' }} />
                    ) : null}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <button
        onClick={onOpenPitWall}
        title="Abrir Rádio no Pit Wall"
        className="flex items-center gap-3 min-w-0 px-3 py-1 rounded-full hover:bg-[var(--bg-tile)] transition"
      >
        <canvas ref={canvasRef} className="w-14 h-14 shrink-0 block" />
        <div className="text-left min-w-0 max-w-[260px] lg:max-w-[420px] xl:max-w-[520px] hidden sm:block">
          <div className="text-[0.6875rem] font-bold tracking-widest leading-none" style={statusStyle}>
            {statusLabel}
          </div>
          <div
            role={captionIsError ? 'alert' : undefined}
            title={captionHeard ? `“${captionHeard}” ${caption}` : caption}
            className={`text-[0.78125rem] leading-snug mt-1 ${captionIsError ? 'line-clamp-2 font-semibold' : 'truncate'}`}
            style={{ color: captionIsError ? 'var(--accent-bad)' : 'var(--text-secondary)' }}
          >
            {captionHeard && (
              <span className="text-app-muted">
                “{captionHeard}”{caption ? ' · ' : ''}
              </span>
            )}
            {caption}
          </div>
        </div>
      </button>

      <div className="flex items-center justify-end gap-2.5 min-w-0">
        <button
          onClick={handleMuteToggle}
          title={localVol === 0 ? 'Ativar áudio da IA' : 'Silenciar IA'}
          aria-label={localVol === 0 ? 'Ativar áudio da IA' : 'Silenciar IA'}
          className="w-9 h-9 rounded-xl action-tile flex items-center justify-center shrink-0"
        >
          {localVol === 0 ? (
            <VolumeX className="w-4 h-4" style={{ color: 'var(--accent-bad)' }} />
          ) : localVol < 50 ? (
            <Volume1 className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} />
          ) : (
            <Volume2 className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} />
          )}
        </button>
        <input
          type="range"
          min={0}
          max={100}
          step={1}
          value={localVol}
          aria-label="Volume do Engenheiro"
          onPointerDown={volume.dragStart}
          onChange={(e) => handleSlider(Number(e.target.value))}
          className="w-24 lg:w-32 accent-sky-500 cursor-pointer"
        />
        <span className="text-[0.75rem] font-semibold tabular text-app-secondary w-10 text-right shrink-0">
          {localVol}%
        </span>
      </div>
    </footer>
  );
};
