import React, { useEffect, useState } from 'react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { ApexState, ThemeMode } from '../types/telemetry';
import { StandingsTable } from '../components/StandingsTable';
import { hasCap } from '../config/format';
import { TrackMapCanvas } from '../components/TrackMapCanvas';

export const GridMapView: React.FC<{
  state: ApexState | null;
  theme: ThemeMode;
  subscribeFast?: (cb: FastSubscriber) => () => void;
  requestedSubView?: string | null;
  navSeq?: number;
}> = ({ state, theme, subscribeFast, requestedSubView, navSeq }) => {
  const [mode, setMode] = useState<'standings' | 'relative'>('standings');

  useEffect(() => {
    if (requestedSubView === 'relative' || requestedSubView === 'standings') {
      setMode(requestedSubView);
    }
  }, [requestedSubView, navSeq]);
  const proj = state?.pit.exit_projection;
  const sess = state?.session;
  // interface/so-mostra-o-que-o-jogo-tem
  const gridStrength = hasCap(state, 'rating') ? ` · Força do grid ${sess?.sof_k}` : '';
  const incidents = hasCap(state, 'incidents')
    ? ` · Incidentes ${sess?.incidents}${sess?.incident_limit ? `/${sess.incident_limit}` : ''}x`
    : '';

  return (
    <div className="min-h-full lg:h-full grid grid-cols-1 lg:grid-cols-12 gap-3.5 min-w-0">
      <section className="lg:col-span-8 panel-card p-4 flex flex-col gap-3 min-h-[380px] lg:min-h-0 min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[1rem] font-semibold text-app-primary">
              {mode === 'standings' ? 'Classificação' : 'Relativo'}
            </h2>
            <p className="text-[0.71875rem] text-app-muted tabular">
              {sess?.connected
                ? `${sess.track_name} · ${sess.total_cars} carros${gridStrength}${incidents}`
                : 'Aguardando sessão ativa'}
            </p>
          </div>
          <div className="flex p-0.5 rounded-lg panel-inset">
            <button
              onClick={() => setMode('standings')}
              className="px-3 py-1.5 rounded-md text-[0.6875rem] font-semibold transition"
              style={
                mode === 'standings'
                  ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                  : { color: 'var(--text-muted)' }
              }
            >
              Standings
            </button>
            <button
              onClick={() => setMode('relative')}
              className="px-3 py-1.5 rounded-md text-[0.6875rem] font-semibold transition"
              style={
                mode === 'relative'
                  ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                  : { color: 'var(--text-muted)' }
              }
            >
              Relative
            </button>
          </div>
        </div>

        <div key={mode} className="flex-1 min-h-0 animate-view-enter">
          <StandingsTable game={state}
            rows={mode === 'standings' ? state?.standings ?? [] : state?.relative ?? []}
            mode={mode}
            theme={theme}
          />
        </div>
      </section>

      <section className="lg:col-span-4 panel-card p-4 flex flex-col gap-3 min-h-[340px] lg:min-h-0 min-w-0">
        <div>
          <h2 className="text-[1rem] font-semibold text-app-primary">Mapa da Pista</h2>
          <p className="text-[0.71875rem] text-app-muted">Projeção ao vivo e saída do box</p>
        </div>
        <div className="flex-1 flex items-center justify-center panel-inset p-3 min-h-[240px]">
          <TrackMapCanvas
            points={state?.track_map_points ?? null}
            rivals={state?.relative?.length ? state.relative : state?.standings ?? []}
            pitExit={proj ?? null}
            theme={theme}
            showCarNumbers
            subscribeFast={subscribeFast}
            recordingProgress={state?.track_map_progress ?? 0}
          />
        </div>
        <div className="panel-inset p-3.5 text-[0.75rem] space-y-1.5">
          <div className="panel-label">Projeção de Saída do Box</div>
          {proj && proj.projected_position ? (
            <div className="flex items-center justify-between text-app-primary tabular">
              <span>
                Posição estimada: <strong style={{ color: 'var(--accent-sky)' }}>P{proj.projected_position}</strong>
              </span>
              <span
                className="font-semibold"
                style={{ color: proj.traffic_status === 'TRÁFEGO' ? 'var(--accent-warn)' : 'var(--accent-good)' }}
              >
                {proj.traffic_status === 'TRÁFEGO' ? 'Em tráfego' : 'Ar limpo'}
              </span>
            </div>
          ) : (
            <div className="text-app-muted">Complete uma volta para ativar a projeção de saída do pit.</div>
          )}
        </div>
      </section>
    </div>
  );
};
