import React, { useEffect, useRef, useState } from 'react';
import {
  CloudRain,
  Droplets,
  Flame,
  Flag,
  Radio,
  Send,
  Wind,
  Wrench,
  XCircle,
} from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { ApexState, ThemeMode, TireCorner } from '../types/telemetry';
import { CarSilhouette } from '../components/CarSilhouette';
import { InputsCanvas } from '../components/InputsCanvas';
import { StandingsTable } from '../components/StandingsTable';
import { TrackMapCanvas } from '../components/TrackMapCanvas';

const QUICK_PROMPTS: Array<{ label: string; prompt: string }> = [
  { label: 'Resumo', prompt: 'Resumo da corrida' },
  { label: 'Fuel', prompt: 'Quanto combustível?' },
  { label: 'Box?', prompt: 'O que tá no box?' },
  { label: 'Pneus', prompt: 'Como estão os pneus?' },
];

const CHAT_MACROS: Array<{ macro: number; label: string }> = [
  { macro: 1, label: 'Box #1' },
  { macro: 2, label: 'Sai #2' },
  { macro: 3, label: 'Esq #3' },
  { macro: 4, label: 'Dir #4' },
  { macro: 5, label: 'Desc #5' },
  { macro: 6, label: 'Obrig #6' },
];

function fmtLap(sec: number | null | undefined): string {
  if (!sec || sec <= 0) return '-:--.---';
  const mins = Math.floor(sec / 60);
  const rem = sec - mins * 60;
  return `${mins}:${rem.toFixed(3).padStart(6, '0')}`;
}

export const TireCell: React.FC<{
  label: string;
  corner: TireCorner;
  compound: string;
  compact?: boolean;
  estimatedWearPct?: number;
  stintLaps?: number;
}> = ({ label, corner, compound, compact = false, estimatedWearPct, stintLaps = 0 }) => {
  const isWet = compound === 'W';
  const rawPitWear = corner.last_pit_wear_pct;
  const useEstimated =
    typeof estimatedWearPct === 'number' &&
    Number.isFinite(estimatedWearPct) &&
    (rawPitWear === null || (stintLaps >= 1 && rawPitWear >= 99.5 && estimatedWearPct < 99));
  const wear = useEstimated ? Math.round(estimatedWearPct) : rawPitWear;
  const wearTitle = useEstimated
    ? 'Estimativa por voltas/ritmo do stint — o iRacing só atualiza a leitura oficial dos pneus ao parar no box.'
    : rawPitWear !== null
    ? 'Última leitura oficial medida no box (a SDK do iRacing não atualiza desgaste ao vivo na pista).'
    : 'Aguardando leitura oficial no box ou voltas do stint.';
  const wearColor =
    wear === null
      ? 'var(--border-strong)'
      : wear >= 65
      ? 'var(--accent-good)'
      : wear >= 35
      ? 'var(--accent-warn)'
      : 'var(--accent-bad)';

  return (
    <div
      className={`panel-inset flex flex-col min-w-0 ${
        compact ? 'px-2 py-1 gap-0.5' : 'h-full justify-between px-2.5 py-2 2xl:px-3 2xl:py-2.5 gap-1'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-[0.625rem] 2xl:text-[0.68rem] font-bold tracking-wider text-app-muted">{label}</span>
        <span
          className="w-2 h-2 2xl:w-2.5 2xl:h-2.5 rounded-full"
          style={{ background: isWet ? 'var(--accent-sky)' : '#f43f5e' }}
          title={isWet ? 'Chuva' : 'Seco'}
        />
      </div>
      <div
        className={`${
          compact ? 'text-base' : 'text-[1.1rem] 2xl:text-[1.5rem]'
        } font-bold tabular text-app-primary leading-tight`}
      >
        {corner.cold_pressure_bar !== null ? corner.cold_pressure_bar.toFixed(2) : '--'}
        <span className="text-[0.6rem] 2xl:text-[0.7rem] text-app-muted font-medium ml-0.5">bar</span>
      </div>
      <div className={`${compact ? 'text-[0.68rem]' : 'text-[0.7rem] 2xl:text-sm'} font-medium tabular text-app-secondary flex justify-between leading-tight`}>
        <span>{corner.last_pit_temp_c !== null ? `${corner.last_pit_temp_c}°C` : '--°C'}</span>
        <span style={{ color: wear !== null ? wearColor : 'var(--text-muted)' }} title={wearTitle}>
          {wear !== null ? (useEstimated ? `~${wear}% est.` : `${wear}%`) : '--%'}
        </span>
      </div>
      <div className={`${compact ? 'h-1' : 'h-1.5 2xl:h-2'} rounded-full overflow-hidden`} style={{ background: 'var(--bg-hover)' }}>
        <div
          className="h-full rounded-full"
          style={{
            width: `${wear !== null ? Math.max(4, Math.min(100, wear)) : 0}%`,
            background: wearColor,
          }}
        />
      </div>
    </div>
  );
};

export const PitWallView: React.FC<{
  state: ApexState | null;
  theme: ThemeMode;
  subscribeFast: (cb: FastSubscriber) => () => void;
  onSendCommand: (text: string) => Promise<unknown>;
  onPitAction: (payload: Record<string, unknown>) => Promise<unknown>;
  requestedSubView?: string | null;
  navSeq?: number;
}> = ({ state, theme, subscribeFast, onSendCommand, onPitAction, requestedSubView, navSeq }) => {
  const [rightTab, setRightTab] = useState<'standings' | 'relative' | 'map'>('standings');
  const [cmdText, setCmdText] = useState('');
  const [sending, setSending] = useState(false);
  const feedScrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (requestedSubView === 'standings' || requestedSubView === 'relative' || requestedSubView === 'map') {
      setRightTab(requestedSubView);
    }
  }, [requestedSubView, navSeq]);

  const feed = state?.feed ?? [];
  const lastFeedKey =
    feed.length > 0 ? `${feed.length}-${feed[feed.length - 1].time}-${feed[feed.length - 1].text.slice(0, 24)}` : '0';
  useEffect(() => {
    const el = feedScrollRef.current;
    if (!el) return;
    const raf = window.requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight;
    });
    return () => window.cancelAnimationFrame(raf);
  }, [lastFeedKey]);

  const isConnected = Boolean(state?.session.connected);

  const submitCommand = async (raw?: string) => {
    if (!isConnected) return;
    const txt = (raw ?? cmdText).trim();
    if (!txt || sending) return;
    if (!raw) setCmdText('');
    setSending(true);
    try {
      await onSendCommand(txt);
    } finally {
      setSending(false);
    }
  };

  const diag = state?.diagnostics;
  const fuel = state?.fuel;
  const timing = state?.timing;
  const tires = state?.tires;
  const pit = state?.pit;
  const sched = pit?.scheduled;
  const weather = state?.weather;
  const sess = state?.session;
  const proj = pit?.exit_projection;

  const delta = timing?.delta_best_sec ?? null;
  const deltaPositive = delta !== null && delta > 0;
  const deltaPct = delta === null ? 50 : Math.max(4, Math.min(96, 50 + (delta / 2.0) * 46));

  const fuelHistory = fuel?.history ?? [];
  const maxFuel = Math.max(10, fuel?.max_capacity_l ?? 100, ...fuelHistory.map((p) => p.fuel_l));
  const fuelPct = fuel ? Math.max(0, Math.min(100, (fuel.level_l / Math.max(1, fuel.max_capacity_l || 100)) * 100)) : 0;

  const extraBadges: string[] = [];
  if (diag?.tc_level !== null && diag?.tc_level !== undefined) extraBadges.push(`TC ${diag.tc_level}`);
  if (diag?.abs_level !== null && diag?.abs_level !== undefined) extraBadges.push(`ABS ${diag.abs_level}`);
  if (diag?.ers_battery_pct !== null && diag?.ers_battery_pct !== undefined) extraBadges.push(`ERS ${diag.ers_battery_pct}%`);
  if (diag?.engine_warnings?.length) extraBadges.push(...diag.engine_warnings);

  const boxSummaryParts: string[] = [];
  if (sched?.has_any_service) {
    if (sched.fuel_enabled) boxSummaryParts.push(`${sched.fuel_liters.toFixed(0)}L`);
    if (sched.tires.length && sched.tires_summary) boxSummaryParts.push(sched.tires_summary);
    if (sched.windshield_tearoff) boxSummaryParts.push('Vidro');
    if (sched.fast_repair) boxSummaryParts.push('Fast Repair');
  }
  const boxSummaryText = boxSummaryParts.length > 0 ? `Box: ${boxSummaryParts.join(' · ')}` : 'Box: vazio';

  const emptyCorner: TireCorner = { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null };

  return (
    <div className="min-h-full lg:h-full grid grid-cols-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1fr)] gap-2 2xl:gap-3 min-w-0">
      <div className="lg:col-span-4 flex flex-col gap-2 2xl:gap-2.5 min-h-0 lg:overflow-hidden min-w-0">
        <section className="panel-card p-2 2xl:p-3 flex-[4_1_0%] min-h-[168px] max-h-[340px] 2xl:max-h-[400px] overflow-hidden flex flex-col gap-1.5 2xl:gap-2">
          <div className="flex items-center justify-between gap-2 shrink-0">
            <span className="panel-label">Carro & Inputs</span>
            <div className="flex items-center gap-1.5">
              {extraBadges.slice(0, 3).map((b) => (
                <span
                  key={b}
                  className="px-1.5 py-[2px] rounded panel-inset text-[0.6rem] 2xl:text-[0.65rem] font-semibold tabular text-app-secondary leading-none"
                >
                  {b}
                </span>
              ))}
              <span className="text-[0.65rem] 2xl:text-[0.68rem] font-semibold tabular" style={{ color: 'var(--accent-good)' }}>
                30 Hz
              </span>
            </div>
          </div>
          <InputsCanvas subscribeFast={subscribeFast} theme={theme} />
          <div className="grid grid-cols-3 gap-1.5 2xl:gap-2 pt-1 2xl:pt-1.5 border-t border-app shrink-0">
            <div className="panel-inset px-2 py-1 2xl:px-2.5 2xl:py-1.5">
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted leading-tight">Água</div>
              <div className="text-xs 2xl:text-base font-bold tabular text-app-primary leading-tight">
                {diag?.water_temp_c !== null && diag?.water_temp_c !== undefined
                  ? `${diag.water_temp_c.toFixed(0)}°C`
                  : '--'}
              </div>
            </div>
            <div className="panel-inset px-2 py-1 2xl:px-2.5 2xl:py-1.5">
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted leading-tight">Óleo</div>
              <div className="text-xs 2xl:text-base font-bold tabular text-app-primary leading-tight">
                {diag?.oil_temp_c !== null && diag?.oil_temp_c !== undefined
                  ? `${diag.oil_temp_c.toFixed(0)}°C`
                  : '--'}
              </div>
            </div>
            <div className="panel-inset px-2 py-1 2xl:px-2.5 2xl:py-1.5">
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted leading-tight">Freio</div>
              <div className="text-xs 2xl:text-base font-bold tabular leading-tight" style={{ color: 'var(--accent-sky)' }}>
                {diag?.brake_bias_pct !== null && diag?.brake_bias_pct !== undefined
                  ? `${diag.brake_bias_pct.toFixed(1)}%`
                  : '--'}
              </div>
            </div>
          </div>
          {((diag?.pit_repair_left_sec ?? 0) > 0 || (diag?.pit_opt_repair_left_sec ?? 0) > 0) && (
            <div
              className="px-2 py-1 rounded-lg border text-[0.7rem] font-medium flex items-center gap-1.5 tabular shrink-0"
              style={{
                background: 'var(--accent-bad-soft)',
                borderColor: 'var(--accent-bad-border)',
                color: 'var(--accent-bad)',
              }}
            >
              <Wrench className="w-3 h-3 shrink-0" />
              <span>
                Reparo: obr. {diag?.pit_repair_left_sec ?? 0}s · opc. {diag?.pit_opt_repair_left_sec ?? 0}s
              </span>
            </div>
          )}
        </section>

        <section className="panel-card p-2.5 2xl:p-3 flex-[5_1_0%] min-h-[188px] flex flex-col gap-2 overflow-hidden">
          <div className="flex items-center justify-between shrink-0">
            <span className="panel-label">Pneus · Stint {tires?.stint_laps ?? 0}v</span>
            <span className="text-[0.65rem] 2xl:text-[0.7rem] font-semibold text-app-muted uppercase">
              {tires?.wear_level ?? 'baixo'} · {tires?.compound === 'W' ? 'CHUVA' : 'SECO'}
            </span>
          </div>
          <div className="flex-1 min-h-0 w-full max-h-[320px] my-auto grid grid-cols-[minmax(0,1fr)_minmax(72px,0.72fr)_minmax(0,1fr)] 2xl:grid-cols-[minmax(0,1fr)_minmax(96px,0.75fr)_minmax(0,1fr)] gap-2 2xl:gap-2.5 items-stretch">
            <div className="grid grid-rows-2 gap-2 2xl:gap-2.5 min-w-0 h-full min-h-0">
              <TireCell
                label="FL"
                corner={tires?.fl ?? emptyCorner}
                compound={tires?.compound ?? 'D'}
                estimatedWearPct={tires?.estimated_wear_pct}
                stintLaps={tires?.stint_laps ?? 0}
              />
              <TireCell
                label="RL"
                corner={tires?.rl ?? emptyCorner}
                compound={tires?.compound ?? 'D'}
                estimatedWearPct={tires?.estimated_wear_pct}
                stintLaps={tires?.stint_laps ?? 0}
              />
            </div>
            <div className="flex items-center justify-center h-full min-h-0 py-1">
              <CarSilhouette
                category={sess?.car_category ?? 'gt'}
                repairRequiredSec={diag?.pit_repair_left_sec ?? 0}
                repairOptionalSec={diag?.pit_opt_repair_left_sec ?? 0}
                meatball={Boolean(sess?.active_flags?.includes('repair'))}
                theme={theme}
                size="fluid"
              />
            </div>
            <div className="grid grid-rows-2 gap-2 2xl:gap-2.5 min-w-0 h-full min-h-0">
              <TireCell
                label="FR"
                corner={tires?.fr ?? emptyCorner}
                compound={tires?.compound ?? 'D'}
                estimatedWearPct={tires?.estimated_wear_pct}
                stintLaps={tires?.stint_laps ?? 0}
              />
              <TireCell
                label="RR"
                corner={tires?.rr ?? emptyCorner}
                compound={tires?.compound ?? 'D'}
                estimatedWearPct={tires?.estimated_wear_pct}
                stintLaps={tires?.stint_laps ?? 0}
              />
            </div>
          </div>
        </section>

        <section className="panel-card p-2 2xl:p-3 shrink-0 flex flex-col gap-1 2xl:gap-2">
          <div className="flex items-center justify-between">
            <span className="panel-label">Ritmo & Delta</span>
            <span
              className="text-sm 2xl:text-lg font-bold tabular"
              style={{
                color:
                  delta === null
                    ? 'var(--text-muted)'
                    : deltaPositive
                    ? 'var(--accent-bad)'
                    : 'var(--accent-good)',
              }}
            >
              {delta === null ? '--.---s' : `${delta > 0 ? '+' : ''}${delta.toFixed(3)}s`}
            </span>
          </div>

          <div className="relative h-2 2xl:h-2.5 rounded-full overflow-hidden" style={{ background: 'var(--bg-hover)' }}>
            <div className="absolute left-1/2 top-0 bottom-0 w-px z-10" style={{ background: 'var(--border-strong)' }} />
            {delta !== null && (
              <div
                className="absolute top-0 bottom-0"
                style={{
                  background: deltaPositive ? '#ef4444' : '#10b981',
                  left: deltaPositive ? '50%' : `${deltaPct}%`,
                  width: `${Math.abs(deltaPct - 50)}%`,
                }}
              />
            )}
          </div>

          <div className="grid grid-cols-2 gap-2 pt-1 2xl:pt-1.5 border-t border-app">
            <div>
              <div className="text-[0.6rem] 2xl:text-[0.65rem] uppercase tracking-wider text-app-muted">Última</div>
              <div className="text-base 2xl:text-[1.45rem] font-bold tabular text-app-primary leading-tight">
                {timing?.last_lap_str ?? '-:--.---'}
              </div>
            </div>
            <div className="text-right">
              <div className="text-[0.6rem] 2xl:text-[0.65rem] uppercase tracking-wider text-app-muted">Melhor</div>
              <div className="text-base 2xl:text-[1.45rem] font-bold tabular leading-tight" style={{ color: 'var(--accent-sky)' }}>
                {timing?.best_lap_str ?? '-:--.---'}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between text-[0.7rem] 2xl:text-xs text-app-muted tabular">
            <span>
              Ótimo:{' '}
              <strong
                style={{
                  color:
                    timing?.delta_opt_sec !== null && timing?.delta_opt_sec !== undefined
                      ? timing.delta_opt_sec > 0
                        ? 'var(--accent-bad)'
                        : 'var(--accent-good)'
                      : 'var(--text-secondary)',
                }}
              >
                {timing?.delta_opt_sec !== null && timing?.delta_opt_sec !== undefined
                  ? `${timing.delta_opt_sec > 0 ? '+' : ''}${timing.delta_opt_sec.toFixed(3)}s`
                  : '--'}
              </strong>
            </span>
            <span>
              V <strong className="text-app-primary">{sess?.lap ?? 0}</strong> ·{' '}
              <strong className="text-app-secondary">{sess?.incidents ?? 0}x</strong>
            </span>
          </div>
        </section>
      </div>

      <div className="lg:col-span-4 flex flex-col gap-2 2xl:gap-2.5 min-h-0 lg:overflow-hidden min-w-0">
        <section className="panel-card p-2 2xl:p-3 flex flex-col gap-1.5 2xl:gap-2 shrink-0">
          <div className="flex items-center justify-between">
            <span className="panel-label flex items-center gap-1.5">
              <Flame className="w-3.5 h-3.5" style={{ color: 'var(--accent-warn)' }} /> Combustível
            </span>
            {fuel?.auto_fuel?.enabled && (
              <span
                className="px-1.5 py-0.5 rounded text-[0.6rem] font-bold border"
                style={{
                  background: 'var(--accent-good-soft)',
                  borderColor: 'var(--accent-good-border)',
                  color: 'var(--accent-good)',
                }}
              >
                AUTO-FUEL
              </span>
            )}
          </div>

          <div className="grid grid-cols-4 gap-1.5 2xl:gap-2 items-end">
            <div>
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted">Tanque</div>
              <div className="text-lg 2xl:text-[1.75rem] font-bold tabular text-app-primary leading-tight">
                {fuel ? fuel.level_l.toFixed(1) : '--'}
                <span className="text-[0.65rem] 2xl:text-xs font-normal text-app-muted ml-0.5">L</span>
              </div>
            </div>
            <div>
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted">Autonomia</div>
              <div
                className="text-lg 2xl:text-[1.75rem] font-bold tabular leading-tight"
                style={{ color: 'var(--accent-sky)' }}
              >
                {fuel?.laps_remaining !== null && fuel?.laps_remaining !== undefined
                  ? fuel.laps_remaining.toFixed(1)
                  : '--'}
                <span className="text-[0.65rem] 2xl:text-xs font-normal text-app-muted ml-0.5">v</span>
              </div>
            </div>
            <div>
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted">Margem</div>
              <div
                className="text-sm 2xl:text-lg font-bold tabular leading-tight"
                style={{
                  color:
                    fuel?.margin_laps !== null && fuel?.margin_laps !== undefined
                      ? fuel.margin_laps >= 0
                        ? 'var(--accent-good)'
                        : 'var(--accent-bad)'
                      : 'var(--text-muted)',
                }}
              >
                {fuel?.margin_laps !== null && fuel?.margin_laps !== undefined
                  ? `${fuel.margin_laps >= 0 ? '+' : ''}${fuel.margin_laps.toFixed(1)}v`
                  : '--'}
              </div>
            </div>
            <div className="text-right">
              <div className="text-[0.6rem] 2xl:text-[0.65rem] text-app-muted">Média/v</div>
              <div className="text-sm 2xl:text-lg font-bold tabular text-app-secondary leading-tight">
                {fuel?.avg_per_lap_l !== null && fuel?.avg_per_lap_l !== undefined
                  ? `${fuel.avg_per_lap_l.toFixed(2)}L`
                  : '--'}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="h-1.5 2xl:h-2 flex-1 rounded-full overflow-hidden" style={{ background: 'var(--bg-hover)' }}>
              <div
                className="h-full rounded-full"
                style={{
                  width: `${fuelPct}%`,
                  background:
                    fuel?.laps_remaining !== null && fuel?.laps_remaining !== undefined && fuel.laps_remaining <= 1.5
                      ? 'var(--accent-bad)'
                      : fuel?.laps_remaining !== null && fuel?.laps_remaining !== undefined && fuel.laps_remaining <= 3.0
                      ? 'var(--accent-warn)'
                      : 'var(--accent-sky)',
                }}
              />
            </div>
            {fuelHistory.length >= 2 && (
              <svg viewBox="0 0 100 18" className="w-16 2xl:w-20 h-3.5 2xl:h-4 shrink-0 overflow-visible">
                <polyline
                  fill="none"
                  stroke={theme === 'light' ? '#0284c7' : '#38bdf8'}
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  points={fuelHistory
                    .map((p, i) => {
                      const x = (i / (fuelHistory.length - 1)) * 100;
                      const y = 16 - (p.fuel_l / maxFuel) * 14;
                      return `${x},${y}`;
                    })
                    .join(' ')}
                />
              </svg>
            )}
          </div>
        </section>

        <section className="panel-card p-2 2xl:p-3 flex-1 flex flex-col gap-1.5 2xl:gap-2 min-h-0 overflow-hidden">
          <div className="flex items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="w-6 h-6 2xl:w-7 2xl:h-7 rounded-lg border flex items-center justify-center shrink-0"
                style={{
                  background: 'var(--accent-sky-soft)',
                  borderColor: 'var(--accent-sky-border)',
                  color: 'var(--accent-sky)',
                }}
              >
                <Radio className="w-3.5 h-3.5" />
              </span>
              <div className="min-w-0">
                <div className="text-xs 2xl:text-sm font-semibold text-app-primary leading-tight">Rádio do Engenheiro</div>
                <div className="text-[0.625rem] 2xl:text-[0.68rem] text-app-muted truncate">
                  {state?.voice.active_stt_engine === 'groq_whisper'
                    ? 'groq whisper'
                    : state?.voice.active_stt_engine === 'google'
                    ? 'google stt'
                    : 'whisper local'}{' '}
                  · {state?.voice.tts_provider ?? 'piper'}
                  {state?.voice.ptt_binding ? ` · PTT: ${state.voice.ptt_formatted}` : ''}
                </div>
              </div>
            </div>
            <span
              className="px-2 py-0.5 rounded-full text-[0.625rem] font-bold border shrink-0"
              style={
                !isConnected
                  ? {
                      background: 'var(--bg-tile)',
                      borderColor: 'var(--border-app)',
                      color: 'var(--text-muted)',
                    }
                  : state?.voice.is_speaking
                  ? {
                      background: 'var(--accent-sky-soft)',
                      borderColor: 'var(--accent-sky-border)',
                      color: 'var(--accent-sky)',
                    }
                  : state?.voice.enabled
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
              {!isConnected
                ? 'EM ESPERA'
                : state?.voice.is_speaking
                ? 'FALANDO'
                : state?.voice.status === 'ptt_recording'
                ? 'PTT ATIVO'
                : state?.voice.enabled
                ? 'ESCUTANDO'
                : 'PAUSADO'}
            </span>
          </div>

          <div
            ref={feedScrollRef}
            className={`flex-1 overflow-y-auto flex flex-col gap-1.5 2xl:gap-2 pr-1 min-h-0 pt-1.5 border-t border-app ${
              feed.length <= 2 ? 'justify-end' : ''
            }`}
          >
            {feed.length === 0 ? (
              <div className="my-auto flex flex-col items-center justify-center text-center px-3 py-1">
                <div className="text-xs 2xl:text-sm font-medium text-app-secondary mb-0.5">
                  {isConnected ? 'Pronto no rádio, piloto.' : 'Simulador em espera'}
                </div>
                <div className="text-[0.68rem] 2xl:text-xs text-app-muted max-w-xs">
                  {isConnected
                    ? 'Chame “Apex” ou “Engenheiro”, segure seu PTT ou use um atalho abaixo.'
                    : 'Entre em uma sessão no iRacing (ou abra no modo Mock) para conversar com o engenheiro.'}
                </div>
              </div>
            ) : (
              feed.map((item, idx) => {
                const isPilot = item.kind === 'pilot';
                const isPit = item.kind === 'pit';
                return (
                  <div
                    key={`${item.time}-${idx}`}
                    className={`animate-msg-enter flex shrink-0 ${isPilot ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className="max-w-[92%] rounded-xl px-2.5 py-1.5 2xl:px-3 2xl:py-2 text-xs 2xl:text-sm leading-snug 2xl:leading-relaxed border"
                      style={
                        isPilot
                          ? {
                              background: 'var(--accent-sky-soft)',
                              borderColor: 'var(--accent-sky-border)',
                              color: 'var(--text-primary)',
                            }
                          : isPit
                          ? {
                              background: 'var(--accent-warn-soft)',
                              borderColor: 'var(--accent-warn-border)',
                              color: 'var(--text-primary)',
                            }
                          : {
                              background: 'var(--bg-tile)',
                              borderColor: 'var(--border-app)',
                              color: 'var(--text-primary)',
                            }
                      }
                    >
                      <div className="flex items-center gap-2 mb-0.5 text-[0.6rem] font-semibold tracking-wider text-app-muted">
                        <span>{item.tag}</span>
                        <span className="tabular">{item.time}</span>
                      </div>
                      <div>{item.text}</div>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          <div className="grid grid-cols-4 gap-1 2xl:gap-1.5 shrink-0">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q.label}
                onClick={() => submitCommand(q.prompt)}
                disabled={!isConnected || sending}
                className="chip-btn px-1.5 py-1 2xl:py-1.5 rounded-lg text-[0.68rem] 2xl:text-xs font-medium whitespace-nowrap disabled:opacity-45 disabled:cursor-not-allowed"
                title={isConnected ? q.prompt : 'Aguardando sessão do iRacing'}
              >
                {q.label}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitCommand();
            }}
            className="flex items-center gap-1.5 min-w-0 shrink-0"
          >
            <input
              type="text"
              value={cmdText}
              onChange={(e) => setCmdText(e.target.value)}
              disabled={!isConnected}
              placeholder={isConnected ? 'Pergunte ao Apex ou peça box...' : 'Aguardando sessão do iRacing (chat bloqueado)...'}
              className="input-field flex-1 min-w-0 h-8 2xl:h-9 px-2.5 2xl:px-3 rounded-xl text-xs 2xl:text-sm disabled:opacity-55 disabled:cursor-not-allowed"
            />
            <button
              type="submit"
              disabled={!isConnected || sending || !cmdText.trim()}
              className="h-8 2xl:h-9 px-2.5 2xl:px-3 shrink-0 rounded-xl bg-sky-500 hover:bg-sky-400 text-white font-semibold text-xs flex items-center gap-1 transition disabled:bg-[var(--bg-hover)] disabled:text-[var(--text-muted)] disabled:border disabled:border-[var(--border-strong)] disabled:cursor-not-allowed"
            >
              <Send className="w-3.5 h-3.5" />
              Enviar
            </button>
          </form>
        </section>

        <section className="panel-card p-2 2xl:p-3 flex flex-col gap-1.5 2xl:gap-2 shrink-0">
          <div className="flex items-center justify-between gap-2 text-[0.68rem] 2xl:text-xs">
            <span className="panel-label shrink-0">Pit & Chat Rápido</span>
            <span className="text-app-muted truncate">{boxSummaryText}</span>
          </div>

          <div className="grid grid-cols-4 gap-1 2xl:gap-1.5">
            <button
              onClick={() => onPitAction({ action: 'fuel_auto' })}
              className="action-tile h-7 2xl:h-8 rounded-lg text-[0.7rem] 2xl:text-xs font-medium flex items-center justify-center gap-1"
            >
              <Droplets className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" style={{ color: 'var(--accent-sky)' }} />
              <span>Comb.</span>
            </button>
            <button onClick={() => onPitAction({ action: 'tires_all' })} className="action-tile h-7 2xl:h-8 rounded-lg text-[0.7rem] 2xl:text-xs font-medium">
              4 Pneus
            </button>
            <button onClick={() => onPitAction({ action: 'tires_front' })} className="action-tile h-7 2xl:h-8 rounded-lg text-[0.7rem] 2xl:text-xs font-medium">
              Diant.
            </button>
            <button
              onClick={() => onPitAction({ action: 'box_this_lap' })}
              className="h-7 2xl:h-8 rounded-lg border text-[0.7rem] 2xl:text-xs font-semibold flex items-center justify-center gap-1 transition active:scale-95"
              style={{
                background: 'var(--accent-bad-soft)',
                borderColor: 'var(--accent-bad-border)',
                color: 'var(--accent-bad)',
              }}
            >
              <Flag className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" /> Box
            </button>
            <button onClick={() => onPitAction({ action: 'tires_none' })} className="action-tile h-7 2xl:h-8 rounded-lg text-[0.68rem] 2xl:text-xs font-medium whitespace-nowrap">
              Sem Pneu
            </button>
            <button onClick={() => onPitAction({ action: 'windshield' })} className="action-tile h-7 2xl:h-8 rounded-lg text-[0.7rem] 2xl:text-xs font-medium">
              Vidro
            </button>
            <button
              onClick={() => onPitAction({ action: 'fast_repair' })}
              className="action-tile h-7 2xl:h-8 rounded-lg text-[0.7rem] 2xl:text-xs font-medium flex items-center justify-center gap-1"
            >
              <Wrench className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" style={{ color: 'var(--accent-warn)' }} /> FR
            </button>
            <button
              onClick={() => onPitAction({ action: 'clear' })}
              className="action-tile h-7 2xl:h-8 rounded-lg text-[0.7rem] 2xl:text-xs font-medium flex items-center justify-center gap-1"
            >
              <XCircle className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" /> Limpar
            </button>
          </div>

          <div className="grid grid-cols-6 gap-1 pt-1 2xl:pt-1.5 border-t border-app">
            {CHAT_MACROS.map((m) => (
              <button
                key={m.macro}
                onClick={() => onPitAction({ action: 'chat', macro: m.macro })}
                className="chip-btn h-6 2xl:h-7 rounded-md text-[0.625rem] 2xl:text-[0.68rem] font-medium whitespace-nowrap px-0.5"
              >
                {m.label}
              </button>
            ))}
          </div>
        </section>

        <section className="panel-card p-2 px-2.5 2xl:p-2.5 2xl:px-3 flex flex-col gap-1 shrink-0">
          <span className="panel-label">Direção de Prova</span>
          <div className="overflow-y-auto space-y-0.5 2xl:space-y-1 pr-1 h-[48px] 2xl:h-[76px]">
            {(state?.race_control ?? []).length === 0 ? (
              <div className="text-xs text-app-muted">Sem eventos registrados.</div>
            ) : (
              [...(state?.race_control ?? [])].reverse().slice(0, 12).map((ev, i) => (
                <div key={`${ev.time}-${i}`} className="flex items-center gap-2 text-[0.68rem] 2xl:text-xs leading-snug tabular">
                  <span className="text-app-muted shrink-0">{ev.time}</span>
                  <span className="text-app-secondary truncate">{ev.text}</span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      <div className="lg:col-span-4 flex flex-col gap-2 2xl:gap-2.5 min-h-0 lg:overflow-hidden min-w-0">
        <section className="panel-card p-2 2xl:p-3 flex-1 flex flex-col gap-1.5 2xl:gap-2 min-h-0 overflow-hidden">
          <div className="flex items-center justify-between gap-2 shrink-0">
            <span className="panel-label">Pista & Grid</span>
            <div className="flex p-0.5 rounded-lg panel-inset">
              {(['standings', 'relative', 'map'] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setRightTab(t)}
                  className="px-2.5 py-1 rounded-md text-[0.68rem] font-bold uppercase tracking-wider transition"
                  style={
                    rightTab === t
                      ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                      : { color: 'var(--text-muted)' }
                  }
                >
                  {t === 'standings' ? 'Grid' : t === 'relative' ? 'Relative' : 'Mapa'}
                </button>
              ))}
            </div>
          </div>

          <div key={rightTab} className="flex-1 min-h-0 overflow-hidden animate-view-enter">
            {rightTab === 'map' ? (
              <TrackMapCanvas
                points={state?.track_map_points ?? null}
                rivals={state?.relative?.length ? state.relative : state?.standings ?? []}
                pitExit={proj ?? null}
                theme={theme}
                subscribeFast={subscribeFast}
                recordingProgress={state?.track_map_progress ?? 0}
              />
            ) : (
              <StandingsTable
                rows={rightTab === 'relative' ? state?.relative ?? [] : state?.standings ?? []}
                mode={rightTab}
                compact
                theme={theme}
              />
            )}
          </div>
        </section>

        <div className="hidden 2xl:grid grid-cols-2 gap-2.5 shrink-0 h-[252px]">
          <section className="panel-card p-3 flex flex-col gap-1.5 min-h-0 min-w-0">
            <div className="flex items-center justify-between gap-1 shrink-0">
              <span className="panel-label">Mapa</span>
              {proj?.projected_position ? (
                <span
                  className="text-[0.64rem] font-bold tabular whitespace-nowrap shrink-0"
                  style={{ color: proj.traffic_status === 'TRÁFEGO' ? 'var(--accent-warn)' : 'var(--accent-good)' }}
                >
                  P{proj.projected_position} · {proj.traffic_status === 'TRÁFEGO' ? 'Tráfego' : 'Limpo'}
                </span>
              ) : (
                <span className="text-[0.65rem] text-app-muted">Ao vivo</span>
              )}
            </div>
            <div className="flex-1 min-h-0 panel-inset p-1.5 flex items-center justify-center">
              <TrackMapCanvas
                points={state?.track_map_points ?? null}
                rivals={state?.relative?.length ? state.relative : state?.standings ?? []}
                pitExit={proj ?? null}
                theme={theme}
                subscribeFast={subscribeFast}
                recordingProgress={state?.track_map_progress ?? 0}
              />
            </div>
          </section>

          <section className="panel-card p-3 flex flex-col gap-2 min-h-0 min-w-0 justify-between">
            <div className="flex items-center justify-between gap-1 shrink-0">
              <span className="panel-label flex items-center gap-1">
                <CloudRain className="w-3.5 h-3.5" style={{ color: 'var(--accent-sky)' }} /> Pista & Sessão
              </span>
              <span className="text-[0.68rem] font-semibold tabular text-app-secondary">
                {sess?.position ? `P${sess.position}/${sess.total_cars}` : '--'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              <div className="panel-inset px-2.5 py-1.5">
                <div className="text-[0.625rem] text-app-muted">Pista / Ar</div>
                <div className="text-sm font-bold tabular text-app-primary">
                  {weather ? `${weather.track_temp_c.toFixed(0)}° / ${weather.air_temp_c.toFixed(0)}°` : '--'}
                </div>
              </div>
              <div className="panel-inset px-2.5 py-1.5">
                <div className="text-[0.625rem] text-app-muted">Chuva</div>
                <div className="text-sm font-bold tabular" style={{ color: 'var(--accent-sky)' }}>
                  {weather ? `${weather.precipitation_pct.toFixed(0)}%` : '--'}
                </div>
              </div>
              <div className="panel-inset px-2.5 py-1.5 flex items-center justify-between gap-1">
                <div className="min-w-0">
                  <div className="text-[0.625rem] text-app-muted">Vento</div>
                  <div className="text-sm font-bold tabular text-app-primary truncate">
                    {weather?.wind_vel_kph !== null && weather?.wind_vel_kph !== undefined
                      ? `${weather.wind_vel_kph.toFixed(0)} km/h`
                      : '--'}
                  </div>
                </div>
                <Wind className="w-3.5 h-3.5 text-app-muted shrink-0" />
              </div>
              <div className="panel-inset px-2.5 py-1.5">
                <div className="text-[0.625rem] text-app-muted">SOF · Inc</div>
                <div className="text-sm font-bold tabular text-app-primary truncate">
                  {sess?.sof_k ?? '--'} · {sess?.incidents ?? 0}x
                </div>
              </div>
            </div>

            <div className="pt-1 border-t border-app flex items-center justify-between text-xs tabular">
              <span className="text-app-muted truncate">{weather?.wetness ?? '--'}</span>
              <span
                className="font-bold shrink-0"
                style={{
                  color:
                    sess?.player_irating_delta !== null && sess?.player_irating_delta !== undefined
                      ? sess.player_irating_delta >= 0
                        ? 'var(--accent-good)'
                        : 'var(--accent-bad)'
                      : 'var(--text-muted)',
                }}
              >
                {sess?.player_irating_delta !== null && sess?.player_irating_delta !== undefined
                  ? `${sess.player_irating_delta >= 0 ? '+' : ''}${sess.player_irating_delta} iR`
                  : '-- iR'}
              </span>
            </div>

            {(timing?.recent_laps ?? []).length > 0 && (
              <div className="flex items-center justify-between text-[0.68rem] tabular text-app-secondary border-t border-app pt-1">
                <span className="text-app-muted">Últimas:</span>
                <div className="flex items-center gap-2 font-semibold">
                  {(timing?.recent_laps ?? []).slice(-2).map((sec, idx) => (
                    <span key={idx}>{fmtLap(sec)}</span>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};
