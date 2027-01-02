import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, X } from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import {
  DEFAULT_THRESHOLD,
  GEMINI_KEY_URL,
  WITHOUT_AI_TEXT,
  WIZARD_STEPS,
  gameOptions,
  modeAfterPttCapture,
  savedGeminiKeyMask,
} from '../config/firstRun';
import { NO_ANSWER_ERROR, deviceOptions, readSaveResult, readSettingsLoad, saveWarningOf } from '../config/uiGuards';
import { MicLevelMeter, SpeakSomethingTest, VoiceTestButton } from './MicTestTools';

const errorStyle = { color: 'var(--accent-bad)' };

/**
 * Assistente de primeiro uso: jogo, microfone, Push-to-Talk, voz, chave de IA e pedido de teste.
 * Cada passo grava na hora pelo mesmo `PATCH /api/settings` das Configurações; pular não desfaz nada.
 */
export const FirstRunWizard: React.FC<{
  open: boolean;
  /** Pular, Esc e Concluir: quem abre marca o assistente como visto. */
  onClose: () => void;
  subscribeFast: (cb: FastSubscriber) => () => void;
  /** Nunca rejeita; com `quiet` a falha é mostrada aqui, no passo. */
  onPatchSettings: (patch: Record<string, unknown>, quiet?: boolean) => Promise<any>;
  onOpenUrl: (url: string) => void;
}> = ({ open, onClose, subscribeFast, onPatchSettings, onOpenUrl }) => {
  const [step, setStep] = useState(0);
  const [cfg, setCfg] = useState<any>(null);
  const [inputs, setInputs] = useState<unknown[]>([]);
  const [loadError, setLoadError] = useState('');
  const [stepError, setStepError] = useState('');
  const [capturing, setCapturing] = useState(false);
  const [pttText, setPttText] = useState('');
  const [keyDraft, setKeyDraft] = useState('');
  const [savingKey, setSavingKey] = useState(false);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    setStep(0);
    setStepError('');
    setLoadError('');
    setKeyDraft('');
    (async () => {
      try {
        const [s, d] = await Promise.all([fetch('/api/settings'), fetch('/api/devices')]);
        const loaded = readSettingsLoad(s.ok, await s.json().catch(() => null), d.ok, await d.json().catch(() => null));
        if (!alive) return;
        if (loaded.kind === 'error') {
          setLoadError(loaded.message);
          return;
        }
        setCfg(loaded.data.settings);
        setInputs(Array.isArray(loaded.data.devices.inputs) ? loaded.data.devices.inputs : []);
        setPttText(loaded.data.settings.voice?.ptt_formatted || '');
      } catch {
        if (alive) setLoadError(NO_ANSWER_ERROR);
      }
    })();
    return () => {
      alive = false;
    };
  }, [open]);

  if (!open) return null;

  const cur = WIZARD_STEPS[step];
  const isLast = step === WIZARD_STEPS.length - 1;
  const goTo = (next: number) => {
    setStepError('');
    setStep(Math.max(0, Math.min(WIZARD_STEPS.length - 1, next)));
  };

  /** Grava e troca o retrato pelo que o app confirmou; a recusa aparece no passo. */
  const save = async (patch: Record<string, unknown>): Promise<boolean> => {
    const res = await onPatchSettings({ ...patch, _silent: true }, true);
    const saved = readSaveResult(res);
    if (saved.kind === 'error') {
      setStepError(saved.message);
      return false;
    }
    setCfg(saved.data);
    setStepError(saveWarningOf(res));
    return !saveWarningOf(res);
  };

  const capturePtt = async () => {
    if (capturing) return;
    setCapturing(true);
    setStepError('');
    try {
      const res = await fetch('/api/ptt/capture', { method: 'POST' });
      const data = await res.json().catch(() => null);
      if (res.ok && data?.binding) {
        const ok = await save({ voice: { ptt_binding: data.binding, mode: modeAfterPttCapture(cfg?.voice?.mode) } });
        if (ok) setPttText(data.formatted || data.binding);
      } else {
        setStepError(
          res.ok
            ? 'Nenhum botão detectado em 10 s. Clique em Gravar e aperte o botão do volante ou a tecla.'
            : String(data?.error || 'Não foi possível gravar o atalho.')
        );
      }
    } catch {
      setStepError(NO_ANSWER_ERROR);
    } finally {
      setCapturing(false);
    }
  };

  const saveKey = async () => {
    const key = keyDraft.trim();
    if (!key || savingKey) return;
    setSavingKey(true);
    // projeto/chave-so-no-env: a chave vai pelo mesmo pedido das Configurações, que só a grava no `.env`
    if (await save({ ai: { api_key: key } })) setKeyDraft('');
    setSavingKey(false);
  };

  const keyMask = savedGeminiKeyMask(cfg);
  const threshold = Number(cfg?.voice?.energy_threshold ?? DEFAULT_THRESHOLD);

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px] flex items-center justify-center p-4">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="first-run-title"
        className="panel-card animate-modal-enter w-full max-w-[560px] p-5 space-y-4 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="panel-label">
              Configuração inicial · Passo {step + 1} de {WIZARD_STEPS.length}
              {cur.optional ? ' · opcional' : ''}
            </div>
            <h3 id="first-run-title" className="text-[1.125rem] font-bold text-app-primary leading-tight">
              {cur.title}
            </h3>
          </div>
          <button onClick={onClose} aria-label="Pular configuração inicial" className="p-1.5 rounded-lg action-tile text-app-muted">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--bg-hover)' }}>
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{ width: `${((step + 1) / WIZARD_STEPS.length) * 100}%`, background: 'var(--accent-sky)' }}
          />
        </div>

        <div key={cur.id} className="space-y-3 animate-view-enter text-[0.78125rem] text-app-secondary leading-relaxed min-h-[170px]">
          {loadError && (
            <div role="alert" className="text-[0.75rem] font-medium" style={errorStyle}>
              {loadError} Você pode pular e ajustar tudo depois em Configurações.
            </div>
          )}

          {cur.id === 'game' && (
            <>
              <p>
                O Apex funciona com o iRacing e com o Le Mans Ultimate. Em automático, ele segue o jogo que estiver
                aberto; se você só usa um, pode fixar. Dá para mudar depois em Configurações.
              </p>
              <select
                aria-label="Jogo"
                value={cfg?.telemetry?.game ?? 'auto'}
                disabled={!cfg}
                onChange={(e) => void save({ telemetry: { game: e.target.value } })}
                className="input-field w-full rounded-lg"
              >
                {gameOptions(cfg).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
              <p className="text-[0.6875rem] text-app-muted">
                No Le Mans Ultimate, ligue “Enable Plugins” em Settings, Gameplay, e reinicie o jogo.
              </p>
            </>
          )}

          {cur.id === 'mic' && (
            <>
              <p>Escolha o microfone que você usa para falar com o engenheiro e fale algo: a barra tem que se mexer.</p>
              <select
                aria-label="Microfone"
                value={cfg?.voice?.mic_device ?? ''}
                disabled={!cfg}
                onChange={(e) => void save({ voice: { mic_device: e.target.value === '' ? null : e.target.value } })}
                className="input-field w-full rounded-lg"
              >
                {deviceOptions(inputs, cfg?.voice?.mic_device, 'Padrão do Windows').map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
              <MicLevelMeter subscribeFast={subscribeFast} threshold={threshold} />
            </>
          )}

          {cur.id === 'ptt' && (
            <>
              <p>
                Com um botão de falar, o engenheiro só escuta enquanto você o segura. Clique em Gravar e aperte o botão do
                volante (ou uma tecla). Sem botão, basta chamar pelo nome: “Apex” ou “Engenheiro”.
              </p>
              <div className="flex gap-2">
                <div
                  className="flex-1 h-9 px-3 rounded-lg panel-inset flex items-center font-semibold text-[0.71875rem] truncate"
                  style={{ color: 'var(--accent-sky)' }}
                >
                  {pttText || cfg?.voice?.ptt_binding || 'Não configurado'}
                </div>
                <button
                  type="button"
                  onClick={capturePtt}
                  disabled={capturing || !cfg}
                  className="h-9 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold shrink-0"
                >
                  {capturing ? 'Aperte o botão...' : 'Gravar'}
                </button>
              </div>
            </>
          )}

          {cur.id === 'voice' && (
            <>
              <p>
                Ouça como o engenheiro fala. Se não ouvir nada, confira a saída de áudio e o volume em Configurações. Para
                trocar de voz depois, use a barra de voz no rodapé.
              </p>
              <VoiceTestButton label="Ouvir a voz do engenheiro" />
            </>
          )}

          {cur.id === 'ai' && (
            <>
              <p>{WITHOUT_AI_TEXT}</p>
              {keyMask && (
                <div className="panel-inset px-3 py-2 text-[0.75rem] text-app-primary">
                  Chave do Gemini salva: <strong>{keyMask}</strong>
                </div>
              )}
              <div className="flex gap-2">
                <input
                  type="password"
                  autoComplete="off"
                  aria-label="Chave de IA do Google Gemini"
                  placeholder="Cole aqui a chave do Google Gemini"
                  value={keyDraft}
                  onChange={(e) => setKeyDraft(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && void saveKey()}
                  className="input-field flex-1 h-9 px-3 rounded-lg"
                />
                <button
                  type="button"
                  onClick={saveKey}
                  disabled={!keyDraft.trim() || savingKey}
                  className="h-9 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold shrink-0"
                >
                  {savingKey ? 'Salvando...' : 'Salvar chave'}
                </button>
              </div>
              <button
                type="button"
                onClick={() => onOpenUrl(GEMINI_KEY_URL)}
                className="text-[0.71875rem] font-semibold flex items-center gap-1 hover:underline"
                style={{ color: 'var(--accent-sky)' }}
              >
                <ExternalLink className="w-3.5 h-3.5" /> Criar uma chave gratuita no Google AI Studio
              </button>
              <p className="text-[0.6875rem] text-app-muted">Outros provedores (Groq, OpenRouter e mais) ficam em Configurações.</p>
            </>
          )}

          {cur.id === 'test' && (
            <>
              <p>
                Clique e diga uma frase, como “quanto combustível eu tenho?”. O app mostra o que entendeu e o engenheiro
                confirma por voz. É só um teste: nada é enviado ao simulador nem à IA.
              </p>
              <SpeakSomethingTest reply label="Fazer o pedido de teste" />
            </>
          )}

          {stepError && (
            <div role="alert" className="text-[0.71875rem] font-medium" style={errorStyle}>
              {stepError}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-2 pt-2 border-t border-app">
          <button onClick={onClose} className="h-9 px-3 rounded-lg text-[0.75rem] font-medium text-app-muted hover:text-app-primary transition">
            Pular
          </button>
          <div className="flex items-center gap-2">
            <button
              onClick={() => goTo(step - 1)}
              disabled={step === 0}
              className="h-9 px-3 rounded-xl action-tile text-[0.75rem] font-semibold flex items-center gap-1 disabled:cursor-not-allowed"
            >
              <ChevronLeft className="w-4 h-4" /> Anterior
            </button>
            {isLast ? (
              <button
                onClick={onClose}
                className="h-9 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-[0.75rem] font-semibold transition active:scale-95"
              >
                Concluir
              </button>
            ) : (
              <button
                onClick={() => goTo(step + 1)}
                className="h-9 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-[0.75rem] font-semibold flex items-center gap-1 transition active:scale-95"
              >
                Próximo <ChevronRight className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
