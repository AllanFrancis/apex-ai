import React, { useEffect, useRef, useState } from 'react';
import {
  Droplets,
  Flame,
  Flag,
  Send,
  Sparkles,
  Wrench,
  XCircle,
} from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { ApexState, TireCorner } from '../types/telemetry';
import { InputsCanvas } from '../components/InputsCanvas';
import { StandingsTable } from '../components/StandingsTable';
import { TrackMapCanvas } from '../components/TrackMapCanvas';
import { VoiceWaveCanvas } from '../components/VoiceWaveCanvas';

const QUICK_PROMPTS = [
  'Quanto combustível?',
  'O que tá no box?',
  'Qual o gap?',
  'Vale parar agora?',
  'Como tá o clima?',
];

const TireCell: React.FC<{ label: string; corner: TireCorner; compound: string }> = ({
  label,
  corner,
  compound,
}) => {
  const isWet = compound === 'W';
  return (
    <div className="rounded-lg bg-white/[0.025] border border-white/[0.05] p-2 flex flex-col gap-0.5">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold text-slate-400">{label}</span>
        <span
          className={`w-2 h-2 rounded-full ${isWet ? 'bg-sky-400' : 'bg-rose-400'}`}
          title={isWet ? 'Chuva' : 'Seco'}
        />
      </div>
      <div className="text-[14px] font-semibold tabular text-slate-100">
        {corner.cold_pressure_bar !== null ? `${corner.cold_pressure_bar.toFixed(2)}` : '--'}
        <span className="text-[9.5px] text-slate-500 font-normal ml-0.5">bar</span>
      </div>
      <div className="text-[10px] tabular text-slate-500 flex justify-between">
        <span>{corner.last_pit_temp_c !== null ? `${corner.last_pit_temp_c}°C` : '--°C'}</span>
        <span>{corner.last_pit_wear_pct !== null ? `${corner.last_pit_wear_pct}%` : '--%'}</span>
      </div>
    </div>
  );
};

export const PitWallView: React.FC<{
  state: ApexState | null;
  subscribeFast: (cb: FastSubscriber) => () => void;
  onSendCommand: (text: string) => Promise<unknown>;
  onPitAction: (payload: Record<string, unknown>) => Promise<unknown>;
}> = ({ state, subscribeFast, onSendCommand, onPitAction }) => {
  const [rightTab, setRightTab] = useState<'standings' | 'relative' | 'map'>('standings');
  const [cmdText, setCmdText] = useState('');
  const [sending, setSending] = useState(false);
  const feedEndRef = useRef<HTMLDivElement | null>(null);

  const feedLen = state?.feed.length ?? 0;
  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [feedLen]);

  const submitCommand = async (raw?: string) => {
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

  const delta = timing?.delta_best_sec ?? null;
  const deltaPositive = delta !== null && delta > 0;
  const deltaPct = delta === null ? 50 : Math.max(4, Math.min(96, 50 + (delta / 2.0) * 46));

  const fuelHistory = fuel?.history ?? [];
  const maxFuel = Math.max(10, fuel?.max_capacity_l ?? 100, ...fuelHistory.map((p) => p.fuel_l));

  return (
    <div className="h-full grid grid-cols-12 gap-3 min-h-0">
      {/* COLUNA ESQUERDA — Carro, Pneus, Delta */}
      <div className="col-span-3 flex flex-col gap-3 min-h-0 min-w-0">
        {/* Carro & Inputs 60Hz */}
        <section className="panel-card p-3.5 flex flex-col gap-2.5">
          <div className="flex items-center justify-between">
            <span className="panel-label">Carro & Inputs</span>
            <span className="text-[10px] font-medium text-emerald-400 tabular">30 Hz</span>
          </div>
          <InputsCanvas subscribeFast={subscribeFast} />
          <div className="grid grid-cols-3 gap-1.5 pt-1 border-t border-white/[0.05]">
            <div className="rounded-lg bg-white/[0.025] px-2 py-1.5">
              <div className="text-[9.5px] text-slate-500">Água</div>
              <div className="text-[12px] font-semibold tabular text-slate-200">
                {diag?.water_temp_c !== null && diag?.water_temp_c !== undefined
                  ? `${diag.water_temp_c.toFixed(0)}°C`
                  : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-white/[0.025] px-2 py-1.5">
              <div className="text-[9.5px] text-slate-500">Óleo</div>
              <div className="text-[12px] font-semibold tabular text-slate-200">
                {diag?.oil_temp_c !== null && diag?.oil_temp_c !== undefined
                  ? `${diag.oil_temp_c.toFixed(0)}°C`
                  : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-white/[0.025] px-2 py-1.5">
              <div className="text-[9.5px] text-slate-500">Freio</div>
              <div className="text-[12px] font-semibold tabular text-sky-300">
                {diag?.brake_bias_pct !== null && diag?.brake_bias_pct !== undefined
                  ? `${diag.brake_bias_pct.toFixed(1)}%`
                  : '--'}
              </div>
            </div>
          </div>
          {((diag?.pit_repair_left_sec ?? 0) > 0 || (diag?.pit_opt_repair_left_sec ?? 0) > 0) && (
            <div className="px-2.5 py-1.5 rounded-lg bg-rose-500/15 border border-rose-400/30 text-[11px] font-medium text-rose-200 flex items-center gap-1.5 tabular">
              <Wrench className="w-3.5 h-3.5" />
              <span>
                Reparo: obr. {diag?.pit_repair_left_sec ?? 0}s · opc. {diag?.pit_opt_repair_left_sec ?? 0}s
              </span>
            </div>
          )}
        </section>

        {/* Pneus */}
        <section className="panel-card p-3.5 flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <span className="panel-label">Pneus · Stint {tires?.stint_laps ?? 0}v</span>
            <span className="text-[10px] font-medium text-slate-400 uppercase">
              {tires?.wear_level ?? 'baixo'}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            <TireCell label="FL" corner={tires?.fl ?? { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null }} compound={tires?.compound ?? 'D'} />
            <TireCell label="FR" corner={tires?.fr ?? { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null }} compound={tires?.compound ?? 'D'} />
            <TireCell label="RL" corner={tires?.rl ?? { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null }} compound={tires?.compound ?? 'D'} />
            <TireCell label="RR" corner={tires?.rr ?? { cold_pressure_bar: null, last_pit_temp_c: null, last_pit_wear_pct: null }} compound={tires?.compound ?? 'D'} />
          </div>
        </section>

        {/* Voltas & Delta Bar */}
        <section className="panel-card p-3.5 flex-1 flex flex-col justify-center gap-3 min-h-0">
          <div className="flex items-center justify-between">
            <span className="panel-label">Ritmo & Delta</span>
            <span
              className={`text-[15px] font-bold tabular ${
                delta === null ? 'text-slate-400' : deltaPositive ? 'text-rose-400' : 'text-emerald-400'
              }`}
            >
              {delta === null ? '--.---s' : `${delta > 0 ? '+' : ''}${delta.toFixed(3)}s`}
            </span>
          </div>

          {/* Barra Delta F1 */}
          <div className="relative h-2.5 rounded-full bg-white/[0.06] overflow-hidden">
            <div className="absolute left-1/2 top-0 bottom-0 w-px bg-white/30 z-10" />
            {delta !== null && (
              <div
                className={`absolute top-0 bottom-0 transition-all duration-100 ${
                  deltaPositive ? 'bg-rose-500/80' : 'bg-emerald-400/80'
                }`}
                style={{
                  left: deltaPositive ? '50%' : `${deltaPct}%`,
                  width: `${Math.abs(deltaPct - 50)}%`,
                }}
              />
            )}
          </div>

          <div className="grid grid-cols-2 gap-2 pt-1 border-t border-white/[0.05]">
            <div>
              <div className="text-[9.5px] uppercase tracking-wider text-slate-500">Última</div>
              <div className="text-[16px] font-bold tabular text-slate-100">
                {timing?.last_lap_str ?? '-:--.---'}
              </div>
            </div>
            <div className="text-right">
              <div className="text-[9.5px] uppercase tracking-wider text-slate-500">Melhor</div>
              <div className="text-[16px] font-bold tabular text-sky-300">
                {timing?.best_lap_str ?? '-:--.---'}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between text-[10.5px] text-slate-400 tabular pt-0.5">
            <span>
              Ótimo:{' '}
              <strong className={timing?.delta_opt_sec !== null && timing?.delta_opt_sec !== undefined ? (timing.delta_opt_sec > 0 ? 'text-rose-300' : 'text-emerald-300') : 'text-slate-300'}>
                {timing?.delta_opt_sec !== null && timing?.delta_opt_sec !== undefined
                  ? `${timing.delta_opt_sec > 0 ? '+' : ''}${timing.delta_opt_sec.toFixed(3)}s`
                  : '--'}
              </strong>
            </span>
            <span>Voltas: <strong className="text-slate-200">{state?.session.lap ?? 0}</strong></span>
          </div>
        </section>
      </div>

      {/* COLUNA CENTRAL — Hero Radio do Engenheiro + Dock Compacto de Box */}
      <div className="col-span-5 flex flex-col gap-3 min-h-0 min-w-0">
        {/* Hero Radio */}
        <section className="panel-card p-4 flex-1 flex flex-col gap-3 min-h-0">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="w-7 h-7 rounded-lg bg-sky-500/15 border border-sky-400/25 flex items-center justify-center text-sky-300">
                <Sparkles className="w-4 h-4" />
              </span>
              <div>
                <div className="text-[13px] font-semibold text-white">Rádio do Engenheiro</div>
                <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
                  <span className="capitalize">{state?.voice.stt_provider ?? 'whisper'} local</span>
                  <span>·</span>
                  <span className="capitalize">{state?.voice.tts_provider ?? 'piper'} local</span>
                  {state?.voice.ptt_binding && (
                    <>
                      <span>·</span>
                      <span className="text-sky-300">PTT: {state.voice.ptt_formatted}</span>
                    </>
                  )}
                </div>
              </div>
            </div>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                state?.voice.is_speaking
                  ? 'bg-sky-500/15 border-sky-400/35 text-sky-300'
                  : state?.voice.enabled
                  ? 'bg-emerald-500/10 border-emerald-400/30 text-emerald-300'
                  : 'bg-white/[0.04] border-white/[0.08] text-slate-400'
              }`}
            >
              {state?.voice.is_speaking
                ? 'FALANDO'
                : state?.voice.status === 'ptt_recording'
                ? 'PTT ATIVO'
                : state?.voice.enabled
                ? 'ESCUTANDO'
                : 'PAUSADO'}
            </span>
          </div>

          <div className="px-3 py-1.5 rounded-xl bg-[#0B0F14] border border-white/[0.05]">
            <VoiceWaveCanvas subscribeFast={subscribeFast} />
          </div>

          {/* Historico de mensagens estilo chat */}
          <div className="flex-1 overflow-auto space-y-2 pr-1 min-h-0">
            {(state?.feed ?? []).length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center px-6">
                <div className="text-[13px] font-medium text-slate-300 mb-1">
                  Pronto no rádio, piloto.
                </div>
                <div className="text-[11.5px] text-slate-500">
                  Chame “Apex” ou “Engenheiro”, segure seu PTT ou clique numa pergunta rápida abaixo.
                </div>
              </div>
            ) : (
              (state?.feed ?? []).map((item, idx) => {
                const isPilot = item.kind === 'pilot';
                const isPit = item.kind === 'pit';
                return (
                  <div
                    key={`${item.time}-${idx}`}
                    className={`flex ${isPilot ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-[88%] rounded-xl px-3 py-2 text-[12px] leading-relaxed ${
                        isPilot
                          ? 'bg-sky-500/15 border border-sky-400/25 text-sky-50'
                          : isPit
                          ? 'bg-amber-500/10 border border-amber-400/25 text-amber-100'
                          : 'bg-white/[0.04] border border-white/[0.06] text-slate-100'
                      }`}
                    >
                      <div className="flex items-center gap-2 mb-0.5 text-[9.5px] font-semibold tracking-wider opacity-65">
                        <span>{item.tag}</span>
                        <span className="tabular">{item.time}</span>
                      </div>
                      <div>{item.text}</div>
                    </div>
                  </div>
                );
              })
            )}
            <div ref={feedEndRef} />
          </div>

          {/* Chips rapidos */}
          <div className="flex flex-wrap gap-1.5">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                onClick={() => submitCommand(q)}
                className="px-2.5 py-1 rounded-full bg-white/[0.035] hover:bg-sky-500/15 border border-white/[0.07] hover:border-sky-400/35 text-[11px] text-slate-300 hover:text-sky-200 transition"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input de comando */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitCommand();
            }}
            className="flex items-center gap-2"
          >
            <input
              type="text"
              value={cmdText}
              onChange={(e) => setCmdText(e.target.value)}
              placeholder="Pergunte ao Apex ou peça um comando (ex: apenas abastecer 50 litros)..."
              className="flex-1 min-w-0 h-10 px-3.5 rounded-xl bg-[#0B0F14] border border-white/[0.09] focus:border-sky-400/60 focus:outline-none text-[12.5px] text-slate-100 placeholder:text-slate-500"
            />
            <button
              type="submit"
              disabled={sending || !cmdText.trim()}
              className="h-10 px-4 shrink-0 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 font-semibold text-[12px] flex items-center gap-1.5 transition"
            >
              <Send className="w-3.5 h-3.5" />
              Enviar
            </button>
          </form>
        </section>

        {/* Dock Compacto de Box & Chat */}
        <section className="panel-card p-3 flex flex-col gap-2">
          <div className="flex items-center justify-between text-[10.5px]">
            <span className="panel-label">Pit & Chat Rápido</span>
            <span className="text-slate-400 truncate max-w-[300px]">
              {sched?.has_any_service
                ? `Box: ${sched.fuel_enabled ? `${sched.fuel_liters.toFixed(0)}L` : ''} ${
                    sched.tires.length ? `· ${sched.tires_summary}` : ''
                  } ${sched.windshield_tearoff ? '· Vidro' : ''} ${sched.fast_repair ? '· Fast Repair' : ''}`
                : 'Box: nenhum serviço marcado'}
            </span>
          </div>

          <div className="grid grid-cols-4 gap-1.5">
            <button
              onClick={() => onPitAction({ action: 'fuel_auto' })}
              className="h-8 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.07] text-[11px] font-medium text-slate-100 transition flex items-center justify-center gap-1"
            >
              <Droplets className="w-3 h-3 text-sky-400" /> Comb. Fim
            </button>
            <button
              onClick={() => onPitAction({ action: 'tires_all' })}
              className="h-8 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.07] text-[11px] font-medium text-slate-100 transition"
            >
              4 Pneus
            </button>
            <button
              onClick={() => onPitAction({ action: 'tires_none' })}
              className="h-8 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.07] text-[11px] font-medium text-slate-100 transition"
            >
              Sem Pneus
            </button>
            <button
              onClick={() => onPitAction({ action: 'box_this_lap' })}
              className="h-8 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-400/40 text-[11px] font-semibold text-rose-200 transition flex items-center justify-center gap-1"
            >
              <Flag className="w-3 h-3" /> Box Volta
            </button>
            <button
              onClick={() => onPitAction({ action: 'windshield' })}
              className="h-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.06] text-[10.5px] text-slate-300 transition"
            >
              Para-brisa
            </button>
            <button
              onClick={() => onPitAction({ action: 'fast_repair' })}
              className="h-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.06] text-[10.5px] text-slate-300 transition flex items-center justify-center gap-1"
            >
              <Wrench className="w-3 h-3 text-amber-400" /> Fast Repair
            </button>
            <button
              onClick={() => onPitAction({ action: 'chat', macro: 5 })}
              className="h-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.06] text-[10.5px] text-slate-300 transition"
            >
              Obrigado (#5)
            </button>
            <button
              onClick={() => onPitAction({ action: 'clear' })}
              className="h-7 rounded-lg bg-white/[0.03] hover:bg-rose-500/15 border border-white/[0.06] hover:border-rose-400/30 text-[10.5px] text-slate-300 hover:text-rose-200 transition flex items-center justify-center gap-1"
            >
              <XCircle className="w-3 h-3" /> Limpar Box
            </button>
          </div>
        </section>
      </div>

      {/* COLUNA DIREITA — Grid/Relative/Mapa + Combustivel + Direcao de Prova */}
      <div className="col-span-4 flex flex-col gap-3 min-h-0 min-w-0">
        {/* Standings / Relative / Mapa */}
        <section className="panel-card p-3 flex-[1.55] flex flex-col gap-2 min-h-0">
          <div className="flex items-center justify-between gap-2">
            <span className="panel-label">Pista & Grid</span>
            <div className="flex bg-[#0B0F14] rounded-lg p-0.5 border border-white/[0.06]">
              {(['standings', 'relative', 'map'] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setRightTab(t)}
                  className={`px-2.5 py-1 rounded-md text-[10px] font-semibold uppercase tracking-wider transition ${
                    rightTab === t
                      ? 'bg-sky-500/20 text-sky-300'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {t === 'standings' ? 'Grid' : t === 'relative' ? 'Relative' : 'Mapa'}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 min-h-0 overflow-hidden">
            {rightTab === 'map' ? (
              <TrackMapCanvas
                points={state?.track_map_points ?? null}
                rivals={state?.standings ?? []}
                pitExit={pit?.exit_projection ?? null}
                height={260}
              />
            ) : (
              <StandingsTable
                rows={rightTab === 'relative' ? state?.relative ?? [] : state?.standings ?? []}
                mode={rightTab}
                compact
              />
            )}
          </div>
        </section>

        {/* Combustivel */}
        <section className="panel-card p-3.5 flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <span className="panel-label flex items-center gap-1.5">
              <Flame className="w-3 h-3 text-amber-400" /> Combustível
            </span>
            {fuel?.auto_fuel?.enabled && (
              <span className="px-1.5 py-0.5 rounded text-[9.5px] font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-400/25">
                AUTO-FUEL
              </span>
            )}
          </div>

          <div className="grid grid-cols-3 gap-2 items-end">
            <div>
              <div className="text-[9.5px] text-slate-500">Tanque</div>
              <div className="text-[20px] font-bold tabular text-white leading-tight">
                {fuel ? fuel.level_l.toFixed(1) : '--'}
                <span className="text-[11px] font-normal text-slate-500 ml-0.5">L</span>
              </div>
            </div>
            <div>
              <div className="text-[9.5px] text-slate-500">Autonomia</div>
              <div className="text-[20px] font-bold tabular text-sky-300 leading-tight">
                {fuel?.laps_remaining !== null && fuel?.laps_remaining !== undefined
                  ? fuel.laps_remaining.toFixed(1)
                  : '--'}
                <span className="text-[11px] font-normal text-slate-500 ml-0.5">v</span>
              </div>
            </div>
            <div className="text-right">
              <div className="text-[9.5px] text-slate-500">Média/v</div>
              <div className="text-[15px] font-semibold tabular text-slate-200 leading-tight">
                {fuel?.avg_per_lap_l !== null && fuel?.avg_per_lap_l !== undefined
                  ? `${fuel.avg_per_lap_l.toFixed(2)} L`
                  : '--'}
              </div>
            </div>
          </div>

          {/* Sparkline SVG leve */}
          {fuelHistory.length >= 2 && (
            <svg viewBox="0 0 240 34" className="w-full h-8 overflow-visible">
              <polyline
                fill="none"
                stroke="#38bdf8"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={fuelHistory
                  .map((p, i) => {
                    const x = (i / (fuelHistory.length - 1)) * 240;
                    const y = 30 - (p.fuel_l / maxFuel) * 26;
                    return `${x},${y}`;
                  })
                  .join(' ')}
              />
            </svg>
          )}
        </section>

        {/* Direcao de Prova */}
        <section className="panel-card p-3 flex flex-col gap-1.5 min-h-[104px] max-h-[126px] shrink-0">
          <span className="panel-label">Direção de Prova</span>
          <div className="overflow-auto space-y-1.5 pr-1 flex-1 min-h-0">
            {(state?.race_control ?? []).length === 0 ? (
              <div className="text-[11px] text-slate-500">Sem eventos registrados.</div>
            ) : (
              [...(state?.race_control ?? [])].reverse().slice(0, 6).map((ev, i) => (
                <div key={`${ev.time}-${i}`} className="flex items-center gap-2 text-[10.5px] leading-snug tabular">
                  <span className="text-slate-500 shrink-0">{ev.time}</span>
                  <span className="text-slate-200 truncate">{ev.text}</span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
};
