import React, { useEffect, useRef, useState } from 'react';
import {
  Disc,
  Droplets,
  Flame,
  Flag,
  Lock,
  Wifi,
  WifiOff,
  XCircle,
} from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { ApexState, FastTelemetry, TireCorner } from '../types/telemetry';
import { VoiceStatusStrip } from '../components/VoiceStatus';
import { NoData, NoDataHint } from '../components/NoData';
import { EnergyChip } from '../components/EnergyChip';
import {
  BOX_CALL_BUTTON,
  CHAT_MACROS,
  NO_DATA,
  PIT_BUTTONS,
  TIRE_CORNERS,
  deltaMissingReason,
  fmtDelta,
  fmtLapCount,
  fmtLapTime,
  fmtLaps,
  fmtLapsSigned,
  fmtLiters,
  fuelMissingHint,
  fuelMissingReason,
  lapMissingReason,
  pitDisabledReason,
  pitInGameNote,
  rangeView,
  tireView,
  tireWearView,
  gameName,
  hasCap,
} from '../config/format';
import type { TireCornerKey } from '../config/format';

const PIN_STORAGE_KEY = 'apex_companion_pin';

function flagBannerInfo(flags: string[]): { text: string; bg: string; fg: string } | null {
  if (flags.includes('repair')) return { text: 'MEATBALL · REPARO OBRIGATÓRIO', bg: '#ea580c', fg: '#ffffff' };
  if (flags.includes('black')) return { text: 'BANDEIRA PRETA', bg: '#111827', fg: '#f8fafc' };
  if (flags.includes('yellow') || flags.includes('yellow_waving') || flags.includes('caution'))
    return { text: 'BANDEIRA AMARELA', bg: '#eab308', fg: '#0f172a' };
  if (flags.includes('blue')) return { text: 'BANDEIRA AZUL', bg: '#0284c7', fg: '#ffffff' };
  if (flags.includes('white')) return { text: 'ÚLTIMA VOLTA', bg: '#e2e8f0', fg: '#0f172a' };
  return null;
}

const DashTire: React.FC<{ cornerKey: TireCornerKey; corner: TireCorner; compound: string }> = ({
  cornerKey,
  corner,
  compound,
}) => {
  // telemetria/desgaste-num-campo-so: o mesmo desgaste do Pit Wall, estimativa incluída
  const wearView = tireWearView(corner);
  const wear = wearView.pct;
  const color =
    wear === null
      ? 'var(--text-muted)'
      : wear >= 65
      ? '#2fd675'
      : wear >= 35
      ? '#f5b82e'
      : '#fb7185';
  // interface/energia-e-pneus-ao-vivo
  const { isWet, main, unit, temp, tempTitle } = tireView(corner, compound);

  return (
    <div className="panel-inset px-2.5 py-1.5 landscape:px-2 landscape:py-1 flex flex-col gap-0.5 landscape:gap-0 min-w-0">
      <div className="flex items-center justify-between">
        <span className="text-min font-bold tracking-wider text-app-muted" title={TIRE_CORNERS[cornerKey].full}>
          {TIRE_CORNERS[cornerKey].short}
        </span>
        <span
          className="w-2 h-2 rounded-full"
          style={{ background: isWet ? '#38bdf8' : '#f43f5e' }}
          title={isWet ? 'Chuva' : 'Seco'}
        />
      </div>
      <div className="text-lg landscape:text-base font-bold tabular text-app-primary leading-tight">
        {main}
        {unit && <span className="text-min text-app-muted font-normal ml-0.5">{unit}</span>}
      </div>
      <div className="flex justify-between text-[0.7rem] landscape:text-min tabular font-semibold leading-tight">
        <span className="text-app-secondary" title={corner.live ? tempTitle : undefined}>
          {temp}
        </span>
        <span style={{ color }} title={wearView.title}>
          {wearView.text}
        </span>
      </div>
    </div>
  );
};

export const CompanionDashView: React.FC<{
  state: ApexState | null;
  wsConnected: boolean;
  subscribeFast: (cb: FastSubscriber) => () => void;
  onPitAction: (payload: Record<string, unknown>, pin?: string) => Promise<any>;
  onSwitchToFocus: () => void;
}> = ({ state, wsConnected, subscribeFast, onPitAction, onSwitchToFocus }) => {
  const ledRefs = useRef<Array<HTMLDivElement | null>>([]);
  const gearRef = useRef<HTMLDivElement | null>(null);
  const speedRef = useRef<HTMLDivElement | null>(null);
  const rpmRef = useRef<HTMLSpanElement | null>(null);
  const deltaTextRef = useRef<HTMLDivElement | null>(null);
  const deltaBarRef = useRef<HTMLDivElement | null>(null);
  const leftGlowRef = useRef<HTMLDivElement | null>(null);
  const rightGlowRef = useRef<HTMLDivElement | null>(null);

  const [pin, setPin] = useState<string>(() => {
    try {
      return window.sessionStorage.getItem(PIN_STORAGE_KEY) || '';
    } catch {
      return '';
    }
  });
  const [pinModalOpen, setPinModalOpen] = useState(false);
  const [pinDraft, setPinDraft] = useState('');
  const [pinError, setPinError] = useState('');
  const [pendingAction, setPendingAction] = useState<Record<string, unknown> | null>(null);

  // interface/esc-fecha-menus: Esc faz o mesmo que o "Cancelar" do pedido de PIN
  const cancelPin = () => {
    setPinModalOpen(false);
    setPendingAction(null);
  };
  useEffect(() => {
    if (!pinModalOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') cancelPin();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [pinModalOpen]);
  const [actionToast, setActionToast] = useState('');

  const isLocalHost =
    window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost';
  const allowControls = Boolean(state?.companion?.allow_controls) || isLocalHost;

  useEffect(() => {
    const updateFast = (f: FastTelemetry) => {
      const totalLeds = 16;
      const redline = Math.max(1000, f.rpm_redline || 8200);
      const shift = Math.max(800, f.rpm_shift || redline * 0.92);
      const frac = Math.max(0, Math.min(1, (f.rpm - redline * 0.45) / (redline * 0.55)));
      const lit = Math.round(frac * totalLeds);
      const atShift = f.rpm >= shift;
      const blinkOff = atShift && Math.floor(performance.now() / 70) % 2 === 1;

      for (let i = 0; i < totalLeds; i++) {
        const el = ledRefs.current[i];
        if (!el) continue;
        if (!blinkOff && i < lit) {
          if (atShift) el.style.background = '#ef4444';
          else if (i < 6) el.style.background = '#2fd675';
          else if (i < 11) el.style.background = '#f5b82e';
          else el.style.background = '#ef4444';
          el.style.boxShadow = `0 0 10px ${el.style.background}`;
        } else {
          el.style.background = 'rgba(255,255,255,0.08)';
          el.style.boxShadow = 'none';
        }
      }

      if (gearRef.current) {
        gearRef.current.textContent = f.gear < 0 ? 'R' : f.gear === 0 ? 'N' : String(f.gear);
      }
      if (speedRef.current) {
        speedRef.current.textContent = String(Math.round(f.speed_kph));
      }
      if (rpmRef.current) {
        rpmRef.current.textContent = `${Math.round(f.rpm)} RPM`;
      }

      const d = f.delta_best_sec;
      if (deltaTextRef.current) {
        if (d === null || d === undefined) {
          deltaTextRef.current.textContent = NO_DATA;
          deltaTextRef.current.style.color = 'var(--text-muted)';
        } else {
          deltaTextRef.current.textContent = fmtDelta(d);
          deltaTextRef.current.style.color = d > 0 ? '#fb7185' : '#2fd675';
        }
      }
      if (deltaBarRef.current) {
        if (d === null || d === undefined) {
          deltaBarRef.current.style.width = '0%';
        } else {
          const pct = Math.max(4, Math.min(96, 50 + (d / 2.0) * 46));
          deltaBarRef.current.style.left = d > 0 ? '50%' : `${pct}%`;
          deltaBarRef.current.style.width = `${Math.abs(pct - 50)}%`;
          deltaBarRef.current.style.background = d > 0 ? '#ef4444' : '#10b981';
        }
      }

      // Spotter SDK: 0=Off, 1=Clear, 2=Left, 3=Right, 4=Both, 5=2Left, 6=2Right
      const clr = Number(f.car_left_right ?? 0);
      const hasLeft = clr === 2 || clr === 4 || clr === 5;
      const hasRight = clr === 3 || clr === 4 || clr === 6;
      const isBoth = clr === 4;
      if (leftGlowRef.current) {
        leftGlowRef.current.style.opacity = hasLeft ? '1' : '0';
        leftGlowRef.current.style.background = isBoth
          ? 'linear-gradient(90deg, rgba(239,68,68,0.75), transparent)'
          : 'linear-gradient(90deg, rgba(245,158,11,0.68), transparent)';
      }
      if (rightGlowRef.current) {
        rightGlowRef.current.style.opacity = hasRight ? '1' : '0';
        rightGlowRef.current.style.background = isBoth
          ? 'linear-gradient(270deg, rgba(239,68,68,0.75), transparent)'
          : 'linear-gradient(270deg, rgba(245,158,11,0.68), transparent)';
      }
    };

    return subscribeFast(updateFast);
  }, [subscribeFast]);

  const executePit = async (payload: Record<string, unknown>, overridePin?: string) => {
    const activePin = overridePin ?? pin;
    if (!isLocalHost && !activePin) {
      setPendingAction(payload);
      setPinError('');
      setPinModalOpen(true);
      return;
    }
    const res = await onPitAction(payload, isLocalHost ? undefined : activePin);
    if (res?.status === 403 && res?.pin_required) {
      setPendingAction(payload);
      setPinError(res?.error || 'PIN inválido. Tente novamente.');
      setPinModalOpen(true);
      return;
    }
    if (res?.ok) {
      setActionToast(res.message || 'Comando enviado');
      window.setTimeout(() => setActionToast(''), 2200);
    } else if (res?.error) {
      setActionToast(res.error);
      window.setTimeout(() => setActionToast(''), 2600);
    }
  };

  const confirmPin = async () => {
    const clean = pinDraft.trim();
    if (!/^\d{4}$/.test(clean)) {
      setPinError('Digite os 4 dígitos do PIN exibido no PC.');
      return;
    }
    setPin(clean);
    try {
      window.sessionStorage.setItem(PIN_STORAGE_KEY, clean);
    } catch {
    }
    setPinModalOpen(false);
    setPinDraft('');
    setPinError('');
    if (pendingAction) {
      const act = pendingAction;
      setPendingAction(null);
      await executePit(act, clean);
    }
  };

  const sess = state?.session;
  const fuel = state?.fuel;
  const timing = state?.timing;
  const tires = state?.tires;
  const flagBanner = flagBannerInfo((sess?.active_flags ?? []).filter((f) => f !== 'repair' || hasCap(state, 'repair_flag')));
  const emptyCorner: TireCorner = { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null };
  // interface/sem-dado-com-motivo e interface/botao-sem-acao-desabilitado
  const isConnected = Boolean(sess?.connected);
  const range = rangeView(fuel);
  const boxNote = pitInGameNote(state);
  const fuelCtx = {
    game: gameName(state),
    connected: isConnected,
    avg: fuel?.avg_per_lap_l,
    range: range.laps,
    margin: fuel?.margin_laps,
  };
  const lastLapReason = lapMissingReason(timing?.last_lap_sec, isConnected);
  const bestLapReason = lapMissingReason(timing?.best_lap_sec, isConnected);
  const deltaReason = deltaMissingReason(timing?.delta_best_sec, isConnected);
  const pitReason = (action: string) => pitDisabledReason(action, fuelCtx);
  const pitHint = pitReason('tires_all') ?? (pitReason('fuel_auto') ? `Abastecer: ${pitReason('fuel_auto')}` : null);
  const footerButtons = [
    { spec: PIT_BUTTONS.find((b) => b.action === 'fuel_auto')!, payload: { action: 'fuel_auto' }, tone: 'plain', icon: 'fuel' },
    { spec: PIT_BUTTONS.find((b) => b.action === 'tires_all')!, payload: { action: 'tires_all' }, tone: 'plain', icon: '' },
    { spec: PIT_BUTTONS.find((b) => b.action === 'clear')!, payload: { action: 'clear' }, tone: 'plain', icon: 'clear' },
    { spec: BOX_CALL_BUTTON, payload: { action: 'chat', macro: 1 }, tone: 'call', icon: 'flag' },
    { spec: { action: 'chat', ...CHAT_MACROS[1] }, payload: { action: 'chat', macro: 2 }, tone: 'plain', icon: '' },
    { spec: { action: 'chat', ...CHAT_MACROS[5] }, payload: { action: 'chat', macro: 6 }, tone: 'plain', icon: '' },
  ];

  return (
    // O painel do celular é escuro fixo: as cores do tema (inclusive as do botão desativado) são as do escuro
    <div data-theme="dark" className="relative mobile-app-shell bg-[#06080c] text-slate-100 flex flex-col select-none">
      <div
        ref={leftGlowRef}
        className="pointer-events-none fixed inset-y-0 left-0 w-10 z-20 transition-opacity duration-100 opacity-0"
      />
      <div
        ref={rightGlowRef}
        className="pointer-events-none fixed inset-y-0 right-0 w-10 z-20 transition-opacity duration-100 opacity-0"
      />

      <header
        className="shrink-0 pb-1.5 border-b border-white/10 bg-[#090c12]"
        style={{
          paddingTop: 'max(0.5rem, env(safe-area-inset-top))',
          paddingLeft: 'max(0.75rem, env(safe-area-inset-left))',
          paddingRight: 'max(0.75rem, env(safe-area-inset-right))',
        }}
      >
        <div className="grid gap-1 h-3 sm:h-4 landscape:h-2.5 mb-1.5 landscape:mb-1" style={{ gridTemplateColumns: 'repeat(16, minmax(0, 1fr))' }}>
          {Array.from({ length: 16 }).map((_, i) => (
            <div
              key={i}
              ref={(el) => {
                ledRefs.current[i] = el;
              }}
              className="rounded-sm transition-colors duration-75"
              style={{ background: 'rgba(255,255,255,0.08)' }}
            />
          ))}
        </div>

        <div className="flex items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            {wsConnected ? (
              <Wifi className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            ) : (
              <WifiOff className="w-3.5 h-3.5 text-rose-400 shrink-0" />
            )}
            <span className="font-bold tabular text-slate-200 truncate">
              {sess?.connected ? `P${sess.position}/${sess.total_cars} · V${sess.lap}` : 'AGUARDANDO SESSÃO'}
            </span>
            <span ref={rpmRef} className="text-slate-400 tabular hidden sm:inline">
              0 RPM
            </span>
          </div>

          <button
            onClick={onSwitchToFocus}
            className="h-7 px-2.5 rounded-lg bg-white/10 hover:bg-white/15 border border-white/15 text-[0.7rem] font-semibold flex items-center gap-1.5 shrink-0"
          >
            <Disc className="w-3.5 h-3.5 text-sky-400" />
            Modo Foco IA
          </button>
        </div>

        {flagBanner && (
          <div
            className="mt-2 py-1 px-3 rounded-lg text-center text-xs font-extrabold tracking-widest uppercase"
            style={{ background: flagBanner.bg, color: flagBanner.fg }}
          >
            {flagBanner.text}
          </div>
        )}

        {/* Voz do engenheiro: mesma fase e mesma legenda das outras telas */}
        <VoiceStatusStrip
          voice={state?.voice}
          feed={state?.feed}
          simConnected={Boolean(sess?.connected)}
          game={gameName(state)}
          className="mt-1.5 text-slate-200"
        />
      </header>

      <main
        className="flex-1 min-h-0 overflow-y-auto mobile-scroll-area py-2.5 landscape:py-2 flex flex-col landscape:grid landscape:grid-cols-12 landscape:items-stretch gap-2"
        style={{
          paddingLeft: 'max(0.625rem, env(safe-area-inset-left))',
          paddingRight: 'max(0.625rem, env(safe-area-inset-right))',
        }}
      >
        <section className="landscape:col-span-5 flex flex-col justify-between gap-1.5 panel-card p-2.5 border-white/10 bg-[#0d121a] shrink-0">
          <div className="flex items-center justify-around gap-3 my-auto">
            <div className="text-center">
              <div className="text-min uppercase tracking-widest text-slate-400">Marcha</div>
              <div
                ref={gearRef}
                className="text-6xl sm:text-7xl landscape:text-6xl font-extrabold leading-none tabular text-white"
              >
                N
              </div>
            </div>
            <div className="text-center">
              <div className="text-min uppercase tracking-widest text-slate-400">km/h</div>
              <div
                ref={speedRef}
                className="text-4xl sm:text-6xl landscape:text-4xl font-bold leading-none tabular text-sky-400"
              >
                0
              </div>
            </div>
          </div>

          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-min uppercase tracking-wider text-slate-400">Delta</span>
              <div
                ref={deltaTextRef}
                title={deltaReason ?? 'Diferença para a sua melhor volta'}
                className="text-xl landscape:text-lg font-bold tabular leading-none text-slate-400"
              >
                --
              </div>
            </div>
            <NoDataHint text={deltaReason ? `Sem delta: ${deltaReason}` : null} className="!text-slate-400" />
            <div className="relative h-2 rounded-full overflow-hidden bg-white/10">
              <div className="absolute left-1/2 inset-y-0 w-px bg-white/30 z-10" />
              <div ref={deltaBarRef} className="absolute inset-y-0 transition-all duration-75" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 pt-1.5 landscape:pt-1 border-t border-white/10 tabular">
            <div>
              <div className="text-min uppercase text-slate-400">Última</div>
              <div className="text-base sm:text-lg landscape:text-base font-bold text-white leading-tight">
                {lastLapReason ? <NoData reason={lastLapReason} text={fmtLapTime(null)} /> : fmtLapTime(timing?.last_lap_sec)}
              </div>
            </div>
            <div className="text-right">
              <div className="text-min uppercase text-slate-400">Melhor</div>
              <div className="text-base sm:text-lg landscape:text-base font-bold text-sky-400 leading-tight">
                {bestLapReason ? <NoData reason={bestLapReason} text={fmtLapTime(null)} /> : fmtLapTime(timing?.best_lap_sec)}
              </div>
            </div>
          </div>
        </section>

        <section className="landscape:col-span-7 flex flex-col gap-2 landscape:gap-1.5 min-h-0 shrink-0 landscape:shrink">
          <div className="panel-card p-2.5 landscape:p-2 border-white/10 bg-[#0d121a] grid grid-cols-3 gap-2 text-center tabular shrink-0">
            <div>
              <div className="text-min uppercase text-slate-400 flex items-center justify-center gap-1">
                <Flame className="w-3 h-3 text-amber-400" /> Tanque
              </div>
              <div className="text-xl sm:text-2xl landscape:text-xl font-bold text-white leading-tight">
                {fmtLiters(fuel?.level_l)}
              </div>
            </div>
            <div>
              <div className="text-min uppercase text-slate-400" title={range.energyTitle}>{range.label}</div>
              <div className="text-xl sm:text-2xl landscape:text-xl font-bold text-sky-400 leading-tight">
                {fuelMissingReason('range', fuelCtx) ? (
                  <NoData reason={fuelMissingReason('range', fuelCtx)} />
                ) : (
                  <span title="voltas">{fmtLaps(range.laps)}</span>
                )}
              </div>
            </div>
            <div>
              <div className="text-min uppercase text-slate-400">Margem</div>
              <div
                className="text-xl sm:text-2xl landscape:text-xl font-bold leading-tight"
                style={{
                  color:
                    fuel?.margin_laps !== null && fuel?.margin_laps !== undefined
                      ? fuel.margin_laps >= 0
                        ? '#2fd675'
                        : '#fb7185'
                      : '#94a3b8',
                }}
              >
                {fuelMissingReason('margin', fuelCtx) ? (
                  <NoData reason={fuelMissingReason('margin', fuelCtx)} />
                ) : (
                  <span title="voltas">{fmtLapsSigned(fuel?.margin_laps)}</span>
                )}
              </div>
            </div>
            <EnergyChip state={state} className="col-span-3 text-xs text-slate-300" />
            <NoDataHint text={fuelMissingHint(fuelCtx, ['range', 'margin'])} className="col-span-3 !text-slate-400" />
          </div>

          <div className="panel-card p-2.5 landscape:p-2 border-white/10 bg-[#0d121a] flex-1 flex flex-col justify-center gap-1.5 landscape:gap-1 min-h-0">
            <div className="flex items-center justify-between text-min uppercase text-slate-400 shrink-0">
              <span title="Stint: voltas desde a última parada no box">Pneus · Stint {fmtLapCount(tires?.stint_laps ?? 0)}</span>
              <span>{tires?.compound === 'W' ? 'CHUVA' : 'SECO'}</span>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <DashTire cornerKey="fl" corner={tires?.fl ?? emptyCorner} compound={tires?.compound ?? 'D'} />
              <DashTire cornerKey="fr" corner={tires?.fr ?? emptyCorner} compound={tires?.compound ?? 'D'} />
              <DashTire cornerKey="rl" corner={tires?.rl ?? emptyCorner} compound={tires?.compound ?? 'D'} />
              <DashTire cornerKey="rr" corner={tires?.rr ?? emptyCorner} compound={tires?.compound ?? 'D'} />
            </div>
          </div>
        </section>
      </main>

      <footer
        className="shrink-0 pt-2 landscape:pt-1.5 border-t border-white/10 bg-[#090c12]"
        style={{
          paddingBottom: 'max(0.625rem, env(safe-area-inset-bottom))',
          paddingLeft: 'max(0.75rem, env(safe-area-inset-left))',
          paddingRight: 'max(0.75rem, env(safe-area-inset-right))',
        }}
      >
        {boxNote !== null ? (
          <div data-pit-in-game className="text-center text-xs text-slate-400 py-1">
            {boxNote}
          </div>
        ) : !allowControls ? (
          <div className="flex items-center justify-center gap-2 text-xs text-slate-400 py-1">
            <Lock className="w-3.5 h-3.5" />
            <span>Só leitura: para comandar o box daqui, ligue os comandos com PIN nas Configurações do PC</span>
          </div>
        ) : (
          <div className="space-y-1.5">
            {actionToast && (
              <div className="text-center text-xs font-semibold text-sky-300">{actionToast}</div>
            )}
            {pitHint && (
              <div data-no-data-hint className="text-center text-min text-slate-400">
                {pitHint}
              </div>
            )}
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
              {footerButtons.map((b, idx) => {
                const reason = pitReason(b.spec.action);
                return (
                  <button
                    key={idx}
                    data-pit-action={b.spec.action}
                    onClick={() => executePit(b.payload)}
                    disabled={reason !== null}
                    title={reason ?? b.spec.title}
                    className={`h-9 landscape:h-8 rounded-lg border text-xs font-semibold flex items-center justify-center gap-1 px-1 active:scale-95 disabled:cursor-not-allowed ${
                      b.tone === 'call'
                        ? 'bg-rose-500/20 hover:bg-rose-500/30 border-rose-500/40 text-rose-200'
                        : 'bg-white/10 hover:bg-white/15 border-white/10'
                    }`}
                  >
                    {b.icon === 'fuel' && <Droplets className="w-3.5 h-3.5 text-sky-400 shrink-0" />}
                    {b.icon === 'clear' && <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />}
                    {b.icon === 'flag' && <Flag className="w-3.5 h-3.5 shrink-0" />}
                    <span className="truncate">{b.spec.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </footer>

      {pinModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Digite o PIN de 4 dígitos"
            className="w-full max-w-xs rounded-2xl border border-white/15 bg-[#101620] p-5 space-y-3"
          >
            <div className="flex items-center gap-2 text-base font-bold">
              <Lock className="w-4 h-4 text-sky-400" /> Digite o PIN de 4 dígitos
            </div>
            <p className="text-xs text-slate-400">
              Confira o código exibido em Configurações → Celular, OBS e janela no PC principal.
            </p>
            <input
              type="tel"
              inputMode="numeric"
              maxLength={4}
              value={pinDraft}
              onChange={(e) => setPinDraft(e.target.value.replace(/\D/g, '').slice(0, 4))}
              placeholder="0000"
              className="w-full h-12 rounded-xl bg-[#070a10] border border-white/20 text-center text-2xl font-bold tracking-[0.4em] tabular"
            />
            {pinError && <div className="text-xs text-rose-400 font-medium">{pinError}</div>}
            <div className="flex gap-2 pt-1">
              <button
                onClick={cancelPin}
                className="flex-1 h-10 rounded-xl bg-white/10 text-xs font-semibold"
              >
                Cancelar
              </button>
              <button
                onClick={confirmPin}
                className="flex-1 h-10 rounded-xl bg-sky-500 text-white text-xs font-bold"
              >
                Desbloquear
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
