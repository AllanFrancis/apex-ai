import React from 'react';
import type { RivalRow, ThemeMode } from '../types/telemetry';
import { FlagBadge } from './FlagBadge';
import { LicensePill } from './LicensePill';
import { hasCap, compoundLabel, fmtLapCount, standingsGapCell } from '../config/format';

const TIRE_BADGE_DARK: Record<string, string> = {
  S: 'border-rose-500 text-rose-400',
  M: 'border-amber-400 text-amber-300',
  H: 'border-slate-200 text-slate-100',
  W: 'border-sky-400 text-sky-300',
  D: 'border-emerald-500 text-emerald-400',
};

const TIRE_BADGE_LIGHT: Record<string, string> = {
  S: 'border-rose-600 text-rose-700',
  M: 'border-amber-500 text-amber-700',
  H: 'border-slate-500 text-slate-700',
  W: 'border-sky-600 text-sky-700',
  D: 'border-emerald-600 text-emerald-700',
};

export const StandingsTable: React.FC<{
  rows: RivalRow[];
  mode: 'standings' | 'relative';
  compact?: boolean;
  theme?: ThemeMode;
  game: { capabilities?: string[] } | null;
}> = ({ rows, mode, compact = false, theme = 'dark', game }) => {
  // interface/so-mostra-o-que-o-jogo-tem
  const showRating = !compact && hasCap(game, 'rating');
  const showCountry = hasCap(game, 'country');
  const canTow = hasCap(game, 'towing');
  const canMeatball = hasCap(game, 'repair_flag');
  const isLight = theme === 'light';
  const tirePalette = isLight ? TIRE_BADGE_LIGHT : TIRE_BADGE_DARK;

  if (!rows.length) {
    return (
      <div className="py-10 text-center text-sm text-app-muted">
        Nenhum carro registrado na sessão ainda.
      </div>
    );
  }

  return (
    <div className="overflow-auto h-full pr-1">
      <table className="w-full border-collapse text-[0.8125rem] 2xl:text-[0.875rem] tabular">
        <thead
          className="sticky top-0 z-10 text-min uppercase tracking-wider text-app-muted border-b border-app"
          style={{ background: 'var(--bg-surface)' }}
        >
          <tr>
            <th className="py-1.5 pl-1.5 text-left w-6" title="Posição">P</th>
            <th className="py-1.5 text-left w-8" title="Número do carro">#</th>
            <th className="py-1.5 text-left">Piloto</th>
            {showRating && <th className="py-1.5 text-center w-36" title="Licença e iRating">Licença · iRating</th>}
            <th className="py-1.5 text-right w-12" title={mode === 'relative' ? 'Diferença para você, em segundos' : 'Diferença para o líder, em segundos'}>Gap</th>
            {!compact && <th className="py-1.5 text-right w-20">Última</th>}
            <th className="py-1.5 pr-1.5 text-right w-12" title="Pneu e voltas desde a última parada">Stint</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            // interface/vocabulario-de-piloto: o líder mostra a volta ("V12"); "L" é só litro
            const gapCell = standingsGapCell(r, mode);
            const gapStr = gapCell.text;
            const gapTitle = gapCell.title ?? undefined;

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
            const tire = compoundLabel(tireKey);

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
                <td className="py-1.5 pl-1.5 font-bold text-app-primary">{r.pos}</td>
                <td className="py-1.5">
                  <span
                    className="inline-block px-1 py-[1px] rounded text-min font-semibold text-app-secondary"
                    style={{ background: 'var(--bg-tile)' }}
                  >
                    {r.num}
                  </span>
                </td>
                <td className="py-1.5 min-w-0">
                  <div className="flex items-center gap-1 min-w-0">
                    {showCountry && <FlagBadge code={r.cc} />}
                    {r.logo &&
                      (isLight ? (
                        <span className="w-[16px] h-[16px] rounded-[3px] bg-slate-800 flex items-center justify-center shrink-0 p-[2px]">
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
                    <span className={`truncate max-w-[110px] xl:max-w-[155px] 2xl:max-w-[230px] ${nameColor}`}>{r.name}</span>
                    {canTow && r.towing && (
                      <span
                        className={`px-1 rounded text-min font-bold ${
                          isLight ? 'bg-rose-100 text-rose-700' : 'bg-rose-500/20 text-rose-300'
                        }`}
                      >
                        GUINCHO
                      </span>
                    )}
                    {r.in_pit && !(canTow && r.towing) && (
                      <span
                        className={`px-1 rounded text-min font-bold ${
                          isLight ? 'bg-sky-100 text-sky-700' : 'bg-sky-500/20 text-sky-300'
                        }`}
                      >
                        BOX
                      </span>
                    )}
                    {canMeatball && r.meatball && (
                      <span
                        className="w-2.5 h-2.5 rounded-full bg-orange-500 ring-1 ring-white/70 shrink-0"
                        title="Bandeira de reparo obrigatório (meatball)"
                      />
                    )}
                  </div>
                </td>
                {showRating && (
                  <td className="py-2 text-center">
                    <LicensePill
                      letter={r.lic_letter}
                      licStr={r.lic_str}
                      irK={r.ir_k}
                      irDelta={r.ir_delta}
                      theme={theme}
                    />
                  </td>
                )}
                <td className="py-2 text-right text-app-secondary font-semibold" title={gapTitle}>
                  {gapStr}
                </td>
                {!compact && <td className="py-2 text-right text-app-secondary">{r.last}</td>}
                <td className="py-2 pr-2 text-right">
                  <span className="inline-flex items-center justify-end gap-1">
                    <span
                      className={`inline-flex items-center justify-center min-w-4 h-4 px-0.5 rounded-full border text-min font-bold ${tireCls}`}
                      title={`Pneu: ${tire.full}`}
                    >
                      {tire.short}
                    </span>
                    <span className="text-app-muted text-[0.72rem]" title="Voltas no stint">
                      {fmtLapCount(r.stint)}
                    </span>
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
