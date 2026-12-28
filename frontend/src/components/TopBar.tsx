import React from 'react';
import { AlertTriangle, CloudRain, Mic, MicOff, ShieldAlert } from 'lucide-react';
import type { ApexState } from '../types/telemetry';

export const TopBar: React.FC<{
  state: ApexState | null;
  wsConnected: boolean;
  onToggleMic: () => void;
  onOpenSettings: () => void;
}> = ({ state, wsConnected, onToggleMic, onOpenSettings }) => {
  const sess = state?.session;
  const connected = Boolean(sess?.connected);
  const micOn = Boolean(state?.voice.enabled);
  const hasApiError = Boolean(state?.ai.last_api_error);
  const banner = state?.banner;
  const showBanner = banner && banner.level !== 'clear' && banner.text;

  return (
    <header className="shrink-0 bg-[#0C1016]/90 border-b border-white/[0.06] px-4">
      <div className="h-[50px] flex items-center gap-3 min-w-0">
        {/* Status / Pista */}
        <div className="flex items-center gap-2.5 min-w-0">
          <span
            className={`w-2 h-2 rounded-full shrink-0 ${
              connected
                ? sess?.source === 'mock'
                  ? 'bg-sky-400 animate-pulse'
                  : 'bg-emerald-400 shadow-[0_0_8px_rgba(47,214,117,0.7)]'
                : 'bg-slate-500'
            }`}
          />
          <div className="min-w-0">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-[12.5px] font-semibold text-slate-100 truncate">
                {connected ? sess?.track_name : 'Aguardando sessão do iRacing'}
              </span>
              {sess?.source === 'mock' && (
                <span className="px-1.5 py-[1px] rounded text-[9px] font-bold tracking-wider bg-sky-500/15 text-sky-300 border border-sky-400/25 shrink-0">
                  MOCK
                </span>
              )}
              {!wsConnected && (
                <span className="px-1.5 py-[1px] rounded text-[9px] font-bold bg-rose-500/20 text-rose-300 shrink-0">
                  RECONECTANDO
                </span>
              )}
            </div>
            <div className="text-[10.5px] text-slate-400 truncate">
              {connected
                ? `${sess?.car_name} · ${sess?.session_type}`
                : 'Abra uma sessão no iRacing ou execute em modo Mock'}
            </div>
          </div>
        </div>

        {/* Pills de sessao */}
        <div className="flex-1 flex items-center justify-center gap-2 min-w-0">
          {connected && (
            <>
              <span className="px-2.5 py-1 rounded-lg bg-white/[0.035] border border-white/[0.06] text-[11px] tabular text-slate-200 whitespace-nowrap">
                V <strong className="text-white">{sess?.lap}</strong>
                {sess?.laps_total ? `/${sess.laps_total}` : ''}
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-white/[0.035] border border-white/[0.06] text-[11px] tabular text-slate-200 whitespace-nowrap">
                {sess?.time_str}
              </span>
              {sess && sess.sof > 0 && (
                <span className="px-2.5 py-1 rounded-lg bg-white/[0.035] border border-white/[0.06] text-[11px] tabular text-slate-200 whitespace-nowrap hidden xl:inline-flex">
                  SOF <strong className="ml-1 text-white">{sess.sof_k}</strong>
                </span>
              )}
              <span className="px-2.5 py-1 rounded-lg bg-white/[0.035] border border-white/[0.06] text-[11px] tabular text-slate-300 whitespace-nowrap hidden lg:inline-flex items-center gap-1.5">
                <CloudRain className="w-3 h-3 text-sky-400" />
                {state?.weather.track_temp_c.toFixed(0)}°C · {state?.weather.precipitation_pct.toFixed(0)}%
              </span>
            </>
          )}
        </div>

        {/* Controles rapidos */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={onToggleMic}
            title="Ligar / Pausar Microfone"
            className={`h-8 px-3 rounded-lg flex items-center gap-1.5 text-[11px] font-semibold border transition ${
              micOn
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-400/35 hover:bg-emerald-500/25'
                : 'bg-white/[0.03] text-slate-400 border-white/[0.08] hover:text-slate-100'
            }`}
          >
            {micOn ? <Mic className="w-3.5 h-3.5" /> : <MicOff className="w-3.5 h-3.5" />}
            <span>{micOn ? 'MIC ON' : 'MIC OFF'}</span>
          </button>

          <span className="px-2 py-1 rounded-lg bg-white/[0.03] border border-white/[0.06] text-[10.5px] font-medium text-slate-400 tabular">
            v{state?.version ?? '1.2.0'}
          </span>
        </div>
      </div>

      {/* Alertas contextuais suaves */}
      {hasApiError && (
        <div className="mb-2 px-3 py-1.5 rounded-lg bg-rose-500/15 border border-rose-400/35 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[11.5px] text-rose-200 min-w-0">
            <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0" />
            <span className="truncate">{state?.ai.last_api_error}</span>
          </div>
          <button
            onClick={onOpenSettings}
            className="text-[11px] font-semibold text-rose-100 underline hover:text-white shrink-0"
          >
            Corrigir chave
          </button>
        </div>
      )}

      {!hasApiError && showBanner && banner.level !== 'idle' && (
        <div
          className={`mb-2 px-3 py-1.5 rounded-lg flex items-center gap-2 text-[11.5px] font-semibold ${
            banner.level === 'critical'
              ? 'bg-rose-500/20 border border-rose-400/40 text-rose-100'
              : banner.level === 'warning'
              ? 'bg-amber-500/15 border border-amber-400/35 text-amber-200'
              : 'bg-sky-500/15 border border-sky-400/30 text-sky-200'
          }`}
        >
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>{banner.text}</span>
          {banner.sub && <span className="font-normal opacity-80">· {banner.sub}</span>}
        </div>
      )}
    </header>
  );
};
