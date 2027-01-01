import React, { useState } from 'react';
import { AlertTriangle, CloudRain, Disc, KeyRound, Mic, MicOff, Monitor, ShieldAlert, X } from 'lucide-react';
import type { ApexState } from '../types/telemetry';
import { DEMO_BADGE, DEMO_MODE_LABEL, fmtPercent, fmtTemp, gameName, hasCap } from '../config/format';

export const TopBar: React.FC<{
  state: ApexState | null;
  wsConnected: boolean;
  fontScale: number;
  onChangeFontScale: (next: number) => void;
  onOpenFocusMode: () => void;
  onOpenAllInOne: () => void;
  onToggleMic: () => void;
  onOpenSettings: () => void;
  onCheckUpdates: () => void;
}> = ({
  state,
  wsConnected,
  fontScale,
  onChangeFontScale,
  onOpenFocusMode,
  onOpenAllInOne,
  onToggleMic,
  onOpenSettings,
  onCheckUpdates,
}) => {
  const [offlineDismissed, setOfflineDismissed] = useState(false);

  const sess = state?.session;
  const connected = Boolean(sess?.connected);
  const micOn = Boolean(state?.voice.enabled);
  const hasApiError = Boolean(state?.ai.last_api_error);
  const aiConfigured = Boolean(state?.ai.configured);
  const integrityBad = state?.integrity && !state.integrity.verified;
  const banner = state?.banner;
  const showTrackBanner = banner && banner.level !== 'clear' && banner.level !== 'idle' && banner.text;
  const showOfflineBanner = state && !aiConfigured && !hasApiError && !offlineDismissed;

  return (
    <header className="shrink-0 bg-app-chrome border-b border-app px-3.5 lg:px-4">
      <div className="h-[48px] xl:h-[52px] flex items-center gap-3 min-w-0">
        <div className="flex items-center gap-2.5 min-w-0 flex-1 max-w-[380px]">
          <span
            className="w-2.5 h-2.5 rounded-full shrink-0"
            style={{
              background: connected
                ? sess?.source === 'mock'
                  ? 'var(--accent-sky)'
                  : 'var(--accent-good)'
                : 'var(--text-muted)',
              boxShadow: connected ? '0 0 8px var(--accent-sky-border)' : 'none',
            }}
          />
          <div className="min-w-0">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-[0.8125rem] font-semibold text-app-primary truncate">
                {connected ? sess?.track_name : `Aguardando sessão do ${gameName(state)}`}
              </span>
              <span
                title="Jogo ativo"
                data-game-tag
                className="px-1.5 py-[1px] rounded text-min font-bold shrink-0 border border-app text-app-secondary whitespace-nowrap"
              >
                {gameName(state)}
              </span>
              {sess?.source === 'mock' && (
                <span
                  title={`Modo demonstração: os dados são simulados pelo app, sem o ${gameName(state)}`}
                  className="px-1.5 py-[1px] rounded text-min font-bold tracking-wider shrink-0 border"
                  style={{
                    background: 'var(--accent-sky-soft)',
                    borderColor: 'var(--accent-sky-border)',
                    color: 'var(--accent-sky)',
                  }}
                >
                  {DEMO_BADGE}
                </span>
              )}
              {state?.performance?.economy_mode && (
                <button
                  onClick={onOpenSettings}
                  title="Modo Economia (PC Fraco) ativo — clique para configurar"
                  className="px-1.5 py-[1px] rounded text-min font-bold tracking-wider shrink-0 border cursor-pointer hover:opacity-85 transition"
                  style={{
                    background: 'var(--accent-good-soft)',
                    borderColor: 'var(--accent-good-border)',
                    color: 'var(--accent-good)',
                  }}
                >
                  ECO
                </button>
              )}
              {!wsConnected && (
                <span
                  className="px-1.5 py-[1px] rounded text-[0.75rem] font-bold shrink-0"
                  style={{ background: 'var(--accent-bad-soft)', color: 'var(--accent-bad)' }}
                >
                  SEM CONEXÃO
                </span>
              )}
            </div>
            <div className="text-min text-app-muted truncate">
              {connected
                ? `${sess?.car_name} · ${sess?.session_type}`
                : `Entre na pista ou abra o app no ${DEMO_MODE_LABEL}`}
            </div>
          </div>
        </div>

        <div className="flex-1 flex items-center justify-center gap-2 min-w-0">
          {connected && (
            <>
              <span className="px-2.5 py-1 rounded-lg panel-inset text-[0.6875rem] tabular text-app-secondary whitespace-nowrap">
                Volta <strong className="text-app-primary">{sess?.lap}</strong>
                {sess?.laps_total ? `/${sess.laps_total}` : ''}
              </span>
              <span className="px-2.5 py-1 rounded-lg panel-inset text-[0.6875rem] tabular text-app-secondary whitespace-nowrap">
                {sess?.time_str}
              </span>
              {sess && hasCap(state, 'rating') && sess.sof > 0 && (
                <span
                  title="Força do grid: iRating médio dos pilotos da sessão"
                  className="px-2.5 py-1 rounded-lg panel-inset text-[0.6875rem] tabular text-app-secondary whitespace-nowrap hidden xl:inline-flex"
                >
                  SOF <strong className="ml-1 text-app-primary">{sess.sof_k}</strong>
                </span>
              )}
              <span className="px-2.5 py-1 rounded-lg panel-inset text-[0.6875rem] tabular text-app-secondary whitespace-nowrap hidden lg:inline-flex items-center gap-1.5">
                <CloudRain className="w-3 h-3" style={{ color: 'var(--accent-sky)' }} />
                <span title="Temperatura da pista">{fmtTemp(state?.weather.track_temp_c)}</span> ·{' '}
                <span title="Chuva">{fmtPercent(state?.weather.precipitation_pct)}</span>
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <div
            className="h-8 rounded-lg panel-inset flex items-center overflow-hidden shrink-0"
            title="Ajustar tamanho da fonte (85% a 135%)"
          >
            <button
              onClick={() => onChangeFontScale(Math.max(85, fontScale - 5))}
              disabled={fontScale <= 85}
              aria-label="Diminuir fonte"
              title="Diminuir fonte (A-)"
              className="h-full px-2 text-[0.7rem] font-bold text-app-secondary hover:bg-[var(--bg-hover)] transition"
            >
              A-
            </button>
            <span className="px-1 text-min font-semibold tabular text-app-muted select-none">
              {fontScale}%
            </span>
            <button
              onClick={() => onChangeFontScale(Math.min(135, fontScale + 5))}
              disabled={fontScale >= 135}
              aria-label="Aumentar fonte"
              title="Aumentar fonte (A+)"
              className="h-full px-2 text-[0.7rem] font-bold text-app-secondary hover:bg-[var(--bg-hover)] transition"
            >
              A+
            </button>
          </div>

          <button
            onClick={onOpenFocusMode}
            title="Abrir Modo Foco IA (orbe centralizada)"
            className="h-8 px-2.5 rounded-lg action-tile text-[0.7rem] font-semibold text-app-secondary flex items-center gap-1.5 whitespace-nowrap"
          >
            <Disc className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--accent-sky)' }} />
            <span className="hidden sm:inline">Foco IA</span>
          </button>

          <button
            onClick={onOpenAllInOne}
            title="Abrir Painel All-in-One (Monitor Superior)"
            className="h-8 px-2.5 rounded-lg action-tile text-[0.7rem] font-semibold text-app-secondary flex items-center gap-1.5 whitespace-nowrap"
          >
            <Monitor className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--accent-good)' }} />
            <span className="hidden sm:inline">All-in-One</span>
          </button>

          <button
            onClick={onToggleMic}
            title="Ligar / Pausar Microfone"
            className="h-8 px-2.5 rounded-lg flex items-center gap-1.5 text-[0.7rem] font-semibold border transition-all duration-150 active:scale-95 whitespace-nowrap"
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
            <span>{micOn ? 'MIC ON' : 'MIC OFF'}</span>
          </button>

          <button
            onClick={onCheckUpdates}
            title="Verificar atualizações do Apex AI"
            className="h-8 px-2 rounded-lg action-tile text-[0.7rem] font-semibold text-app-secondary tabular"
          >
            v{state?.version ?? '2.0.0'}
          </button>
        </div>
      </div>

      <div className="space-y-1.5 empty:hidden pb-2">
        {integrityBad && (
          <div
            className="animate-msg-enter px-3 py-1 rounded-lg border flex items-center gap-2 text-[0.6875rem] font-medium"
            style={{
              background: 'var(--accent-bad-soft)',
              borderColor: 'var(--accent-bad-border)',
              color: 'var(--accent-bad)',
            }}
          >
            <ShieldAlert className="w-4 h-4 shrink-0" />
            <span className="truncate">
              Alerta de integridade: {state?.integrity.detail} Baixe apenas do GitHub oficial.
            </span>
          </div>
        )}

        {hasApiError && (
          <div
            className="animate-msg-enter px-3 py-1.5 rounded-lg border flex items-center justify-between gap-3 text-[0.71875rem]"
            style={{
              background: 'var(--accent-bad-soft)',
              borderColor: 'var(--accent-bad-border)',
              color: 'var(--accent-bad)',
            }}
          >
            <div className="flex items-center gap-2 min-w-0 font-medium">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              <span className="truncate">{state?.ai.last_api_error}</span>
            </div>
            <button
              onClick={onOpenSettings}
              className="text-[0.6875rem] font-semibold underline shrink-0"
            >
              Corrigir IA
            </button>
          </div>
        )}

        {showOfflineBanner && (
          <div
            className="animate-msg-enter px-3 py-1.5 rounded-lg border flex items-center justify-between gap-3 text-[0.71875rem]"
            style={{
              background: 'var(--accent-warn-soft)',
              borderColor: 'var(--accent-warn-border)',
              color: 'var(--accent-warn)',
            }}
          >
            <div className="flex items-center gap-2 min-w-0 font-medium">
              <KeyRound className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">
                Modo Offline (sem provedor de IA ativo) · Box, overlays e consultas rápidas funcionam normalmente.
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button onClick={onOpenSettings} className="text-[0.6875rem] font-semibold underline">
                Configurar IA
              </button>
              <button
                onClick={() => setOfflineDismissed(true)}
                aria-label="Fechar aviso"
                className="p-0.5 rounded hover:bg-black/10"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}

        {showTrackBanner && (
          <div
            className="animate-msg-enter px-3 py-1 rounded-lg border flex items-center gap-2 text-[0.6875rem] font-semibold"
            style={
              banner.level === 'critical'
                ? {
                    background: 'var(--accent-bad-soft)',
                    borderColor: 'var(--accent-bad-border)',
                    color: 'var(--accent-bad)',
                  }
                : banner.level === 'warning'
                ? {
                    background: 'var(--accent-warn-soft)',
                    borderColor: 'var(--accent-warn-border)',
                    color: 'var(--accent-warn)',
                  }
                : {
                    background: 'var(--accent-sky-soft)',
                    borderColor: 'var(--accent-sky-border)',
                    color: 'var(--accent-sky)',
                  }
            }
          >
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
            <span>{banner.text}</span>
            {banner.sub && <span className="font-normal opacity-80">· {banner.sub}</span>}
          </div>
        )}
      </div>
    </header>
  );
};
