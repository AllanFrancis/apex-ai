import React, { useState } from 'react';
import { Check, Copy, Eye, Lock, RotateCcw, Unlock } from 'lucide-react';
import { gameName, hasCap } from '../config/format';
import type { ApexState } from '../types/telemetry';
import { useHeldSlider } from '../components/VoiceOrbDock';

const OVERLAY_LIST: Array<{ id: string; title: string; desc: string }> = [
  { id: 'standings', title: 'Classificação', desc: 'Grid com bandeiras, logos das marcas e ±iRating' },
  { id: 'relative', title: 'Relativo', desc: 'Carros ao redor com cores por volta relativa' },
  { id: 'spotter_rejoin', title: 'Spotter e Retorno', desc: 'Aviso lateral e segurança ao retornar à pista' },
  { id: 'inputs', title: 'Pedais e Volante', desc: 'Pedais, volante, marcha e barra LED de RPM' },
  { id: 'radar', title: 'Radar de Proximidade', desc: 'Proximidade lateral no centro da tela' },
  { id: 'pit_lane', title: 'Barra do Box', desc: 'Velocidade, limite do box e tempo de reparo' },
  { id: 'delta_bar', title: 'Barra de Delta', desc: 'Delta ao vivo contra melhor e ótima volta' },
  { id: 'gap_rivals', title: 'Frente & Trás', desc: 'Gap ao vivo e tendência para o carro à frente e atrás' },
  { id: 'mini_fuel', title: 'Mini Combustível', desc: 'Tanque, autonomia, margem e box sugerido' },
  { id: 'track_map', title: 'Mapa da Pista', desc: 'Posição dos carros e saída do box projetada' },
  { id: 'apex_ai', title: 'Legenda do Rádio', desc: 'Legenda do rádio: o que você pediu e o que o engenheiro respondeu, com o estado da voz' },
];

/** interface/so-mostra-o-que-o-jogo-tem: a descrição no jogo que não tem aquele recurso. */
const DESC_WITHOUT: Record<string, { cap: string; desc: string }> = {
  standings: { cap: 'rating', desc: 'Grid com bandeiras e logos das marcas' },
  pit_lane: { cap: 'pit.repair_time', desc: 'Velocidade na entrada, no box e na saída' },
  delta_bar: { cap: 'delta_optimal', desc: 'Delta ao vivo contra a melhor volta' },
};

const RETRY_RESET = 'Clique em Resetar Posições para tentar de novo.';

export const OverlaysObsView: React.FC<{
  state: ApexState | null;
  onPatchSettings: (patch: Record<string, unknown>) => Promise<unknown>;
}> = ({ state, onPatchSettings }) => {
  const ov = state?.overlays ?? {};
  const locked = Boolean(ov.locked ?? true);
  // Rascunho local com espera: um envio por parada do arrasto, e o polegar não volta a cada resposta
  const sendOverlay = (key: string) => (value: number) =>
    onPatchSettings({ overlays: { [key]: value }, _silent: true });
  const scaleSlider = useHeldSlider(Number(ov.scale ?? 1.0), sendOverlay('scale'));
  const opacitySlider = useHeldSlider(Number(ov.opacity ?? 0.95), sendOverlay('opacity'));
  const rowsSlider = useHeldSlider(Number(ov.standings_rows ?? 10), sendOverlay('standings_rows'));
  const sideSlider = useHeldSlider(Number(ov.relative_each_side ?? 4), sendOverlay('relative_each_side'));
  const scale = scaleSlider.value;
  const opacity = opacitySlider.value;
  const standingsRows = rowsSlider.value;
  const relativeSide = sideSlider.value;
  const obsEnabled = Boolean(state?.obs.enabled ?? false);
  const obsPort = Number(state?.obs.port ?? 4747);
  const obsPreview = Boolean(state?.obs.preview_mode ?? false);
  // interface/obs-erro-na-tela: porta ocupada ou inválida; o texto vem pronto do app, com o que fazer
  const obsError = obsEnabled && !state?.obs.running ? String(state?.obs.error || '') : '';

  const [sourceMode, setSourceMode] = useState<'local' | 'url'>('local');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);
  const [resetMsg, setResetMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [previewError, setPreviewError] = useState('');
  const [copyError, setCopyError] = useState('');

  const toggleOverlay = (id: string, enabled: boolean) => {
    onPatchSettings({ overlays: { [id]: { enabled } }, _silent: true });
  };

  const resetPositions = async () => {
    if (resetBusy) return;
    setResetBusy(true);
    setResetMsg(null);
    // A falha fica na tela até a próxima tentativa; só a confirmação some sozinha
    try {
      const res = await fetch('/api/overlays/reset', { method: 'POST' });
      const body = await res.json().catch(() => null);
      if (res.ok && body?.ok !== false) {
        setResetMsg({ ok: true, text: 'Posições resetadas para o monitor principal' });
        window.setTimeout(() => setResetMsg((cur) => (cur?.ok ? null : cur)), 3000);
      } else {
        setResetMsg({ ok: false, text: `Não foi possível resetar agora. ${RETRY_RESET}` });
      }
    } catch {
      setResetMsg({ ok: false, text: `Sem resposta do app. ${RETRY_RESET}` });
    } finally {
      setResetBusy(false);
    }
  };

  const togglePreview = async () => {
    if (previewBusy) return;
    setPreviewBusy(true);
    setPreviewError('');
    try {
      const res = await fetch('/api/obs/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !obsPreview }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok || body?.ok === false) {
        setPreviewError(`${body?.error || 'Não foi possível mudar a prévia.'} Clique de novo para tentar.`);
      }
    } catch {
      setPreviewError('Sem resposta do app. Clique de novo para tentar.');
    } finally {
      setPreviewBusy(false);
    }
  };

  const copyText = async (id: string, val: string) => {
    setCopyError('');
    try {
      await navigator.clipboard.writeText(val);
    } catch {
      setCopyError('Não foi possível copiar. Selecione o texto e use Ctrl+C.');
      return;
    }
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1400);
  };

  const specs = state?.obs.specs ?? [];

  return (
    <div className="h-full overflow-auto space-y-3.5 pr-1 pb-4">
      <section className="panel-card p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[1rem] font-semibold text-app-primary">Overlays Transparentes & OBS</h2>
            <p className="text-[0.71875rem] text-app-muted mt-0.5">
              Controle os 11 overlays sobre o {gameName(state)} (Borderless) ou adicione no OBS Studio sem atualizar cache.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={resetPositions}
              disabled={resetBusy}
              title="Restaura escala 1.0×, opacidade 95% e traz todos os overlays para o monitor principal"
              className="h-9 px-3.5 rounded-xl action-tile text-[0.75rem] font-semibold flex items-center gap-2 transition active:scale-95"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Resetar Posições
            </button>
            <button
              onClick={() => onPatchSettings({ overlays: { locked: !locked }, _silent: true })}
              className="h-9 px-3.5 rounded-xl border text-[0.75rem] font-semibold flex items-center gap-2 transition active:scale-95"
              style={
                locked
                  ? {
                      background: 'var(--bg-tile)',
                      borderColor: 'var(--border-strong)',
                      color: 'var(--text-primary)',
                    }
                  : {
                      background: 'var(--accent-warn-soft)',
                      borderColor: 'var(--accent-warn-border)',
                      color: 'var(--accent-warn)',
                    }
              }
            >
              {locked ? <Lock className="w-3.5 h-3.5" /> : <Unlock className="w-3.5 h-3.5" />}
              {locked ? 'Travados (o clique passa para o jogo)' : 'Destravados (clique aqui para travar)'}
            </button>
          </div>
        </div>
        {resetMsg && (
          <div
            className="text-[0.71875rem] font-semibold"
            style={{ color: resetMsg.ok ? 'var(--accent-good)' : 'var(--accent-bad)' }}
          >
            {resetMsg.text}
          </div>
        )}
        {(previewError || copyError) && (
          <div role="alert" className="text-[0.71875rem] font-semibold" style={{ color: 'var(--accent-bad)' }}>
            {previewError || copyError}
          </div>
        )}
        {!locked && (
          <div className="text-[0.6875rem] text-app-muted panel-inset px-3 py-1.5">
            Destravados: arraste cada overlay no jogo até o lugar. Para travar de novo, clique em{' '}
            <strong className="text-app-secondary">Destravados</strong> ou diga <strong className="text-app-secondary">“travar overlays”</strong>.
          </div>
        )}
        {locked && (
          <div className="text-[0.6875rem] text-app-muted panel-inset px-3 py-1.5">
            Os overlays flutuantes aparecem automaticamente em pista (ou no modo demonstração). Clique em{' '}
            <strong className="text-app-secondary">Travados</strong> para destravar e exibir todos na tela para arrastar e posicionar.
          </div>
        )}
      </section>

      <section className="panel-card p-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <label className="space-y-1.5">
          <div className="flex justify-between text-[0.71875rem]">
            <span className="text-app-secondary font-medium">Escala geral</span>
            <span className="tabular font-semibold" style={{ color: 'var(--accent-sky)' }}>
              {scale.toFixed(2)}×
            </span>
          </div>
          <input
            type="range"
            min={0.75}
            max={1.5}
            step={0.05}
            value={scale}
            onPointerDown={scaleSlider.dragStart}
            onChange={(e) => scaleSlider.change(Number(e.target.value))}
            className="w-full accent-sky-500"
          />
        </label>
        <label className="space-y-1.5">
          <div className="flex justify-between text-[0.71875rem]">
            <span className="text-app-secondary font-medium">Opacidade geral</span>
            <span className="tabular font-semibold" style={{ color: 'var(--accent-sky)' }}>
              {Math.round(opacity * 100)}%
            </span>
          </div>
          <input
            type="range"
            min={0.35}
            max={1.0}
            step={0.05}
            value={opacity}
            onPointerDown={opacitySlider.dragStart}
            onChange={(e) => opacitySlider.change(Number(e.target.value))}
            className="w-full accent-sky-500"
          />
        </label>
        <label className="space-y-1.5">
          <div className="flex justify-between text-[0.71875rem]">
            <span className="text-app-secondary font-medium">Linhas na Classificação</span>
            <span className="tabular font-semibold" style={{ color: 'var(--accent-sky)' }}>
              {standingsRows}
            </span>
          </div>
          <input
            type="range"
            min={6}
            max={20}
            step={1}
            value={standingsRows}
            onPointerDown={rowsSlider.dragStart}
            onChange={(e) => rowsSlider.change(Number(e.target.value))}
            className="w-full accent-sky-500"
          />
        </label>
        <label className="space-y-1.5">
          <div className="flex justify-between text-[0.71875rem]">
            <span className="text-app-secondary font-medium">Carros por lado no Relativo</span>
            <span className="tabular font-semibold" style={{ color: 'var(--accent-sky)' }}>
              {relativeSide}
            </span>
          </div>
          <input
            type="range"
            min={2}
            max={6}
            step={1}
            value={relativeSide}
            onPointerDown={sideSlider.dragStart}
            onChange={(e) => sideSlider.change(Number(e.target.value))}
            className="w-full accent-sky-500"
          />
        </label>
        <div className="md:col-span-2 lg:col-span-4 pt-3 border-t border-app flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <img
              src={`/assets/wheels/${encodeURIComponent(state?.wheel_info?.active_model || 'generic_gt')}.png`}
              alt="Volante do overlay Pedais e Volante"
              className="w-12 h-12 object-contain shrink-0 rounded-lg p-1 border border-app"
              style={{ background: 'var(--bg-inset)' }}
            />
            <div className="min-w-0">
              <div className="text-[0.75rem] font-semibold text-app-primary">
                Ícone do Volante no Overlay Pedais e Volante
              </div>
              <div className="text-[0.6875rem] text-app-muted truncate">
                {state?.wheel_info?.detected?.detected
                  ? `Detectado: ${state.wheel_info.detected.device_name || state.wheel_info.detected.label}`
                  : 'Nenhum volante físico detectado agora — usando fallback GT Esportivo (ou escolha manualmente).'}
              </div>
            </div>
          </div>
          <select
            value={String(ov.inputs?.wheel_model || 'auto')}
            onChange={(e) =>
              onPatchSettings({ overlays: { inputs: { wheel_model: e.target.value } }, _silent: true })
            }
            className="h-9 px-3 rounded-xl border border-app text-[0.75rem] font-medium text-app-primary min-w-[240px]"
            style={{ background: 'var(--bg-tile)' }}
          >
            <option value="auto">
              Automático ({state?.wheel_info?.detected?.label || 'GT Esportivo'})
            </option>
            {(state?.wheel_info?.catalog ?? []).map((w) => (
              <option key={w.id} value={w.id}>
                {w.label}
              </option>
            ))}
          </select>
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {OVERLAY_LIST.map((item) => {
          const enabled = Boolean(ov[item.id]?.enabled);
          const without = DESC_WITHOUT[item.id];
          return (
            <button
              key={item.id}
              // interface/leitor-de-tela-voz-e-chaves: o cartão inteiro é a chave, com estado e nome
              role="switch"
              aria-checked={enabled}
              aria-label={`Overlay ${item.title}`}
              onClick={() => toggleOverlay(item.id, !enabled)}
              className="panel-card p-3.5 text-left transition-all duration-150 flex items-start justify-between gap-3 active:scale-[0.99]"
              style={
                enabled
                  ? {
                      borderColor: 'var(--accent-sky-border)',
                      background: 'var(--accent-sky-soft)',
                    }
                  : undefined
              }
            >
              <div>
                <div className="text-[0.8125rem] font-semibold text-app-primary">{item.title}</div>
                <div className="text-[0.6875rem] text-app-muted mt-0.5 leading-snug">
                  {without && !hasCap(state, without.cap) ? without.desc : item.desc}
                </div>
              </div>
              <span
                className="mt-0.5 w-9 h-5 rounded-full p-0.5 transition-colors shrink-0 flex items-center"
                style={{
                  background: enabled ? '#0ea5e9' : 'var(--border-strong)',
                  justifyContent: enabled ? 'flex-end' : 'flex-start',
                }}
              >
                <span className="w-4 h-4 rounded-full bg-white shadow" />
              </span>
            </button>
          );
        })}
      </section>

      <section className="panel-card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[0.8125rem] font-semibold text-app-primary">
            Cards dinâmicos na Legenda do Rádio (Grid, Combustível, Pneus, Mapa, Clima, Box)
          </div>
          <div className="text-[0.6875rem] text-app-muted mt-0.5 leading-snug">
            Opcional · Mostra um card visual compacto (como no Modo Foco IA) quando você perguntar sobre grid,
            combustível, pneus, mapa, clima ou box, e recolhe sozinho após 14s.
          </div>
        </div>
        <button
          onClick={() =>
            onPatchSettings({
              overlays: {
                apex_ai: { show_context_cards: !Boolean(ov.apex_ai?.show_context_cards) },
              },
              _silent: true,
            })
          }
          role="switch"
          aria-checked={Boolean(ov.apex_ai?.show_context_cards)}
          aria-label="Cards dinâmicos na Legenda do Rádio"
          className="w-10 h-5 rounded-full p-0.5 transition-colors shrink-0 flex items-center"
          style={{
            background: Boolean(ov.apex_ai?.show_context_cards) ? '#0ea5e9' : 'var(--border-strong)',
            justifyContent: Boolean(ov.apex_ai?.show_context_cards) ? 'flex-end' : 'flex-start',
          }}
        >
          <span className="w-4 h-4 rounded-full bg-white shadow" />
        </button>
      </section>

      <section className="panel-card p-4 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-[0.875rem] font-semibold text-app-primary">
              OBS Studio — Browser Source
            </h3>
            {obsError ? (
              <div className="mt-0.5 flex flex-wrap items-center gap-2">
                <p role="alert" className="text-[0.6875rem] font-semibold" style={{ color: 'var(--accent-bad)' }}>
                  {obsError}
                </p>
                <button
                  onClick={() => onPatchSettings({ obs: { enabled: true }, _silent: true })}
                  className="h-7 px-2.5 rounded-md action-tile text-min font-semibold shrink-0"
                >
                  Tentar de novo
                </button>
              </div>
            ) : (
              <p className="text-[0.6875rem] text-app-muted mt-0.5">
                {obsEnabled
                  ? state?.obs.running
                    ? `Servidor local ativo na porta ${obsPort} · aparece e some sozinho ao abrir/fechar o Apex AI.`
                    : `Servidor local iniciando na porta ${obsPort}...`
                  : 'Servidor local desativado por padrão (economiza recursos) · ative apenas se usar overlays no OBS Studio.'}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg panel-inset text-[0.6875rem] font-medium text-app-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={obsEnabled}
                onChange={(e) => onPatchSettings({ obs: { enabled: e.target.checked }, _silent: true })}
                className="accent-sky-500"
              />
              Servidor OBS
            </label>

            <button
              onClick={togglePreview}
              disabled={previewBusy || !obsEnabled}
              title={obsEnabled ? 'Alternar dados de demonstração no OBS' : 'Ative o Servidor OBS primeiro'}
              className="h-8 px-3 rounded-lg border text-[0.6875rem] font-semibold flex items-center gap-1.5 transition disabled:cursor-not-allowed"
              style={
                obsPreview
                  ? {
                      background: 'var(--accent-good-soft)',
                      borderColor: 'var(--accent-good-border)',
                      color: 'var(--accent-good)',
                    }
                  : {
                      background: 'var(--bg-tile)',
                      borderColor: 'var(--border-app)',
                      color: 'var(--text-secondary)',
                    }
              }
            >
              <Eye className="w-3.5 h-3.5" />
              {obsPreview ? 'Preview ON' : 'Modo Preview'}
            </button>

            <div className="flex p-0.5 rounded-lg panel-inset">
              <button
                onClick={() => setSourceMode('local')}
                className="px-2.5 py-1 rounded-md text-min font-semibold transition"
                style={
                  sourceMode === 'local'
                    ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                    : { color: 'var(--text-muted)' }
                }
              >
                Arquivo HTML Local
              </button>
              <button
                onClick={() => setSourceMode('url')}
                className="px-2.5 py-1 rounded-md text-min font-semibold transition"
                style={
                  sourceMode === 'url'
                    ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                    : { color: 'var(--text-muted)' }
                }
              >
                URL HTTP
              </button>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 2xl:grid-cols-2 gap-2">
          {specs.map((spec) => {
            const val = sourceMode === 'url' ? spec.url : spec.local_file;
            const copied = copiedId === spec.id;
            return (
              <div
                key={spec.id}
                className="flex flex-wrap sm:flex-nowrap items-center gap-3 panel-inset px-3 py-2"
              >
                <div className="w-72 shrink-0 min-w-0">
                  <div className="text-[0.71875rem] font-medium text-app-primary truncate">{spec.label}</div>
                  <div className="text-min text-app-muted tabular">
                    {spec.width} × {spec.height} px
                  </div>
                </div>
                <input
                  readOnly
                  value={val}
                  className="flex-1 min-w-0 bg-transparent text-[0.6875rem] text-app-secondary truncate tabular"
                />
                <button
                  onClick={() => copyText(spec.id, val)}
                  className="h-7 px-2.5 rounded-md action-tile text-min font-semibold flex items-center gap-1 shrink-0"
                >
                  {copied ? (
                    <Check className="w-3 h-3" style={{ color: 'var(--accent-good)' }} />
                  ) : (
                    <Copy className="w-3 h-3" />
                  )}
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
