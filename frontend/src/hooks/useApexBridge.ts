import { useCallback, useEffect, useRef, useState } from 'react';
import type { ApexState, FastTelemetry } from '../types/telemetry';
import { NO_ANSWER_ERROR, nextSaveFailure, patchOutcome, type SaveFailure } from '../config/uiGuards';

export type FastSubscriber = (frame: FastTelemetry) => void;

const DEFAULT_FAST: FastTelemetry = {
  type: 'fast',
  connected: false,
  is_on_track: false,
  speed_kph: 0,
  gear: 0,
  rpm: 0,
  rpm_shift: 7600,
  rpm_redline: 8200,
  throttle: 0,
  brake: 0,
  clutch: 0,
  steering_rad: 0,
  abs_active: false,
  delta_best_sec: null,
  delta_opt_sec: null,
  lap_dist_pct: 0,
  voice_rms: 0,
  output_rms: 0,
  voice_status: 'disabled',
  is_speaking: false,
};

export function useApexBridge() {
  const [state, setState] = useState<ApexState | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  // Hora do último quadro recebido antes da queda: a tela marca o dado como antigo a partir dela
  const [lastDataAt, setLastDataAt] = useState<number | null>(null);
  const lastDataAtRef = useRef<number | null>(null);

  // Frames rapidos (30 Hz) ficam fora do estado React para manter CPU minima e canvas fluido
  const fastRef = useRef<FastTelemetry>(DEFAULT_FAST);
  const subscribersRef = useRef<Set<FastSubscriber>>(new Set());

  const subscribeFast = useCallback((cb: FastSubscriber) => {
    subscribersRef.current.add(cb);
    cb(fastRef.current);
    return () => {
      subscribersRef.current.delete(cb);
    };
  }, []);

  useEffect(() => {
    let alive = true;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;

    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const url = `${proto}://${window.location.host}/ws`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (!alive) return;
        setWsConnected(true);
      };

      ws.onmessage = (ev) => {
        if (!alive) return;
        try {
          const msg = JSON.parse(ev.data);
          lastDataAtRef.current = Date.now();
          if (msg.type === 'fast') {
            fastRef.current = msg as FastTelemetry;
            subscribersRef.current.forEach((cb) => cb(fastRef.current));
          } else if (msg.type === 'state') {
            setState(msg as ApexState);
          }
        } catch {
          // Ignora frame malformado
        }
      };

      ws.onclose = () => {
        if (!alive) return;
        setWsConnected(false);
        setLastDataAt(lastDataAtRef.current);
        retryTimer = window.setTimeout(connect, 1000);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    return () => {
      alive = false;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, []);

  const buildAuthHeaders = (pin?: string, includeJson = true): Record<string, string> => {
    const h: Record<string, string> = {};
    if (includeJson) h['Content-Type'] = 'application/json';
    if (pin) h['X-Apex-Pin'] = pin;
    return h;
  };

  const sendCommand = useCallback(async (text: string, pin?: string) => {
    const res = await fetch('/api/command', {
      method: 'POST',
      headers: buildAuthHeaders(pin, true),
      body: JSON.stringify({ text }),
    });
    const data = await res.json().catch(() => ({}));
    if (data?.state) setState(data.state as ApexState);
    return { ...data, status: res.status };
  }, []);

  const sendPitAction = useCallback(async (payload: Record<string, unknown>, pin?: string) => {
    const res = await fetch('/api/pit', {
      method: 'POST',
      headers: buildAuthHeaders(pin, true),
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (data?.state) setState(data.state as ApexState);
    return { ...data, status: res.status };
  }, []);

  const toggleMic = useCallback(async (pin?: string) => {
    const res = await fetch('/api/mic/toggle', {
      method: 'POST',
      headers: buildAuthHeaders(pin, false),
    });
    const data = await res.json().catch(() => ({}));
    return { ...data, status: res.status };
  }, []);

  const [saveFailure, setSaveFailure] = useState<SaveFailure | null>(null);

  /**
   * Nunca rejeita: recusa do app e falha de rede voltam como `{ ok: false, error }`. Sem `quiet`,
   * a falha também vira o aviso do topo (`saveFailure`), para a tela que não confere a resposta.
   */
  const patchSettings = useCallback(async (patch: Record<string, unknown>, quiet = false) => {
    let outcome: Record<string, any>;
    try {
      const res = await fetch('/api/settings', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      outcome = patchOutcome(res.ok, await res.json().catch(() => null));
    } catch {
      outcome = { ok: false, error: NO_ANSWER_ERROR };
    }
    // Gravação quieta que deu certo também apaga o aviso do que ela regravou; a que falhou avisa na própria tela
    if (!quiet || outcome.ok !== false) setSaveFailure((current) => nextSaveFailure(current, patch, outcome));
    return outcome;
  }, []);

  const retrySave = useCallback(() => {
    if (saveFailure) void patchSettings(saveFailure.patch);
    for (const patch of saveFailure?.more ?? []) void patchSettings(patch);
  }, [saveFailure, patchSettings]);

  const dismissSaveFailure = useCallback(() => setSaveFailure(null), []);

  return {
    state,
    wsConnected,
    lastDataAt,
    fastRef,
    subscribeFast,
    sendCommand,
    sendPitAction,
    toggleMic,
    patchSettings,
    saveFailure,
    retrySave,
    dismissSaveFailure,
  };
}
