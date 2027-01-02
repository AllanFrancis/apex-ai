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
import { VoicePhaseChip } from '../components/VoiceStatus';
import { VOICE_TONE_STYLES, voiceHowTo, voiceProblemText } from '../config/voiceState';
import { DiscardNote, ReplayButton, SystemNoticeLine } from '../components/RadioFeedExtras';
import { feedLabel, feedTypeOf, lastEngineerIndex } from '../config/radioFeed';
import { NoData, NoDataHint } from '../components/NoData';
import { EnergyChip } from '../components/EnergyChip';
import {
  BOX_CALL_BUTTON,
  CHAT_MACROS,
  DEMO_MODE_LABEL,
  PIT_BUTTONS,
  TIRE_CORNERS,
  TRACK_AIR_LABEL,
  UNITS,
  deltaMissingReason,
  fmtBrakeBias,
  fmtDelta,
  fmtFuelPerLap,
  fmtLapCount,
  fmtLapTime,
  fmtLaps,
  fmtLapsSigned,
  fmtLiters,
  fmtPercent,
  fmtTemp,
  fmtTrackAir,
  fmtWholeSeconds,
  fmtWind,
  fuelMissingHint,
  fuelMissingReason,
  lapMissingReason,
  hasCap,
  pitDisabledReason,
  pitInGameNote,
  rangeView,
  tireView,
  tireWearView,
  tiresSummaryLabel,
  gameName,
} from '../config/format';
import type { TireCornerKey } from '../config/format';

const QUICK_PROMPTS: Array<{ label: string; prompt: string }> = [
  { label: 'Resumo', prompt: 'Resumo da corrida' },
  { label: 'Combustível', prompt: 'Quanto combustível?' },
  { label: 'Box?', prompt: 'O que tá no box?' },
  { label: 'Pneus', prompt: 'Como estão os pneus?' },
];

const PIT_BUTTON_ICONS: Record<string, React.ReactNode> = {
  fuel_auto: <Droplets className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" style={{ color: 'var(--accent-sky)' }} />,
  fast_repair: <Wrench className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" style={{ color: 'var(--accent-warn)' }} />,
  clear: <XCircle className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" />,
};

/** Ordem dos botões na grade do Pit Wall; "call" é o botão vermelho de aviso. */
const PIT_GRID_ORDER = ['fuel_auto', 'tires_all', 'tires_front', 'call', 'tires_none', 'windshield', 'fast_repair', 'clear'];

export const TireCell: React.FC<{
  cornerKey: TireCornerKey;
  corner: TireCorner;
  compound: string;
  compact?: boolean;
}> = ({ cornerKey, corner, compound, compact = false }) => {
  // interface/energia-e-pneus-ao-vivo
  const { isWet, main, unit, temp, tempTitle } = tireView(corner, compound);
  // telemetria/desgaste-num-campo-so: leitura do box ou estimativa, já decidida no Python
  const wearView = tireWearView(corner);
  const wear = wearView.pct;
  const wearTitle = wearView.title;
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
        <span
          className="text-min font-bold tracking-wider text-app-muted"
          title={TIRE_CORNERS[cornerKey].full}
        >
          {TIRE_CORNERS[cornerKey].short}
        </span>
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
        {main}
        {unit && <span className="text-min 2xl:text-[0.7rem] text-app-muted font-medium ml-0.5">{unit}</span>}
      </div>
      <div className={`${compact ? 'text-min' : 'text-[0.7rem] 2xl:text-sm'} font-medium tabular text-app-secondary flex justify-between leading-tight`}>
        <span title={tempTitle}>{temp}</span>
        <span style={{ color: wear !== null ? wearColor : 'var(--text-muted)' }} title={wearTitle}>
          {wearView.text}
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
  const replayIdx = lastEngineerIndex(feed);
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

  const extraBadges: Array<{ text: string; title?: string }> = [];
  if (diag?.tc_level !== null && diag?.tc_level !== undefined)
    extraBadges.push({ text: `TC ${diag.tc_level}`, title: 'Nível do controle de tração' });
  if (diag?.abs_level !== null && diag?.abs_level !== undefined)
    extraBadges.push({ text: `ABS ${diag.abs_level}`, title: 'Nível do ABS (freio antitravamento)' });
  if (diag?.ers_battery_pct !== null && diag?.ers_battery_pct !== undefined)
    extraBadges.push({ text: `ERS ${fmtPercent(diag.ers_battery_pct)}`, title: 'Carga da bateria do sistema híbrido' });
  if (diag?.engine_warnings?.length) extraBadges.push(...diag.engine_warnings.map((text) => ({ text })));

  const boxSummaryParts: string[] = [];
  const menuLines = pit?.menu_lines;
  if (menuLines) {
    boxSummaryParts.push(...menuLines);
  } else if (sched?.has_any_service) {
    if (sched.fuel_enabled) boxSummaryParts.push(fmtLiters(sched.fuel_liters));
    if (sched.tires.length && sched.tires_summary) boxSummaryParts.push(tiresSummaryLabel(sched.tires_summary));
    if (sched.windshield_tearoff) boxSummaryParts.push('Para-brisa');
    if (sched.fast_repair) boxSummaryParts.push('Reparo rápido');
  }
  const boxSummaryText = boxSummaryParts.length > 0 ? `Box: ${boxSummaryParts.join(' · ')}` : 'Box: vazio';

  // interface/so-mostra-o-que-o-jogo-tem
  const boxNote = pitInGameNote(state);
  const showRating = hasCap(state, 'rating');
  const showIncidents = hasCap(state, 'incidents');
  const showRepair = hasCap(state, 'pit.repair_time');
  const range = rangeView(fuel);

  const emptyCorner: TireCorner = { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null };

  // interface/sem-dado-com-motivo e interface/botao-sem-acao-desabilitado
  const fuelCtx = {
    game: gameName(state),
    connected: isConnected,
    avg: fuel?.avg_per_lap_l,
    range: range.laps,
    margin: fuel?.margin_laps,
  };
  const fuelHint = fuelMissingHint(fuelCtx);
  const deltaReason = deltaMissingReason(delta, isConnected);
  const lastLapReason = lapMissingReason(timing?.last_lap_sec, isConnected);
  const bestLapReason = lapMissingReason(timing?.best_lap_sec, isConnected);
  const pitReason = (action: string) => pitDisabledReason(action, fuelCtx);

  return (
    <div className="min-h-full lg:h-full grid grid-cols-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1fr)] gap-2 2xl:gap-3 min-w-0">
      <div className="lg:col-span-4 flex flex-col gap-2 2xl:gap-2.5 min-h-0 lg:overflow-hidden min-w-0">
        <section className="panel-card p-2 2xl:p-3 flex-[4_1_0%] min-h-[168px] max-h-[340px] 2xl:max-h-[400px] overflow-hidden flex flex-col gap-1.5 2xl:gap-2">
          <div className="flex items-center justify-between gap-2 shrink-0">
            <span className="panel-label">Carro e comandos</span>
            <div className="flex items-center gap-1.5">
              {extraBadges.slice(0, 3).map((b) => (
                <span
                  key={b.text}
                  title={b.title}
                  className="px-1.5 py-[2px] rounded panel-inset text-min font-semibold tabular text-app-secondary leading-none"
                >
                  {b.text}
                </span>
              ))}
              <span
                className="text-min font-semibold tabular"
                style={{ color: 'var(--accent-good)' }}
                title="Pedais e volante atualizados 30 vezes por segundo"
              >
                30 Hz
              </span>
            </div>
          </div>
          <InputsCanvas subscribeFast={subscribeFast} theme={theme} />
          <div className="grid grid-cols-3 gap-1.5 2xl:gap-2 pt-1 2xl:pt-1.5 border-t border-app shrink-0">
            <div className="panel-inset px-2 py-1 2xl:px-2.5 2xl:py-1.5">
              <div className="text-min text-app-muted leading-tight">Água</div>
              <div className="text-xs 2xl:text-base font-bold tabular text-app-primary leading-tight">
                {fmtTemp(diag?.water_temp_c)}
              </div>
            </div>
            <div className="panel-inset px-2 py-1 2xl:px-2.5 2xl:py-1.5">
              <div className="text-min text-app-muted leading-tight">Óleo</div>
              <div className="text-xs 2xl:text-base font-bold tabular text-app-primary leading-tight">
                {fmtTemp(diag?.oil_temp_c)}
              </div>
            </div>
            <div className="panel-inset px-2 py-1 2xl:px-2.5 2xl:py-1.5">
              <div
                className="text-min text-app-muted leading-tight"
                title="Balanço de freio: quanto da frenagem vai para as rodas dianteiras"
              >
                Freio
              </div>
              <div className="text-xs 2xl:text-base font-bold tabular leading-tight" style={{ color: 'var(--accent-sky)' }}>
                {fmtBrakeBias(diag?.brake_bias_pct)}
              </div>
            </div>
          </div>
          {showRepair && ((diag?.pit_repair_left_sec ?? 0) > 0 || (diag?.pit_opt_repair_left_sec ?? 0) > 0) && (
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
                Reparo: obrigatório {fmtWholeSeconds(diag?.pit_repair_left_sec ?? 0)} · opcional{' '}
                {fmtWholeSeconds(diag?.pit_opt_repair_left_sec ?? 0)}
              </span>
            </div>
          )}
        </section>

        <section className="panel-card p-2.5 2xl:p-3 flex-[5_1_0%] min-h-[188px] flex flex-col gap-2 overflow-hidden">
          <div className="flex items-center justify-between shrink-0">
            <span className="panel-label" title="Stint: voltas desde a última parada no box">
              Pneus · Stint {fmtLapCount(tires?.stint_laps ?? 0)}
            </span>
            <span className="text-min 2xl:text-[0.7rem] font-semibold text-app-muted uppercase">
              {tires?.wear_level ?? 'baixo'} · {tires?.compound === 'W' ? 'CHUVA' : 'SECO'}
            </span>
          </div>
          <div className="flex-1 min-h-0 w-full max-h-[320px] my-auto grid grid-cols-[minmax(0,1fr)_minmax(72px,0.72fr)_minmax(0,1fr)] 2xl:grid-cols-[minmax(0,1fr)_minmax(96px,0.75fr)_minmax(0,1fr)] gap-2 2xl:gap-2.5 items-stretch">
            <div className="grid grid-rows-2 gap-2 2xl:gap-2.5 min-w-0 h-full min-h-0">
              <TireCell cornerKey="fl" corner={tires?.fl ?? emptyCorner} compound={tires?.compound ?? 'D'} />
              <TireCell cornerKey="rl" corner={tires?.rl ?? emptyCorner} compound={tires?.compound ?? 'D'} />
            </div>
            <div className="flex items-center justify-center h-full min-h-0 py-1">
              <CarSilhouette
                category={sess?.car_category ?? 'gt'}
                repairRequiredSec={diag?.pit_repair_left_sec ?? 0}
                repairOptionalSec={diag?.pit_opt_repair_left_sec ?? 0}
                meatball={hasCap(state, 'repair_flag') && Boolean(sess?.active_flags?.includes('repair'))}
                theme={theme}
                size="fluid"
              />
            </div>
            <div className="grid grid-rows-2 gap-2 2xl:gap-2.5 min-w-0 h-full min-h-0">
              <TireCell cornerKey="fr" corner={tires?.fr ?? emptyCorner} compound={tires?.compound ?? 'D'} />
              <TireCell cornerKey="rr" corner={tires?.rr ?? emptyCorner} compound={tires?.compound ?? 'D'} />
            </div>
          </div>
        </section>

        <section className="panel-card p-2 2xl:p-3 shrink-0 flex flex-col gap-1 2xl:gap-2">
          <div className="flex items-center justify-between">
            <span className="panel-label" title="Delta: diferença para a sua melhor volta">Ritmo e delta</span>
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
              {delta === null ? <NoData reason={deltaReason} /> : fmtDelta(delta)}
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
              <div className="text-min uppercase tracking-wider text-app-muted">Última</div>
              <div className="text-base 2xl:text-[1.45rem] font-bold tabular text-app-primary leading-tight">
                {lastLapReason ? <NoData reason={lastLapReason} text={fmtLapTime(null)} /> : fmtLapTime(timing?.last_lap_sec)}
              </div>
            </div>
            <div className="text-right">
              <div className="text-min uppercase tracking-wider text-app-muted">Melhor</div>
              <div className="text-base 2xl:text-[1.45rem] font-bold tabular leading-tight" style={{ color: 'var(--accent-sky)' }}>
                {bestLapReason ? <NoData reason={bestLapReason} text={fmtLapTime(null)} /> : fmtLapTime(timing?.best_lap_sec)}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between text-[0.7rem] 2xl:text-xs text-app-muted tabular">
            {hasCap(state, 'delta_optimal') && <span title="Diferença para a sua volta ideal (soma dos melhores setores)">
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
                {timing?.delta_opt_sec !== null && timing?.delta_opt_sec !== undefined ? (
                  fmtDelta(timing.delta_opt_sec)
                ) : (
                  <NoData reason={deltaMissingReason(timing?.delta_opt_sec, isConnected)} />
                )}
              </strong>
            </span>}
            <span>
              Volta <strong className="text-app-primary">{sess?.lap ?? 0}</strong>
              {showIncidents && (
                <>
                  {' '}·{' '}
                  <strong className="text-app-secondary" title="Incidentes na sessão">
                    {sess?.incidents ?? 0}x
                  </strong>
                </>
              )}
            </span>
          </div>
          <NoDataHint text={deltaReason ? `Sem delta: ${deltaReason}` : null} />
        </section>
      </div>

      <div className="lg:col-span-4 flex flex-col gap-2 2xl:gap-2.5 min-h-0 lg:overflow-hidden min-w-0">
        <section className="panel-card p-2 2xl:p-3 flex flex-col gap-1.5 2xl:gap-2 shrink-0">
          <div className="flex items-center justify-between">
            <span className="panel-label flex items-center gap-1.5">
              <Flame className="w-3.5 h-3.5" style={{ color: 'var(--accent-warn)' }} /> Combustível
            </span>
            <EnergyChip state={state} className="text-min 2xl:text-xs text-app-secondary" />
            {boxNote === null && fuel?.auto_fuel?.enabled && (
              <span
                className="px-1.5 py-0.5 rounded text-min font-bold border"
                title="Auto-Fuel ligado: o app marca sozinho o combustível para chegar ao fim"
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
              <div className="text-min text-app-muted">Tanque</div>
              <div className="text-lg 2xl:text-[1.75rem] font-bold tabular text-app-primary leading-tight">
                {fmtLiters(fuel?.level_l, false)}
                <span className="text-min 2xl:text-xs font-normal text-app-muted ml-0.5" title={UNITS.liters.full}>
                  {UNITS.liters.short}
                </span>
              </div>
            </div>
            <div>
              <div className="text-min text-app-muted" title={range.title}>
                {range.label}
              </div>
              <div
                className="text-lg 2xl:text-[1.75rem] font-bold tabular leading-tight"
                style={{ color: 'var(--accent-sky)' }}
              >
                {fuelMissingReason('range', fuelCtx) ? (
                  <NoData reason={fuelMissingReason('range', fuelCtx)} />
                ) : (
                  fmtLaps(range.laps, false)
                )}
                <span className="text-min 2xl:text-xs font-normal text-app-muted ml-0.5" title={UNITS.laps.full}>
                  {UNITS.laps.short}
                </span>
              </div>
            </div>
            <div>
              <div
                className="text-min text-app-muted"
                title="Voltas de sobra (ou de falta) do tanque até o fim"
              >
                Margem
              </div>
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
                {fuelMissingReason('margin', fuelCtx) ? (
                  <NoData reason={fuelMissingReason('margin', fuelCtx)} />
                ) : (
                  <span title={UNITS.laps.full}>{fmtLapsSigned(fuel?.margin_laps)}</span>
                )}
              </div>
            </div>
            <div className="text-right">
              <div className="text-min text-app-muted" title="Consumo médio por volta">
                Média por volta
              </div>
              <div className="text-sm 2xl:text-lg font-bold tabular text-app-secondary leading-tight">
                {fuelMissingReason('avg', fuelCtx) ? (
                  <NoData reason={fuelMissingReason('avg', fuelCtx)} />
                ) : (
                  fmtFuelPerLap(fuel?.avg_per_lap_l)
                )}
              </div>
            </div>
          </div>
          <NoDataHint text={fuelHint} />

          <div className="flex items-center gap-2">
            <div className="h-1.5 2xl:h-2 flex-1 rounded-full overflow-hidden" style={{ background: 'var(--bg-hover)' }}>
              <div
                className="h-full rounded-full"
                style={{
                  width: `${fuelPct}%`,
                  background:
                    range.laps !== null && range.laps !== undefined && range.laps <= 1.5
                      ? 'var(--accent-bad)'
                      : range.laps !== null && range.laps !== undefined && range.laps <= 3.0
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
                <div className="text-min text-app-muted truncate">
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
            <VoicePhaseChip voice={state?.voice} />
          </div>

          {voiceProblemText(state?.voice) && (
            <div
              role="alert"
              className="shrink-0 mt-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-semibold leading-snug"
              style={VOICE_TONE_STYLES.bad}
            >
              {voiceProblemText(state?.voice)}
            </div>
          )}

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
                <div className="text-min 2xl:text-xs text-app-muted max-w-xs">
                  {isConnected
                    ? `${voiceHowTo(state?.voice)}, ou use um atalho abaixo.`
                    : `Entre em uma sessão no ${gameName(state)} (ou abra o app no ${DEMO_MODE_LABEL}) para conversar com o engenheiro.`}
                </div>
              </div>
            ) : (
              feed.map((item, idx) => {
                const itemType = feedTypeOf(item);
                const isPilot = itemType === 'pilot';
                const isAlert = itemType === 'alert';
                return (
                  <div
                    key={item.id ?? `${item.time}-${idx}`}
                    data-feed-type={itemType}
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
                          : isAlert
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
                      <div className="flex items-center gap-2 mb-0.5 text-min font-semibold tracking-wider text-app-muted">
                        <span className="uppercase">{feedLabel(item)}</span>
                        <span className="tabular">{item.time}</span>
                      </div>
                      <div>{item.text}</div>
                      {idx === replayIdx && <ReplayButton />}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          <DiscardNote discard={state?.voice.last_discard} className="shrink-0" />
          <SystemNoticeLine notices={state?.system_notices} className="shrink-0" />

          <div className="grid grid-cols-4 gap-1 2xl:gap-1.5 shrink-0">
            {QUICK_PROMPTS.filter((q) => q.label !== 'Box?' || hasCap(state, 'pit.plan')).map((q) => (
              <button
                key={q.label}
                onClick={() => submitCommand(q.prompt)}
                disabled={!isConnected || sending}
                className="chip-btn px-1.5 py-1 2xl:py-1.5 rounded-lg text-min 2xl:text-xs font-medium whitespace-nowrap disabled:cursor-not-allowed"
                title={isConnected ? q.prompt : `Aguardando sessão do ${gameName(state)}`}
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
              placeholder={isConnected ? (boxNote ? 'Pergunte ao Apex...' : 'Pergunte ao Apex ou peça box...') : `Aguardando sessão do ${gameName(state)} (chat bloqueado)...`}
              className="input-field flex-1 min-w-0 h-8 2xl:h-9 px-2.5 2xl:px-3 rounded-xl text-xs 2xl:text-sm disabled:cursor-not-allowed"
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

        {boxNote !== null ? (
          <section data-pit-in-game className="panel-card p-2 2xl:p-3 flex flex-col gap-1 shrink-0">
            <span className="panel-label">Box</span>
            <span className="text-min 2xl:text-xs text-app-muted">{menuLines ? boxSummaryText : boxNote}</span>
          </section>
        ) : (
        <section className="panel-card p-2 2xl:p-3 flex flex-col gap-1.5 2xl:gap-2 shrink-0">
          <div className="flex items-center justify-between gap-2 text-min 2xl:text-xs">
            <span className="panel-label shrink-0">Box e chat rápido</span>
            <span className="text-app-muted truncate">{boxSummaryText}</span>
          </div>

          <div className="grid grid-cols-4 gap-1 2xl:gap-1.5">
            {PIT_GRID_ORDER.map((key) => {
              const spec = key === 'call' ? BOX_CALL_BUTTON : PIT_BUTTONS.find((b) => b.action === key);
              if (!spec) return null;
              const reason = pitReason(spec.action);
              const isCall = key === 'call';
              return (
                <button
                  key={key}
                  data-pit-action={spec.action}
                  onClick={() => onPitAction({ action: spec.action })}
                  disabled={reason !== null}
                  title={reason ?? spec.title}
                  className={`${
                    isCall ? 'border font-semibold transition active:scale-95' : 'action-tile font-medium'
                  } h-7 2xl:h-8 rounded-lg text-min 2xl:text-xs flex items-center justify-center gap-1 whitespace-nowrap px-1 disabled:cursor-not-allowed`}
                  style={
                    isCall
                      ? {
                          background: 'var(--accent-bad-soft)',
                          borderColor: 'var(--accent-bad-border)',
                          color: 'var(--accent-bad)',
                        }
                      : undefined
                  }
                >
                  {isCall ? <Flag className="w-3 h-3 2xl:w-3.5 2xl:h-3.5 shrink-0" /> : PIT_BUTTON_ICONS[key]}
                  <span className="truncate">{spec.label}</span>
                </button>
              );
            })}
          </div>
          <NoDataHint text={pitReason('tires_all') ?? (pitReason('fuel_auto') ? `Abastecer: ${pitReason('fuel_auto')}` : null)} />

          <div className="grid grid-cols-6 gap-1 pt-1 2xl:pt-1.5 border-t border-app">
            {CHAT_MACROS.map((m) => (
              <button
                key={m.macro}
                data-chat-macro={m.macro}
                onClick={() => onPitAction({ action: 'chat', macro: m.macro })}
                disabled={pitReason('chat') !== null}
                title={pitReason('chat') ?? m.title}
                className="chip-btn h-6 2xl:h-7 rounded-md text-min font-medium whitespace-nowrap px-0.5 truncate disabled:cursor-not-allowed"
              >
                {m.label}
              </button>
            ))}
          </div>
        </section>
        )}

        <section className="panel-card p-2 px-2.5 2xl:p-2.5 2xl:px-3 flex flex-col gap-1 shrink-0">
          <span className="panel-label">Direção de Prova</span>
          <div className="overflow-y-auto space-y-0.5 2xl:space-y-1 pr-1 h-[48px] 2xl:h-[76px]">
            {(state?.race_control ?? []).length === 0 ? (
              <div className="text-xs text-app-muted">Sem eventos registrados.</div>
            ) : (
              [...(state?.race_control ?? [])].reverse().slice(0, 12).map((ev, i) => (
                <div key={`${ev.time}-${i}`} className="flex items-center gap-2 text-min 2xl:text-xs leading-snug tabular">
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
            <span className="panel-label">Pista e grid</span>
            <div className="flex p-0.5 rounded-lg panel-inset">
              {(['standings', 'relative', 'map'] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setRightTab(t)}
                  className="px-2.5 py-1 rounded-md text-min font-bold uppercase tracking-wider transition"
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
                game={state}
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
                  className="text-min font-bold tabular whitespace-nowrap shrink-0"
                  style={{ color: proj.traffic_status === 'TRÁFEGO' ? 'var(--accent-warn)' : 'var(--accent-good)' }}
                >
                  P{proj.projected_position} · {proj.traffic_status === 'TRÁFEGO' ? 'Tráfego' : 'Limpo'}
                </span>
              ) : (
                <span className="text-min text-app-muted">Ao vivo</span>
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
                <CloudRain className="w-3.5 h-3.5" style={{ color: 'var(--accent-sky)' }} /> Pista e sessão
              </span>
              <span className="text-min font-semibold tabular text-app-secondary">
                {sess?.position ? (
                  <span title="Sua posição / carros na sessão">{`P${sess.position}/${sess.total_cars}`}</span>
                ) : (
                  <NoData reason={isConnected ? 'sem posição ainda' : 'sem simulador conectado'} />
                )}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              <div className="panel-inset px-2.5 py-1.5">
                <div className="text-min text-app-muted" title="Temperatura da pista e do ar">
                  {TRACK_AIR_LABEL}
                </div>
                <div className="text-sm font-bold tabular text-app-primary">
                  {fmtTrackAir(weather?.track_temp_c, weather?.air_temp_c)}
                </div>
              </div>
              <div className="panel-inset px-2.5 py-1.5">
                <div className="text-min text-app-muted">Chuva</div>
                <div className="text-sm font-bold tabular" style={{ color: 'var(--accent-sky)' }}>
                  {fmtPercent(weather?.precipitation_pct)}
                </div>
              </div>
              <div className="panel-inset px-2.5 py-1.5 flex items-center justify-between gap-1">
                <div className="min-w-0">
                  <div className="text-min text-app-muted">Vento</div>
                  <div className="text-sm font-bold tabular text-app-primary truncate">
                    {fmtWind(weather?.wind_vel_kph)}
                  </div>
                </div>
                <Wind className="w-3.5 h-3.5 text-app-muted shrink-0" />
              </div>
              {showRating && showIncidents && <div className="panel-inset px-2.5 py-1.5">
                <div
                  className="text-min text-app-muted"
                  title="Força do grid (iRating médio dos pilotos) e os seus incidentes"
                >
                  Força do grid · Incidentes
                </div>
                <div className="text-sm font-bold tabular text-app-primary truncate">
                  {sess?.sof_k || '--'} · {sess?.incidents ?? 0}x
                </div>
              </div>}
            </div>

            <div className="pt-1 border-t border-app flex items-center justify-between text-xs tabular">
              <span className="text-app-muted truncate">{weather?.wetness ?? '--'}</span>
              {showRating && <span
                className="font-bold shrink-0"
                title="Variação estimada do seu iRating nesta corrida"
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
              </span>}
            </div>

            {(timing?.recent_laps ?? []).length > 0 && (
              <div className="flex items-center justify-between text-min tabular text-app-secondary border-t border-app pt-1">
                <span className="text-app-muted">Últimas:</span>
                <div className="flex items-center gap-2 font-semibold">
                  {(timing?.recent_laps ?? []).slice(-2).map((sec, idx) => (
                    <span key={idx}>{fmtLapTime(sec)}</span>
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
