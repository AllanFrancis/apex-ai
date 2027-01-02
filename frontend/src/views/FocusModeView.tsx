import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  CloudRain,
  Flame,
  Gauge,
  History,
  Lock,
  Mic,
  MicOff,
  Send,
  Volume2,
  Wind,
  Wrench,
} from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { ApexState, FastTelemetry, ThemeMode, TireCorner } from '../types/telemetry';
import { CarSilhouette } from '../components/CarSilhouette';
import { TrackMapCanvas } from '../components/TrackMapCanvas';
import { TireCell } from './PitWallView';
import { NoData, NoDataHint } from '../components/NoData';
import { EnergyChip } from '../components/EnergyChip';
import {
  TRACK_AIR_LABEL,
  fmtLapCount,
  fmtLaps,
  fmtLapsSigned,
  fmtLiters,
  fmtPercent,
  fmtTrackAir,
  fmtWind,
  fuelMissingHint,
  fuelMissingReason,
  hasCap,
  rangeView,
  tiresSummaryLabel,
  gameName,
} from '../config/format';
import {
  VOICE_PHASE_LABELS,
  VOICE_PHASE_TONES,
  VOICE_TONE_STYLES,
  heardLine,
  voiceHowTo,
  voicePhaseOf,
  voiceProblemText,
} from '../config/voiceState';
import { DiscardNote, ReplayButton, SystemNoticeLine } from '../components/RadioFeedExtras';
import { feedLabel, feedTypeOf, replayTarget } from '../config/radioFeed';

type FocusCardId = 'fuel' | 'tires' | 'map' | 'weather' | 'pit';

const CARD_CHIPS: Array<{ id: FocusCardId; label: string }> = [
  { id: 'fuel', label: 'Combustível' },
  { id: 'tires', label: 'Pneus' },
  { id: 'map', label: 'Mapa' },
  { id: 'weather', label: 'Clima' },
  { id: 'pit', label: 'Plano de Box' },
];

function detectContextCards(text: string): FocusCardId[] {
  const t = text.toLowerCase();
  const hits: FocusCardId[] = [];
  if (/(combust|tanque|litro|autonomia|fuel|abastec)/.test(t)) hits.push('fuel');
  if (/(pneu|desgaste|press[aã]o|temp|stint|composto|borracha)/.test(t)) hits.push('tires');
  if (/(mapa|pista|undercut|tr[aá]fego|grid|posi[cç][aã]o|onde estou|rival)/.test(t)) hits.push('map');
  if (/(chuva|clima|tempo|vento|molhad|seco|nuvem)/.test(t)) hits.push('weather');
  if (/(box|pit|parada|reparo|abastec|limpar)/.test(t)) hits.push('pit');
  return hits;
}

const PIN_STORAGE_KEY = 'apex_companion_pin';

export const FocusModeView: React.FC<{
  state: ApexState | null;
  theme: ThemeMode;
  isStandalone?: boolean;
  subscribeFast: (cb: FastSubscriber) => () => void;
  onSendCommand: (text: string, pin?: string) => Promise<any>;
  onToggleMic: (pin?: string) => Promise<any>;
  onExit: () => void;
  onSwitchToDash?: () => void;
}> = ({
  state,
  theme,
  isStandalone = false,
  subscribeFast,
  onSendCommand,
  onToggleMic,
  onExit,
  onSwitchToDash,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fastRef = useRef<{
    connected: boolean;
    inRms: number;
    outRms: number;
    speaking: boolean;
    status: string;
    economyMode: boolean;
  }>({
    connected: false,
    inRms: 0,
    outRms: 0,
    speaking: false,
    status: 'off',
    economyMode: Boolean(state?.performance?.economy_mode),
  });

  const [cmdText, setCmdText] = useState('');
  const [sending, setSending] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [pinnedCards, setPinnedCards] = useState<FocusCardId[]>([]);
  const [feedbackErr, setFeedbackErr] = useState('');

  const isLocalHost =
    window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost';
  const allowControls = Boolean(state?.companion?.allow_controls) || isLocalHost;

  useEffect(() => {
    const unsub = subscribeFast((f: FastTelemetry) => {
      fastRef.current = {
        connected: Boolean(f.connected),
        inRms: f.voice_rms || 0,
        outRms: f.output_rms || 0,
        speaking: Boolean(f.is_speaking),
        status: f.voice_phase || 'off', // fase do vocabulário único; 'thinking' vem daqui
        economyMode: Boolean(f.economy_mode ?? state?.performance?.economy_mode),
      };
    });
    return unsub;
  }, [subscribeFast, state?.performance?.economy_mode]);

  useEffect(() => {
    fastRef.current.economyMode = Boolean(state?.performance?.economy_mode);
  }, [state?.performance?.economy_mode]);

  useEffect(() => {
    let raf = 0;
    let phase = 0;
    let smoothLevel = 0;
    let lastDrawMs = 0;
    let stopped = false;

    const render = (now: number) => {
      if (stopped || document.hidden) {
        raf = 0;
        return;
      }
      const fMeta = fastRef.current;
      const minIntervalMs = fMeta.economyMode ? 250 : !fMeta.connected ? 66 : 0;
      if (minIntervalMs > 0 && lastDrawMs > 0 && now - lastDrawMs < minIntervalMs) {
        raf = window.requestAnimationFrame(render);
        return;
      }
      lastDrawMs = now;
      const canvas = canvasRef.current;
      if (canvas) {
        const dpr = Math.min(2, window.devicePixelRatio || 1);
        const size = 240;
        if (canvas.width !== size * dpr || canvas.height !== size * dpr) {
          canvas.width = size * dpr;
          canvas.height = size * dpr;
        }
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          ctx.clearRect(0, 0, size, size);

          const f = fastRef.current;
          const target = !f.connected
            ? 0.08
            : f.speaking
            ? Math.min(1, f.outRms * 5.0 + 0.16)
            : f.status === 'thinking'
            ? 0.35
            : Math.min(1, f.inRms * 6.0);
          smoothLevel += (target - smoothLevel) * 0.18;
          phase += !f.connected ? 0.025 : f.speaking ? 0.08 : f.status === 'thinking' ? 0.09 : 0.03;

          const cx = size / 2;
          const cy = size / 2;

          let mainColor = '47, 214, 117'; // listening emerald
          if (!f.connected) mainColor = '148, 163, 184'; // standby slate
          else if (f.speaking) mainColor = '56, 189, 248'; // speaking sky
          else if (f.status === 'thinking') mainColor = '245, 184, 46'; // thinking amber
          else if (f.status === 'off' || f.status === 'standby') mainColor = '148, 163, 184';

          const haloR = 86 + smoothLevel * 30;
          const halo = ctx.createRadialGradient(cx, cy, 24, cx, cy, haloR);
          halo.addColorStop(0, `rgba(${mainColor}, ${0.38 + smoothLevel * 0.25})`);
          halo.addColorStop(0.55, `rgba(${mainColor}, ${0.12 + smoothLevel * 0.1})`);
          halo.addColorStop(1, `rgba(${mainColor}, 0)`);
          ctx.fillStyle = halo;
          ctx.beginPath();
          ctx.arc(cx, cy, haloR, 0, Math.PI * 2);
          ctx.fill();

          for (let ring = 0; ring < 3; ring++) {
            const baseR = 58 + ring * 16 + smoothLevel * (12 + ring * 6);
            ctx.beginPath();
            for (let a = 0; a <= 72; a++) {
              const ang = (a / 72) * Math.PI * 2;
              const wave =
                Math.sin(ang * (3 + ring) + phase * (1.2 + ring * 0.4)) *
                (2.5 + smoothLevel * (6 + ring * 2));
              const rr = baseR + wave;
              const x = cx + Math.cos(ang) * rr;
              const y = cy + Math.sin(ang) * rr;
              if (a === 0) ctx.moveTo(x, y);
              else ctx.lineTo(x, y);
            }
            ctx.closePath();
            ctx.strokeStyle = `rgba(${mainColor}, ${0.32 - ring * 0.08})`;
            ctx.lineWidth = ring === 0 ? 2 : 1.4;
            ctx.stroke();
          }

          const coreR = 50 + smoothLevel * 12;
          const grad = ctx.createRadialGradient(cx - 14, cy - 14, 6, cx, cy, coreR);
          grad.addColorStop(0, `rgba(255, 255, 255, ${0.88})`);
          grad.addColorStop(0.32, `rgba(${mainColor}, 0.95)`);
          grad.addColorStop(1, `rgba(${mainColor}, 0.35)`);
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (!stopped && !document.hidden) {
        raf = window.requestAnimationFrame(render);
      } else {
        raf = 0;
      }
    };

    const onVisibility = () => {
      if (document.hidden) {
        if (raf) {
          window.cancelAnimationFrame(raf);
          raf = 0;
        }
      } else if (!stopped && !raf) {
        lastDrawMs = 0;
        raf = window.requestAnimationFrame(render);
      }
    };

    document.addEventListener('visibilitychange', onVisibility);
    if (!document.hidden) {
      raf = window.requestAnimationFrame(render);
    }
    return () => {
      stopped = true;
      document.removeEventListener('visibilitychange', onVisibility);
      if (raf) window.cancelAnimationFrame(raf);
    };
  }, []);

  const feed = state?.feed ?? [];
  const lastPilot = useMemo(
    () => [...feed].reverse().find((m) => feedTypeOf(m) === 'pilot') ?? null,
    [feed]
  );
  // interface/aviso-de-sistema-fora-da-conversa: o destaque é fala do engenheiro ou alerta, nunca aviso de sistema
  const lastReply = useMemo(
    () => [...feed].reverse().find((m) => feedTypeOf(m) === 'engineer' || feedTypeOf(m) === 'alert') ?? null,
    [feed]
  );
  const historyFeed = feed.slice(-12);
  // a última fala do engenheiro entra no histórico mesmo com mais de 12 mensagens depois dela
  const replayItem = replayTarget(feed);
  const historyRows = replayItem && !historyFeed.includes(replayItem) ? [replayItem, ...historyFeed] : historyFeed;

  const autoCards = useMemo(() => {
    const sample = `${lastPilot?.text ?? ''} ${lastReply?.text ?? ''}`;
    return detectContextCards(sample);
  }, [lastPilot, lastReply]);

  // interface/so-mostra-o-que-o-jogo-tem: sem plano de box no jogo, o cartão dele não existe
  const hasPitPlan = hasCap(state, 'pit.plan');
  const activeCards = useMemo(() => {
    const set = new Set<FocusCardId>([...pinnedCards, ...autoCards]);
    if (!hasPitPlan) set.delete('pit');
    return Array.from(set).slice(0, 3);
  }, [pinnedCards, autoCards, hasPitPlan]);

  const toggleChip = (id: FocusCardId) => {
    setPinnedCards((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-3)
    );
  };

  const getPin = () => {
    if (isLocalHost) return undefined;
    try {
      return window.sessionStorage.getItem(PIN_STORAGE_KEY) || undefined;
    } catch {
      return undefined;
    }
  };

  const handleSubmit = async (raw?: string) => {
    if (!state?.session.connected) return;
    const txt = (raw ?? cmdText).trim();
    if (!txt || sending) return;
    if (!raw) setCmdText('');
    setFeedbackErr('');
    setSending(true);
    try {
      const res = await onSendCommand(txt, getPin());
      if (res?.status === 403) {
        setFeedbackErr(res?.error || 'Acesso bloqueado (somente leitura ou PIN inválido).');
      }
    } finally {
      setSending(false);
    }
  };

  const isConnected = Boolean(state?.session.connected);
  // interface/fase-da-voz-em-toda-tela: rótulo e cor vêm do mapa único
  const voicePhase = voicePhaseOf(state?.voice);
  const statusText = VOICE_PHASE_LABELS[voicePhase];
  const statusColor = VOICE_TONE_STYLES[VOICE_PHASE_TONES[voicePhase]].color;
  const voiceProblem = voiceProblemText(state?.voice);
  const heardText = heardLine(state?.voice) ?? lastPilot?.text ?? null;

  const sess = state?.session;
  const fuel = state?.fuel;
  const tires = state?.tires;
  const weather = state?.weather;
  const sched = state?.pit?.scheduled;
  const menuLines = state?.pit?.menu_lines;
  const diag = state?.diagnostics;
  const proj = state?.pit?.exit_projection;
  const emptyCorner: TireCorner = { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null };

  const fuelPct = fuel
    ? Math.max(0, Math.min(100, (fuel.level_l / Math.max(1, fuel.max_capacity_l || 100)) * 100))
    : 0;
  // interface/sem-dado-com-motivo
  const range = rangeView(fuel);
  const fuelCtx = {
    connected: isConnected,
    avg: fuel?.avg_per_lap_l,
    range: range.laps,
    margin: fuel?.margin_laps,
  };

  return (
    <div className="mobile-app-shell flex flex-col bg-app-canvas text-app-primary">
      <header
        className="shrink-0 min-h-14 py-2 border-b border-app bg-app-chrome flex items-center justify-between gap-3"
        style={{
          paddingTop: 'max(0.5rem, env(safe-area-inset-top))',
          paddingLeft: 'max(1rem, env(safe-area-inset-left))',
          paddingRight: 'max(1rem, env(safe-area-inset-right))',
        }}
      >
        <div className="flex items-center gap-3 min-w-0">
          {!isStandalone ? (
            <button
              onClick={onExit}
              className="h-9 px-3 rounded-xl action-tile text-xs font-semibold flex items-center gap-1.5 shrink-0"
            >
              <ArrowLeft className="w-4 h-4" /> Voltar ao Pit Wall
            </button>
          ) : (
            <button
              onClick={onSwitchToDash}
              className="h-9 px-3 rounded-xl action-tile text-xs font-semibold flex items-center gap-1.5 shrink-0"
            >
              <Gauge className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} /> Dash
            </button>
          )}
          <div className="min-w-0">
            <div className="text-sm font-bold truncate">
              {sess?.connected ? sess.track_name : 'Apex AI · Modo Foco'}
            </div>
            <div className="text-min text-app-muted truncate">
              {sess?.connected
                ? `P${sess.position}/${sess.total_cars} · V${sess.lap} · ${sess.car_name}`
                : `Aguardando sessão do ${gameName(state)}`}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span
            className="px-2.5 py-1 rounded-full text-min font-bold border"
            style={{
              borderColor: statusColor,
              color: statusColor,
              background: 'var(--bg-inset)',
            }}
          >
            {statusText}
          </span>
          <span className="hidden sm:inline-flex items-center gap-1 text-xs text-app-muted tabular">
            <Volume2 className="w-3.5 h-3.5" /> {state?.voice.volume ?? 100}%
          </span>
          <button
            onClick={() => setShowHistory((v) => !v)}
            className="h-9 px-2.5 rounded-xl action-tile text-xs font-semibold flex items-center gap-1"
            title="Histórico de rádio"
          >
            <History className="w-4 h-4" />
            <span className="hidden md:inline">Histórico</span>
          </button>
        </div>
      </header>

      <main
        className="flex-1 min-h-0 overflow-y-auto mobile-scroll-area py-2.5 2xl:py-4 flex flex-col items-center gap-2.5 2xl:gap-4"
        style={{
          paddingLeft: 'max(1rem, env(safe-area-inset-left))',
          paddingRight: 'max(1rem, env(safe-area-inset-right))',
        }}
      >
        <div className="w-full max-w-5xl flex flex-col items-center gap-2 2xl:gap-3 my-auto pb-2">
          <canvas
            ref={canvasRef}
            width={240}
            height={240}
            className="w-[140px] h-[140px] 2xl:w-[220px] 2xl:h-[220px] shrink-0"
          />

          <div className="w-full max-w-3xl text-center space-y-1">
            {voiceProblem && (
              <div
                role="alert"
                className="text-xs sm:text-sm font-semibold px-3 py-1.5 rounded-lg border inline-block"
                style={VOICE_TONE_STYLES.bad}
              >
                {voiceProblem}
              </div>
            )}
            {heardText && (
              <div className="text-xs sm:text-sm 2xl:text-base text-app-muted font-medium">
                “{heardText}”
              </div>
            )}
            <div className="text-lg sm:text-xl 2xl:text-2xl font-bold text-app-primary leading-snug px-2">
              {lastReply
                ? lastReply.text
                : isConnected
                ? `${voiceHowTo(state?.voice)}. Pergunte sobre combustível, pneus, ${hasPitPlan ? 'mapa ou plano de box' : 'mapa ou clima'}.`
                : `Aguardando sessão do ${gameName(state)} para ativar voz e chat.`}
            </div>
            <DiscardNote discard={state?.voice.last_discard} className="justify-center" />
          </div>

          <div className="flex flex-wrap items-center justify-center gap-1.5 pt-1">
            {CARD_CHIPS.filter((c) => c.id !== 'pit' || hasPitPlan).map((c) => {
              const active = activeCards.includes(c.id);
              return (
                <button
                  key={c.id}
                  onClick={() => toggleChip(c.id)}
                  className="px-3 py-1.5 rounded-full text-xs font-semibold border transition"
                  style={
                    active
                      ? {
                          background: 'var(--accent-sky-soft)',
                          borderColor: 'var(--accent-sky-border)',
                          color: 'var(--accent-sky)',
                        }
                      : {
                          background: 'var(--bg-tile)',
                          borderColor: 'var(--border-app)',
                          color: 'var(--text-secondary)',
                        }
                  }
                >
                  {c.label}
                </button>
              );
            })}
          </div>

          {activeCards.length > 0 && (
            <div
              className={`w-full grid gap-3 pt-2 ${
                activeCards.length === 1
                  ? 'grid-cols-1 max-w-xl'
                  : activeCards.length === 2
                  ? 'grid-cols-1 md:grid-cols-2 max-w-4xl'
                  : 'grid-cols-1 md:grid-cols-3 max-w-5xl'
              }`}
            >
              {activeCards.map((cid) => {
                if (cid === 'fuel') {
                  return (
                    <div key={cid} className="animate-focus-card panel-card p-4 space-y-2">
                      <div className="panel-label flex items-center gap-1.5">
                        <Flame className="w-3.5 h-3.5" style={{ color: 'var(--accent-warn)' }} /> Combustível
                      </div>
                      <div className="grid grid-cols-3 gap-2 tabular">
                        <div>
                          <div className="text-min text-app-muted">Tanque</div>
                          <div className="text-2xl font-bold">{fmtLiters(fuel?.level_l)}</div>
                        </div>
                        <div>
                          <div className="text-min text-app-muted" title={range.energyTitle}>{range.label}</div>
                          <div className="text-2xl font-bold" style={{ color: 'var(--accent-sky)' }}>
                            {fuelMissingReason('range', fuelCtx) ? (
                              <NoData reason={fuelMissingReason('range', fuelCtx)} />
                            ) : (
                              <span title="voltas">{fmtLaps(range.laps)}</span>
                            )}
                          </div>
                        </div>
                        <div>
                          <div className="text-min text-app-muted">Margem</div>
                          <div
                            className="text-2xl font-bold"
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
                              <span title="voltas">{fmtLapsSigned(fuel?.margin_laps)}</span>
                            )}
                          </div>
                        </div>
                      </div>
                      <EnergyChip state={state} className="block text-sm text-app-secondary" />
                      <NoDataHint text={fuelMissingHint(fuelCtx, ['range', 'margin'])} />
                      <div className="h-2.5 rounded-full overflow-hidden" style={{ background: 'var(--bg-hover)' }}>
                        <div
                          className="h-full rounded-full transition-all duration-300"
                          style={{ width: `${fuelPct}%`, background: 'var(--accent-sky)' }}
                        />
                      </div>
                    </div>
                  );
                }
                if (cid === 'tires') {
                  return (
                    <div key={cid} className="animate-focus-card panel-card p-3 2xl:p-4 space-y-1.5 2xl:space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="panel-label" title="Stint: voltas desde a última parada no box">
                          Pneus · Stint {fmtLapCount(tires?.stint_laps ?? 0)}
                        </span>
                        <span className="text-xs font-semibold text-app-muted">
                          {tires?.compound === 'W' ? 'CHUVA' : 'SECO'}
                        </span>
                      </div>
                      <div className="grid grid-cols-[minmax(0,1fr)_58px_minmax(0,1fr)] 2xl:grid-cols-[minmax(0,1fr)_72px_minmax(0,1fr)] gap-1.5 2xl:gap-2 items-center">
                        <div className="flex flex-col gap-1.5 2xl:gap-2">
                          <TireCell compact cornerKey="fl" corner={tires?.fl ?? emptyCorner} compound={tires?.compound ?? 'D'} />
                          <TireCell compact cornerKey="rl" corner={tires?.rl ?? emptyCorner} compound={tires?.compound ?? 'D'} />
                        </div>
                        <CarSilhouette
                          category={sess?.car_category ?? 'gt'}
                          repairRequiredSec={diag?.pit_repair_left_sec ?? 0}
                          repairOptionalSec={diag?.pit_opt_repair_left_sec ?? 0}
                          meatball={hasCap(state, 'repair_flag') && Boolean(sess?.active_flags?.includes('repair'))}
                          theme={theme}
                        />
                        <div className="flex flex-col gap-1.5 2xl:gap-2">
                          <TireCell compact cornerKey="fr" corner={tires?.fr ?? emptyCorner} compound={tires?.compound ?? 'D'} />
                          <TireCell compact cornerKey="rr" corner={tires?.rr ?? emptyCorner} compound={tires?.compound ?? 'D'} />
                        </div>
                      </div>
                    </div>
                  );
                }
                if (cid === 'map') {
                  return (
                    <div key={cid} className="animate-focus-card panel-card p-4 flex flex-col gap-2 min-h-[210px]">
                      <div className="flex items-center justify-between">
                        <span className="panel-label" title="Mostra onde você voltaria à pista se parasse no box agora">
                          Mapa e saída do box
                        </span>
                        {proj?.projected_position && (
                          <span
                            className="text-xs font-bold tabular"
                            style={{ color: proj.traffic_status === 'TRÁFEGO' ? 'var(--accent-warn)' : 'var(--accent-good)' }}
                          >
                            Box → P{proj.projected_position}
                          </span>
                        )}
                      </div>
                      <div className="flex-1 min-h-[150px] panel-inset p-1.5">
                        <TrackMapCanvas
                          points={state?.track_map_points ?? null}
                          rivals={state?.relative?.length ? state.relative : state?.standings ?? []}
                          pitExit={proj ?? null}
                          theme={theme}
                          subscribeFast={subscribeFast}
                          recordingProgress={state?.track_map_progress ?? 0}
                        />
                      </div>
                    </div>
                  );
                }
                if (cid === 'weather') {
                  return (
                    <div key={cid} className="animate-focus-card panel-card p-4 space-y-2">
                      <div className="panel-label flex items-center gap-1.5">
                        <CloudRain className="w-3.5 h-3.5" style={{ color: 'var(--accent-sky)' }} /> Clima e vento
                      </div>
                      <div className="grid grid-cols-2 gap-2 tabular">
                        <div className="panel-inset p-2.5">
                          <div className="text-min text-app-muted" title="Temperatura da pista e do ar">
                            {TRACK_AIR_LABEL}
                          </div>
                          <div className="text-lg font-bold">
                            {fmtTrackAir(weather?.track_temp_c, weather?.air_temp_c)}
                          </div>
                        </div>
                        <div className="panel-inset p-2.5">
                          <div className="text-min text-app-muted">Chuva</div>
                          <div className="text-lg font-bold" style={{ color: 'var(--accent-sky)' }}>
                            {fmtPercent(weather?.precipitation_pct)}
                          </div>
                        </div>
                        <div className="panel-inset p-2.5 col-span-2 flex items-center justify-between">
                          <div>
                            <div className="text-min text-app-muted">Vento</div>
                            <div className="text-lg font-bold">
                              {fmtWind(weather?.wind_vel_kph)}
                            </div>
                          </div>
                          <Wind className="w-5 h-5 text-app-muted" />
                        </div>
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={cid} className="animate-focus-card panel-card p-4 space-y-2">
                    <div className="panel-label flex items-center gap-1.5">
                      <Wrench className="w-3.5 h-3.5" style={{ color: 'var(--accent-warn)' }} /> Plano de Box
                    </div>
                    {menuLines?.length ? (
                      <ul className="space-y-1.5 text-sm font-semibold">
                        {menuLines.map((line) => (
                          <li key={line} className="panel-inset px-3 py-1.5">
                            {line}
                          </li>
                        ))}
                      </ul>
                    ) : sched?.has_any_service ? (
                      <ul className="space-y-1.5 text-sm font-semibold">
                        {sched.fuel_enabled && (
                          <li className="panel-inset px-3 py-1.5">Combustível: {fmtLiters(sched.fuel_liters)}</li>
                        )}
                        {sched.tires.length > 0 && (
                          <li className="panel-inset px-3 py-1.5">Pneus: {tiresSummaryLabel(sched.tires_summary)}</li>
                        )}
                        {sched.windshield_tearoff && (
                          <li className="panel-inset px-3 py-1.5">Limpeza do para-brisa</li>
                        )}
                        {sched.fast_repair && <li className="panel-inset px-3 py-1.5">Reparo rápido</li>}
                      </ul>
                    ) : (
                      <div className="text-sm text-app-muted py-4 text-center">
                        Nenhum serviço programado no box.
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {showHistory && (
            <div className="w-full max-w-3xl panel-card p-3 max-h-56 overflow-y-auto space-y-2">
              {historyRows.length === 0 ? (
                <div className="text-xs text-app-muted text-center py-3">Sem mensagens ainda.</div>
              ) : (
                historyRows.map((item, idx) => (
                  <div
                    key={item.id ?? `${item.time}-${idx}`}
                    data-feed-type={feedTypeOf(item)}
                    className="text-sm border-b border-app pb-1.5 last:border-0"
                  >
                    <span className="text-min font-bold text-app-muted mr-2 tabular uppercase">
                      {item.time} · {feedLabel(item)}
                    </span>
                    <span className="text-app-primary">{item.text}</span>
                    {item === replayItem && <ReplayButton getPin={getPin} disabled={!allowControls} />}
                  </div>
                ))
              )}
              <SystemNoticeLine notices={state?.system_notices} className="pt-1" />
            </div>
          )}
        </div>
      </main>

      <footer
        className="shrink-0 border-t border-app bg-app-chrome pt-2.5"
        style={{
          paddingBottom: 'max(0.75rem, env(safe-area-inset-bottom))',
          paddingLeft: 'max(1rem, env(safe-area-inset-left))',
          paddingRight: 'max(1rem, env(safe-area-inset-right))',
        }}
      >
        {!allowControls ? (
          <div className="flex items-center justify-center gap-2 text-xs text-app-muted">
            <Lock className="w-3.5 h-3.5" />
            <span>Modo Somente Leitura (habilite comandos com PIN nas Configurações do PC)</span>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-1.5">
            {feedbackErr && (
              <div className="text-xs text-center font-semibold" style={{ color: 'var(--accent-bad)' }}>
                {feedbackErr}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSubmit();
              }}
              className="flex items-center gap-2"
            >
              <button
                type="button"
                onClick={() => onToggleMic(getPin())}
                className="h-11 w-11 rounded-xl border flex items-center justify-center shrink-0 transition"
                style={
                  state?.voice.enabled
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
                title="Ligar / Pausar Microfone"
              >
                {state?.voice.enabled ? <Mic className="w-5 h-5" /> : <MicOff className="w-5 h-5" />}
              </button>
              <input
                type="text"
                value={cmdText}
                onChange={(e) => setCmdText(e.target.value)}
                disabled={!isConnected}
                placeholder={isConnected ? 'Pergunte ao Apex sobre combustível, pneus, mapa ou box...' : `Entre no ${gameName(state)} para enviar mensagens...`}
                className="input-field flex-1 min-w-0 h-11 px-4 rounded-xl text-sm disabled:cursor-not-allowed"
              />
              <button
                type="submit"
                disabled={!isConnected || sending || !cmdText.trim()}
                className="h-11 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-white font-semibold text-sm flex items-center gap-1.5 shrink-0 disabled:cursor-not-allowed"
              >
                <Send className="w-4 h-4" /> Enviar
              </button>
            </form>
          </div>
        )}
      </footer>
    </div>
  );
};
