import React, { useState } from 'react';
import { Check, Copy, Lock, Unlock } from 'lucide-react';
import type { ApexState } from '../types/telemetry';

const OVERLAY_LIST: Array<{ id: string; title: string; desc: string }> = [
  { id: 'standings', title: 'Standings BO2', desc: 'Grid com bandeiras, logos das marcas e ±iRating' },
  { id: 'relative', title: 'Relative BO2', desc: 'Carros ao redor com cores por volta relativa' },
  { id: 'spotter_rejoin', title: 'Spotter + Rejoin', desc: 'Aviso lateral e segurança ao retornar à pista' },
  { id: 'inputs', title: 'Inputs 60 Hz', desc: 'Pedais, volante, marcha e barra LED de RPM' },
  { id: 'radar', title: 'Radar Forza', desc: 'Proximidade lateral no centro da tela' },
  { id: 'pit_lane', title: 'Pit Lane Bar', desc: 'Velocidade, limite do pit e tempo de reparo' },
  { id: 'delta_bar', title: 'Delta Bar F1', desc: 'Delta ao vivo contra melhor e ótima volta' },
  { id: 'mini_fuel', title: 'Mini Combustível', desc: 'Tanque, autonomia, margem e box sugerido' },
  { id: 'track_map', title: 'Mapa da Pista', desc: 'Posição dos carros + Pit Exit Ghost' },
];

export const OverlaysObsView: React.FC<{
  state: ApexState | null;
  onPatchSettings: (patch: Record<string, unknown>) => Promise<unknown>;
}> = ({ state, onPatchSettings }) => {
  const ov = state?.overlays ?? {};
  const locked = Boolean(ov.locked ?? true);
  const scale = Number(ov.scale ?? 1.0);
  const opacity = Number(ov.opacity ?? 0.95);
  const [sourceMode, setSourceMode] = useState<'url' | 'local'>('url');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const toggleOverlay = (id: string, enabled: boolean) => {
    onPatchSettings({ overlays: { [id]: { enabled } } });
  };

  const copyText = async (id: string, val: string) => {
    await navigator.clipboard.writeText(val);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1400);
  };

  const specs = state?.obs.specs ?? [];

  return (
    <div className="h-full overflow-auto space-y-3 pr-1">
      {/* Cabecalho e controles globais */}
      <section className="panel-card p-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-[16px] font-semibold text-white">Overlays Transparentes & OBS</h2>
          <p className="text-[11.5px] text-slate-400">
            Configure os 9 overlays sobre o iRacing (Borderless) ou copie os links para Browser Source no OBS.
          </p>
        </div>
        <button
          onClick={() => onPatchSettings({ overlays: { locked: !locked } })}
          className={`h-9 px-3.5 rounded-xl border text-[12px] font-semibold flex items-center gap-2 transition ${
            locked
              ? 'bg-white/[0.04] border-white/[0.1] text-slate-200 hover:bg-white/[0.08]'
              : 'bg-amber-500/20 border-amber-400/40 text-amber-200'
          }`}
        >
          {locked ? <Lock className="w-3.5 h-3.5" /> : <Unlock className="w-3.5 h-3.5" />}
          {locked ? 'Travados (click-through)' : 'Destravados (arrastar no jogo)'}
        </button>
      </section>

      {/* Sliders globais */}
      <section className="panel-card p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
        <label className="space-y-1.5">
          <div className="flex justify-between text-[11.5px]">
            <span className="text-slate-300 font-medium">Escala geral</span>
            <span className="tabular text-sky-300 font-semibold">{scale.toFixed(2)}×</span>
          </div>
          <input
            type="range"
            min={0.75}
            max={1.5}
            step={0.05}
            value={scale}
            onChange={(e) => onPatchSettings({ overlays: { scale: Number(e.target.value) } })}
            className="w-full accent-sky-400"
          />
        </label>
        <label className="space-y-1.5">
          <div className="flex justify-between text-[11.5px]">
            <span className="text-slate-300 font-medium">Opacidade geral</span>
            <span className="tabular text-sky-300 font-semibold">{Math.round(opacity * 100)}%</span>
          </div>
          <input
            type="range"
            min={0.35}
            max={1.0}
            step={0.05}
            value={opacity}
            onChange={(e) => onPatchSettings({ overlays: { opacity: Number(e.target.value) } })}
            className="w-full accent-sky-400"
          />
        </label>
      </section>

      {/* Grid de 9 Overlays */}
      <section className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
        {OVERLAY_LIST.map((item) => {
          const enabled = Boolean(ov[item.id]?.enabled);
          return (
            <button
              key={item.id}
              onClick={() => toggleOverlay(item.id, !enabled)}
              className={`panel-card p-3.5 text-left transition flex items-start justify-between gap-3 ${
                enabled ? 'ring-1 ring-sky-400/40 bg-sky-500/[0.06]' : 'hover:bg-white/[0.03]'
              }`}
            >
              <div>
                <div className="text-[13px] font-semibold text-white">{item.title}</div>
                <div className="text-[11px] text-slate-400 mt-0.5">{item.desc}</div>
              </div>
              <span
                className={`mt-0.5 w-9 h-5 rounded-full p-0.5 transition shrink-0 flex items-center ${
                  enabled ? 'bg-sky-500 justify-end' : 'bg-white/10 justify-start'
                }`}
              >
                <span className="w-4 h-4 rounded-full bg-white shadow" />
              </span>
            </button>
          );
        })}
      </section>

      {/* OBS Browser Source */}
      <section className="panel-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-[14px] font-semibold text-white">Links para OBS Studio (Browser Source)</h3>
            <p className="text-[11px] text-slate-400">
              Servidor local {state?.obs.running ? `ativo na porta ${state.obs.port}` : 'desativado'}.
            </p>
          </div>
          <div className="flex bg-[#0B0F14] rounded-lg p-0.5 border border-white/[0.06]">
            <button
              onClick={() => setSourceMode('url')}
              className={`px-2.5 py-1 rounded-md text-[10.5px] font-semibold ${
                sourceMode === 'url' ? 'bg-sky-500/20 text-sky-300' : 'text-slate-400'
              }`}
            >
              URL Local (HTTP)
            </button>
            <button
              onClick={() => setSourceMode('local')}
              className={`px-2.5 py-1 rounded-md text-[10.5px] font-semibold ${
                sourceMode === 'local' ? 'bg-sky-500/20 text-sky-300' : 'text-slate-400'
              }`}
            >
              Arquivo HTML Local
            </button>
          </div>
        </div>

        <div className="space-y-1.5">
          {specs.map((spec) => {
            const val = sourceMode === 'url' ? spec.url : spec.local_file;
            const copied = copiedId === spec.id;
            return (
              <div
                key={spec.id}
                className="flex items-center gap-2 rounded-lg bg-[#0B0F14] border border-white/[0.05] px-3 py-2"
              >
                <div className="w-72 shrink-0">
                  <div className="text-[11.5px] font-medium text-slate-200 truncate">{spec.label}</div>
                  <div className="text-[9.5px] text-slate-500 tabular">
                    {spec.width}×{spec.height}px
                  </div>
                </div>
                <input
                  readOnly
                  value={val}
                  className="flex-1 bg-transparent text-[11px] text-slate-400 focus:outline-none truncate tabular"
                />
                <button
                  onClick={() => copyText(spec.id, val)}
                  className="h-7 px-2.5 rounded-md bg-white/[0.06] hover:bg-white/[0.12] text-[10.5px] font-semibold text-slate-100 flex items-center gap-1 shrink-0"
                >
                  {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                  {copied ? 'Copiado' : 'Copiar'}
                </button>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
};
