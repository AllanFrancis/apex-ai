import React from 'react';
import type { RivalRow } from '../types/telemetry';
import { FlagBadge } from './FlagBadge';
import { LicensePill } from './LicensePill';

const TIRE_BADGE: Record<string, string> = {
  S: 'border-rose-500 text-rose-400',
  M: 'border-amber-400 text-amber-300',
  H: 'border-slate-200 text-slate-100',
  W: 'border-sky-400 text-sky-300',
  D: 'border-rose-500 text-rose-400',
};

export const StandingsTable: React.FC<{
  rows: RivalRow[];
  mode: 'standings' | 'relative';
  compact?: boolean;
}> = ({ rows, mode, compact = false }) => {
  if (!rows.length) {
    return (
      <div className="py-8 text-center text-[12px] text-slate-500">
        Nenhum carro registrado na sessão ainda.
      </div>
    );
  }

  return (
    <div className="overflow-auto h-full pr-0.5">
      <table className="w-full border-collapse text-[11.5px] tabular">
        <thead className="sticky top-0 bg-[#10151c] z-10 text-[9.5px] uppercase tracking-wider text-slate-500 border-b border-white/[0.06]">
          <tr>
            <th className="py-1.5 pl-1.5 text-left w-7">P</th>
            <th className="py-1.5 text-left w-9">#</th>
            <th className="py-1.5 text-left">Piloto</th>
            {!compact && <th className="py-1.5 text-center w-28">Lic · iR</th>}
            <th className="py-1.5 text-right w-14">Gap</th>
            {!compact && <th className="py-1.5 text-right w-16">Última</th>}
            <th className="py-1.5 pr-1.5 text-right w-12">Stint</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-white/[0.035]">
          {rows.map((r) => {
            const gapVal = mode === 'relative' ? r.gap_player : r.gap_leader;
            const gapStr =
              gapVal === null || gapVal === undefined
                ? r.pos === 1 && mode === 'standings'
                  ? `L${r.lap}`
                  : '--'
                : mode === 'relative'
                ? `${gapVal > 0 ? '+' : ''}${gapVal.toFixed(1)}`
                : gapVal.toFixed(1);

            const nameColor = r.is_player
              ? 'text-amber-200 font-semibold'
              : mode === 'relative' && r.lap_rel > 0
              ? 'text-rose-300'
              : mode === 'relative' && r.lap_rel < 0
              ? 'text-sky-300'
              : 'text-slate-100';

            const tireKey = (r.tire || 'D').toUpperCase();
            const tireCls = TIRE_BADGE[tireKey] ?? TIRE_BADGE.D;

            return (
              <tr
                key={`${mode}-${r.num}-${r.pos}`}
                className={
                  r.is_player
                    ? 'bg-amber-400/[0.11] border-l-2 border-l-amber-400'
                    : 'hover:bg-white/[0.03]'
                }
              >
                <td className="py-1.5 pl-1.5 font-semibold text-slate-200">{r.pos}</td>
                <td className="py-1.5">
                  <span className="inline-block px-1 py-[1px] rounded bg-white/[0.07] text-[10px] font-semibold text-slate-200">
                    {r.num}
                  </span>
                </td>
                <td className="py-1.5 min-w-0">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <FlagBadge code={r.cc} />
                    {r.logo && (
                      <img
                        src={`/assets/car_logos/${r.logo}`}
                        alt=""
                        className="w-4 h-4 object-contain shrink-0 opacity-90"
                        onError={(e) => {
                          (e.currentTarget as HTMLImageElement).style.display = 'none';
                        }}
                      />
                    )}
                    <span className={`truncate max-w-[130px] ${nameColor}`}>{r.name}</span>
                    {r.towing && (
                      <span className="px-1 rounded text-[9px] font-bold bg-rose-500/20 text-rose-300">TOW</span>
                    )}
                    {r.in_pit && !r.towing && (
                      <span className="px-1 rounded text-[9px] font-bold bg-sky-500/20 text-sky-300">PIT</span>
                    )}
                    {r.meatball && (
                      <span className="w-2.5 h-2.5 rounded-full bg-orange-500 ring-1 ring-white/70 shrink-0" title="Meatball" />
                    )}
                  </div>
                </td>
                {!compact && (
                  <td className="py-1.5 text-center">
                    <LicensePill
                      letter={r.lic_letter}
                      licStr={r.lic_str}
                      irK={r.ir_k}
                      irDelta={r.ir_delta}
                    />
                  </td>
                )}
                <td className="py-1.5 text-right text-slate-300 font-medium">{gapStr}</td>
                {!compact && <td className="py-1.5 text-right text-slate-300">{r.last}</td>}
                <td className="py-1.5 pr-1.5 text-right">
                  <span className="inline-flex items-center justify-end gap-1">
                    <span
                      className={`inline-flex items-center justify-center w-3.5 h-3.5 rounded-full border text-[8px] font-bold ${tireCls}`}
                    >
                      {tireKey === 'D' ? 'S' : tireKey}
                    </span>
                    <span className="text-slate-400 text-[10.5px]">L{r.stint}</span>
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
