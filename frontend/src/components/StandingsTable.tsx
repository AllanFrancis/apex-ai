import React from 'react';
import type { RivalRow, ThemeMode } from '../types/telemetry';
import { FlagBadge } from './FlagBadge';
import { LicensePill } from './LicensePill';

const TIRE_BADGE_DARK: Record<string, string> = {
  S: 'border-rose-500 text-rose-400',
  M: 'border-amber-400 text-amber-300',
  H: 'border-slate-200 text-slate-100',
  W: 'border-sky-400 text-sky-300',
  D: 'border-rose-500 text-rose-400',
};

const TIRE_BADGE_LIGHT: Record<string, string> = {
  S: 'border-rose-600 text-rose-700',
  M: 'border-amber-500 text-amber-700',
  H: 'border-slate-500 text-slate-700',
  W: 'border-sky-600 text-sky-700',
  D: 'border-rose-600 text-rose-700',
};

export const StandingsTable: React.FC<{
  rows: RivalRow[];
  mode: 'standings' | 'relative';
  compact?: boolean;
  theme?: ThemeMode;
}> = ({ rows, mode, compact = false, theme = 'dark' }) => {
  const isLight = theme === 'light';
  const tirePalette = isLight ? TIRE_BADGE_LIGHT : TIRE_BADGE_DARK;

  if (!rows.length) {
    return (
      <div className="py-10 text-center text-[12px] text-app-muted">
        Nenhum carro registrado na sessão ainda.
      </div>
    );
  }

  return (
    <div className="overflow-auto h-full pr-1">
      <table className="w-full border-collapse text-[11.5px] tabular">
        <thead
          className="sticky top-0 z-10 text-[9.5px] uppercase tracking-wider text-app-muted border-b border-app"
          style={{ background: 'var(--bg-surface)' }}
        >
          <tr>
            <th className="py-2 pl-2 text-left w-7">P</th>
            <th className="py-2 text-left w-9">#</th>
            <th className="py-2 text-left">Piloto</th>
            {!compact && <th className="py-2 text-center w-32">Lic · iR</th>}
            <th className="py-2 text-right w-14">Gap</th>
            {!compact && <th className="py-2 text-right w-16">Última</th>}
            <th className="py-2 pr-2 text-right w-12">Stint</th>
          </tr>
        </thead>
        <tbody>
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
              ? isLight
                ? 'text-amber-800 font-semibold'
                : 'text-amber-200 font-semibold'
              : mode === 'relative' && r.lap_rel > 0
              ? isLight
                ? 'text-rose-700'
                : 'text-rose-300'
              : mode === 'relative' && r.lap_rel < 0
              ? isLight
                ? 'text-sky-700'
                : 'text-sky-300'
              : 'text-app-primary';

            const tireKey = (r.tire || 'D').toUpperCase();
            const tireCls = tirePalette[tireKey] ?? tirePalette.D;

            return (
              <tr
                key={`${mode}-${r.num}-${r.pos}`}
                style={{
                  borderBottom: '1px solid var(--border-app)',
                  background: r.is_player ? 'var(--player-row-bg)' : undefined,
                }}
                className={
                  r.is_player
                    ? 'border-l-2 border-l-amber-500 transition-colors'
                    : 'hover:bg-[var(--bg-hover)] transition-colors'
                }
              >
                <td className="py-1.5 pl-2 font-semibold text-app-primary">{r.pos}</td>
                <td className="py-1.5">
                  <span
                    className="inline-block px-1.5 py-[1px] rounded text-[10px] font-semibold text-app-secondary"
                    style={{ background: 'var(--bg-tile)' }}
                  >
                    {r.num}
                  </span>
                </td>
                <td className="py-1.5 min-w-0">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <FlagBadge code={r.cc} />
                    {r.logo &&
                      (isLight ? (
                        <span className="w-[18px] h-[18px] rounded-[4px] bg-slate-800 flex items-center justify-center shrink-0 p-[2px]">
                          <img
                            src={`/assets/car_logos/${r.logo}`}
                            alt=""
                            className="w-full h-full object-contain"
                            onError={(e) => {
                              const parent = e.currentTarget.parentElement;
                              if (parent) parent.style.display = 'none';
                            }}
                          />
                        </span>
                      ) : (
                        <img
                          src={`/assets/car_logos/${r.logo}`}
                          alt=""
                          className="w-4 h-4 object-contain shrink-0 opacity-90"
                          onError={(e) => {
                            (e.currentTarget as HTMLImageElement).style.display = 'none';
                          }}
                        />
                      ))}
                    <span className={`truncate max-w-[140px] ${nameColor}`}>{r.name}</span>
                    {r.towing && (
                      <span
                        className={`px-1 rounded text-[9px] font-bold ${
                          isLight ? 'bg-rose-100 text-rose-700' : 'bg-rose-500/20 text-rose-300'
                        }`}
                      >
                        TOW
                      </span>
                    )}
                    {r.in_pit && !r.towing && (
                      <span
                        className={`px-1 rounded text-[9px] font-bold ${
                          isLight ? 'bg-sky-100 text-sky-700' : 'bg-sky-500/20 text-sky-300'
                        }`}
                      >
                        PIT
                      </span>
                    )}
                    {r.meatball && (
                      <span
                        className="w-2.5 h-2.5 rounded-full bg-orange-500 ring-1 ring-white/70 shrink-0"
                        title="Meatball"
                      />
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
                      theme={theme}
                    />
                  </td>
                )}
                <td className="py-1.5 text-right text-app-secondary font-medium">{gapStr}</td>
                {!compact && <td className="py-1.5 text-right text-app-secondary">{r.last}</td>}
                <td className="py-1.5 pr-2 text-right">
                  <span className="inline-flex items-center justify-end gap-1">
                    <span
                      className={`inline-flex items-center justify-center w-3.5 h-3.5 rounded-full border text-[8px] font-bold ${tireCls}`}
                    >
                      {tireKey === 'D' ? 'S' : tireKey}
                    </span>
                    <span className="text-app-muted text-[10.5px]">L{r.stint}</span>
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
