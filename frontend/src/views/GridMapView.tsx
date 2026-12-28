import React, { useState } from 'react';
import type { ApexState } from '../types/telemetry';
import { StandingsTable } from '../components/StandingsTable';
import { TrackMapCanvas } from '../components/TrackMapCanvas';

export const GridMapView: React.FC<{ state: ApexState | null }> = ({ state }) => {
  const [mode, setMode] = useState<'standings' | 'relative'>('standings');
  const proj = state?.pit.exit_projection;

  return (
    <div className="h-full grid grid-cols-12 gap-3 min-h-0">
      <section className="col-span-8 panel-card p-4 flex flex-col gap-3 min-h-0">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-[15px] font-semibold text-white">
              {mode === 'standings' ? 'Standings BO2 Completo' : 'Relative ao Redor'}
            </h2>
            <p className="text-[11.5px] text-slate-400">
              {state?.session.connected
                ? `${state.session.track_name} · ${state.session.total_cars} carros · SOF ${state.session.sof_k}`
                : 'Aguardando sessão ativa'}
            </p>
          </div>
          <div className="flex bg-[#0B0F14] rounded-lg p-0.5 border border-white/[0.06]">
            <button
              onClick={() => setMode('standings')}
              className={`px-3 py-1.5 rounded-md text-[11px] font-semibold transition ${
                mode === 'standings' ? 'bg-sky-500/20 text-sky-300' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Standings
            </button>
            <button
              onClick={() => setMode('relative')}
              className={`px-3 py-1.5 rounded-md text-[11px] font-semibold transition ${
                mode === 'relative' ? 'bg-sky-500/20 text-sky-300' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Relative
            </button>
          </div>
        </div>

        <div className="flex-1 min-h-0">
          <StandingsTable
            rows={mode === 'standings' ? state?.standings ?? [] : state?.relative ?? []}
            mode={mode}
          />
        </div>
      </section>

      <section className="col-span-4 panel-card p-4 flex flex-col gap-3 min-h-0">
        <div>
          <h2 className="text-[15px] font-semibold text-white">Mapa da Pista</h2>
          <p className="text-[11.5px] text-slate-400">Projeção ao vivo + Pit Exit Ghost</p>
        </div>
        <div className="flex-1 flex items-center justify-center bg-[#0B0F14] rounded-xl border border-white/[0.05] p-2">
          <TrackMapCanvas
            points={state?.track_map_points ?? null}
            rivals={state?.standings ?? []}
            pitExit={proj ?? null}
            height={360}
          />
        </div>
        <div className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3 text-[12px] space-y-1">
          <div className="panel-label">Projeção de Saída do Box</div>
          {proj && proj.projected_position ? (
            <div className="flex items-center justify-between text-slate-200 tabular">
              <span>Posição estimada: <strong className="text-sky-300">P{proj.projected_position}</strong></span>
              <span className={proj.in_traffic ? 'text-amber-300 font-semibold' : 'text-emerald-400 font-semibold'}>
                {proj.in_traffic ? 'Em tráfego' : 'Ar limpo'}
              </span>
            </div>
          ) : (
            <div className="text-slate-500">Complete uma volta para ativar a projeção de saída do pit.</div>
          )}
        </div>
      </section>
    </div>
  );
};
