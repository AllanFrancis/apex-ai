import React, { useEffect, useRef, useState } from 'react';
import { Mic, Volume2 } from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import {
  LISTEN_SECONDS,
  METER_KEEPALIVE_MS,
  listenOutcome,
  meterHears,
  meterPct,
  testError,
  type TestOutcome,
} from '../config/firstRun';
import { NO_ANSWER_ERROR } from '../config/uiGuards';

const errorStyle = { color: 'var(--accent-bad)' };

async function postJson(url: string, body?: Record<string, unknown>): Promise<{ ok: boolean; body: unknown }> {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    return { ok: res.ok, body: await res.json().catch(() => null) };
  } catch {
    return { ok: false, body: { ok: false, error: NO_ANSWER_ERROR } };
  }
}

/**
 * Medidor de nível do microfone. Enquanto está na tela, renova a janela de teste do app
 * (`POST /api/mic/test/meter`), que mede o nível mesmo sem sessão no simulador, e lê `voice_rms` do quadro rápido.
 */
export const MicLevelMeter: React.FC<{
  subscribeFast: (cb: FastSubscriber) => () => void;
  /** Volume mínimo para captar (`voice.energy_threshold`): vira a marca na barra. */
  threshold: number;
}> = ({ subscribeFast, threshold }) => {
  const barRef = useRef<HTMLDivElement | null>(null);
  const thresholdRef = useRef(threshold);
  const [error, setError] = useState('');

  useEffect(() => {
    thresholdRef.current = threshold;
  }, [threshold]);

  useEffect(() => {
    let alive = true;
    const renew = async () => {
      const res = await postJson('/api/mic/test/meter');
      if (alive) setError(testError(res.ok, res.body, 'Não foi possível medir o microfone.'));
    };
    void renew();
    const timer = window.setInterval(renew, METER_KEEPALIVE_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(
    () =>
      subscribeFast((f) => {
        const bar = barRef.current;
        if (!bar) return;
        bar.style.width = `${meterPct(f.voice_rms)}%`;
        bar.style.background = meterHears(f.voice_rms, thresholdRef.current) ? 'var(--accent-good)' : 'var(--text-muted)';
      }),
    [subscribeFast]
  );

  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between text-[11px] text-app-muted">
        <span>Nível do microfone</span>
        <span>a barra fica verde quando a sua voz passa da marca</span>
      </div>
      <div
        role="meter"
        aria-label="Nível do microfone"
        className="relative h-3 rounded-full overflow-hidden"
        style={{ background: 'var(--bg-hover)' }}
      >
        <div ref={barRef} className="h-full rounded-full" style={{ width: '0%', background: 'var(--text-muted)' }} />
        <div
          className="absolute top-0 bottom-0 w-[2px]"
          title="Volume mínimo para captar (sensibilidade)"
          style={{ left: `${meterPct(threshold)}%`, background: 'var(--accent-warn)' }}
        />
      </div>
      {error && (
        <span role="alert" className="text-[10.5px] font-medium" style={errorStyle}>
          {error}
        </span>
      )}
    </div>
  );
};

/** "Testar voz": o engenheiro fala uma frase fixa na voz ativa; não baixa modelo nem troca de voz. */
export const VoiceTestButton: React.FC<{ label?: string }> = ({ label = 'Testar voz' }) => {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const run = async () => {
    if (busy) return;
    setBusy(true);
    const res = await postJson('/api/voice/test');
    setError(testError(res.ok, res.body, 'Não foi possível testar a voz.'));
    setBusy(false);
  };

  return (
    <div className="flex flex-col gap-1">
      <button
        type="button"
        onClick={run}
        disabled={busy}
        className="h-9 px-3 rounded-lg action-tile text-[11.5px] font-semibold flex items-center justify-center gap-1.5 disabled:opacity-50"
      >
        <Volume2 className="w-3.5 h-3.5" /> {label}
      </button>
      {error && (
        <span role="alert" className="text-[10.5px] font-medium" style={errorStyle}>
          {error}
        </span>
      )}
    </div>
  );
};

/**
 * "Fale algo": o app grava alguns segundos e devolve o que entendeu só nesta resposta. Nada vira comando
 * nem vai à IA. Com `reply` (pedido de teste do assistente) o engenheiro confirma por voz com uma frase fixa.
 */
export const SpeakSomethingTest: React.FC<{ reply?: boolean; label?: string }> = ({ reply = false, label = 'Fale algo' }) => {
  const [left, setLeft] = useState(0);
  const [outcome, setOutcome] = useState<TestOutcome | null>(null);
  const busy = left > 0;

  const run = async () => {
    if (busy) return;
    setOutcome(null);
    setLeft(LISTEN_SECONDS);
    const timer = window.setInterval(() => setLeft((s) => Math.max(1, s - 1)), 1000);
    const res = await postJson('/api/mic/test/listen', { reply });
    window.clearInterval(timer);
    setLeft(0);
    setOutcome(listenOutcome(res.ok, res.body));
  };

  return (
    <div className="flex flex-col gap-1.5">
      <button
        type="button"
        onClick={run}
        disabled={busy}
        className="h-9 px-3 rounded-lg action-tile text-[11.5px] font-semibold flex items-center justify-center gap-1.5 disabled:opacity-70"
      >
        <Mic className="w-3.5 h-3.5" /> {busy ? `Fale agora... (${left} s)` : label}
      </button>
      {outcome && (
        <div
          role={outcome.kind === 'ok' ? 'status' : 'alert'}
          className="panel-inset px-3 py-2 text-[12px] leading-snug"
          style={{
            color:
              outcome.kind === 'ok'
                ? 'var(--text-primary)'
                : outcome.kind === 'warn'
                  ? 'var(--accent-warn)'
                  : 'var(--accent-bad)',
          }}
        >
          {outcome.kind === 'ok' ? (
            <>
              <span className="text-app-muted">Entendi: </span>“{outcome.message}”
            </>
          ) : (
            outcome.message
          )}
        </div>
      )}
    </div>
  );
};
