import React, { useState } from 'react';
import { ChevronDown, MessageSquareQuote, Plus, Trash2, Volume2 } from 'lucide-react';
import {
  SLANG_EMOTIONS,
  SLANG_INTENSITIES,
  SLANG_LANGUAGES,
  SLANG_LIMITS,
  SLANG_STYLES,
  slangAddProblem,
  slangAlertChoices,
  slangListenText,
  withNewSlang,
  type SlangItem,
  type SlangOption,
} from '../config/settingsDraft';

type ListenState = { index: number; kind: 'busy' | 'error'; text: string } | null;

const Choice: React.FC<{
  label: string;
  value: string;
  options: readonly SlangOption[];
  onPick: (value: string) => void;
  disabled?: boolean;
  hint?: string;
}> = ({ label, value, options, onPick, disabled = false, hint = '' }) => (
  <label className="flex flex-col gap-1 min-w-0">
    <span className="text-[0.6875rem] text-app-muted">{label}</span>
    <select
      value={value}
      disabled={disabled}
      onChange={(e) => onPick(e.target.value)}
      className="input-field rounded-lg w-full text-[0.75rem]"
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
    {hint && <span className="text-min text-app-muted">{hint}</span>}
  </label>
);

/** O bloco "Detalhes" de uma expressão: o que a tela guarda além do texto, de quando usar e do estilo. */
const SlangDetails: React.FC<{
  id: string;
  item: SlangItem;
  /** Avisos que aceitam gíria; `null` enquanto o catálogo não chegou (o seletor só mostra o valor atual). */
  alertOptions: SlangOption[] | null;
  onPatch: (change: Partial<SlangItem>) => void;
}> = ({ id, item, alertOptions, onPatch }) => (
  <div id={id} className="ml-7 panel-inset px-3 py-2.5 space-y-2" data-slang-details>
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
      <Choice
        label="Intensidade"
        value={item.intensity}
        options={SLANG_INTENSITIES}
        onPick={(value) => onPatch({ intensity: value })}
      />
      <Choice
        label="Emoção"
        value={item.emotion}
        options={SLANG_EMOTIONS}
        onPick={(value) => onPatch({ emotion: value })}
      />
      <Choice
        label="Idioma"
        value={item.language}
        options={SLANG_LANGUAGES}
        onPick={(value) => onPatch({ language: value })}
      />
      <Choice
        label="Aviso ligado"
        value={item.alert}
        options={slangAlertChoices(alertOptions, item.alert)}
        onPick={(value) => onPatch({ alert: value })}
        disabled={alertOptions === null}
        hint={alertOptions === null ? 'A lista de avisos ainda não chegou do app.' : ''}
      />
      <label className="flex flex-col gap-1 col-span-2 min-w-0">
        <span className="text-[0.6875rem] text-app-muted">Significado</span>
        <input
          type="text"
          value={item.meaning}
          maxLength={SLANG_LIMITS.meaning}
          onChange={(e) => onPatch({ meaning: e.target.value })}
          placeholder="O que a expressão quer dizer"
          className="input-field rounded-lg h-9 px-3 w-full text-[0.75rem]"
        />
      </label>
      <label className="flex flex-col gap-1 col-span-2 min-w-0">
        <span className="text-[0.6875rem] text-app-muted">Exemplo</span>
        <input
          type="text"
          value={item.example}
          maxLength={SLANG_LIMITS.example}
          onChange={(e) => onPatch({ example: e.target.value })}
          placeholder="Uma frase com a expressão, para o botão Ouvir"
          className="input-field rounded-lg h-9 px-3 w-full text-[0.75rem]"
        />
      </label>
    </div>
    <div className="text-[0.6875rem] text-app-muted leading-snug">
      A intensidade e o significado ajudam o engenheiro a escolher a hora de usar a expressão. O botão “Ouvir” fala
      o exemplo; sem exemplo, fala a expressão. Emoção e idioma servem para você organizar a lista. Com um aviso
      ligado, o engenheiro às vezes termina aquele aviso com a expressão.
    </div>
  </div>
);

/**
 * Gírias do engenheiro (interface/dicionario-na-tela): as expressões que ele pode usar quando responde.
 * A lista vive no rascunho das Configurações (`audio.engineer_slang`) e grava pelo salvamento automático.
 * A linha de adicionar fica fora do rascunho: assim nunca vai expressão incompleta no pedido.
 * O "Ouvir" é o único pedido direto ao app, e fala o que está na tela, gravado ou não.
 */
export const SlangSection: React.FC<{
  items: SlangItem[];
  /** Estilo "Sério" escolhido: a lista continua editável, mas o engenheiro não usa nenhuma. */
  seriousStyle: boolean;
  /** Avisos que aceitam gíria ligada; `null` enquanto o catálogo dos alertas não chegou. */
  alertOptions: SlangOption[] | null;
  onChange: (items: SlangItem[]) => void;
}> = ({ items, seriousStyle, alertOptions, onChange }) => {
  const [draft, setDraft] = useState<{ text: string; when: string; style: string }>({
    text: '',
    when: '',
    style: SLANG_STYLES[0].value,
  });
  const [openIndex, setOpenIndex] = useState<number | null>(null);
  const [listen, setListen] = useState<ListenState>(null);
  const addProblem = slangAddProblem(items, draft.text, draft.when);
  const draftTouched = Boolean(draft.text.trim() || draft.when.trim());

  const patchItem = (index: number, change: Partial<SlangItem>) =>
    onChange(items.map((item, i) => (i === index ? { ...item, ...change } : item)));
  const remove = (index: number) => {
    // as linhas de baixo sobem uma posição: o bloco aberto acompanha a expressão dele
    setOpenIndex((open) => (open === null || open === index ? null : open > index ? open - 1 : open));
    setListen(null);
    onChange(items.filter((_, i) => i !== index));
  };
  const add = () => {
    if (addProblem) return;
    onChange(withNewSlang(items, draft.text, draft.when, draft.style));
    setDraft((prev) => ({ text: '', when: '', style: prev.style }));
  };
  const addOnEnter = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') add();
  };

  const listenTo = async (index: number, text: string) => {
    if (listen?.kind === 'busy') return;
    setListen({ index, kind: 'busy', text: '' });
    try {
      const res = await fetch('/api/slang/example', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.ok) {
        const why = typeof data?.error === 'string' && data.error ? data.error : 'Não foi possível falar a expressão.';
        setListen({ index, kind: 'error', text: why });
        return;
      }
      setListen(null);
    } catch {
      setListen({ index, kind: 'error', text: 'Sem resposta do app. Clique em Ouvir para tentar de novo.' });
    }
  };

  return (
    <div className="panel-inset px-3 py-3 space-y-2.5" data-slang-section>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[0.75rem] font-semibold text-app-primary">
          <MessageSquareQuote className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} /> Gírias do engenheiro
        </div>
        <span className="text-[0.6875rem] text-app-muted">
          {items.length} de {SLANG_LIMITS.entries}
        </span>
      </div>
      <div className="text-[0.6875rem] text-app-muted leading-snug">
        Expressões que o engenheiro pode encaixar quando responde a você. Ele usa no máximo uma por resposta, e só
        quando a situação da corrida combina com o que está escrito em “quando usar”. Em “Detalhes” você liga a
        expressão a um aviso automático, que às vezes termina com ela.
      </div>
      {seriousStyle && (
        <div role="status" className="text-[0.6875rem] font-medium" style={{ color: 'var(--accent-warn)' }}>
          No estilo “Sério” o engenheiro não usa gírias. A lista fica guardada para os outros estilos.
        </div>
      )}

      {/* Rola por dentro para a lista não empurrar o resto da aba; a folga preserva o contorno de foco */}
      <div className="space-y-1.5 max-h-[21rem] overflow-y-auto p-1 -m-1" data-slang-list>
        {items.map((item, index) => {
          const mine = listen?.index === index ? listen : null;
          const spoken = slangListenText(item);
          const open = openIndex === index;
          const detailsId = `slang-details-${index}`;
          return (
            <div key={index} className="space-y-1.5" data-slang-row>
              <div className="flex flex-wrap items-center gap-2">
                {/* O número é o que a recusa do app cita ("a gíria 3 precisa de...") */}
                <span aria-hidden="true" className="w-5 text-right text-[0.6875rem] text-app-muted shrink-0">
                  {index + 1}
                </span>
                <input
                  type="checkbox"
                  checked={Boolean(item.enabled)}
                  onChange={(e) => patchItem(index, { enabled: e.target.checked })}
                  aria-label={`Usar a expressão ${item.text}`}
                  className="accent-sky-500 shrink-0"
                />
                <input
                  type="text"
                  value={item.text}
                  maxLength={SLANG_LIMITS.text}
                  onChange={(e) => patchItem(index, { text: e.target.value })}
                  aria-label={`Expressão ${index + 1}`}
                  className="input-field rounded-lg h-9 px-3 w-[11rem] text-[0.75rem]"
                />
                <input
                  type="text"
                  value={item.when}
                  maxLength={SLANG_LIMITS.when}
                  onChange={(e) => patchItem(index, { when: e.target.value })}
                  aria-label={`Quando usar a expressão ${item.text}`}
                  className="input-field rounded-lg h-9 px-3 flex-1 min-w-[12rem] text-[0.75rem]"
                />
                <select
                  value={item.style}
                  onChange={(e) => patchItem(index, { style: e.target.value })}
                  aria-label={`Estilos que usam a expressão ${item.text}`}
                  className="input-field rounded-lg w-[10.5rem] text-[0.75rem]"
                >
                  {SLANG_STYLES.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => void listenTo(index, spoken)}
                  disabled={!spoken || mine?.kind === 'busy'}
                  aria-label={`Ouvir a expressão ${item.text}`}
                  title={
                    spoken
                      ? 'Fala o exemplo na voz do engenheiro; sem exemplo, fala a expressão'
                      : 'Escreva a expressão ou o exemplo para ouvir'
                  }
                  className="h-8 px-2 rounded-md chip-btn text-min font-semibold flex items-center gap-1 shrink-0"
                >
                  <Volume2 className="w-3 h-3" /> {mine?.kind === 'busy' ? 'Tocando...' : 'Ouvir'}
                </button>
                <button
                  type="button"
                  onClick={() => setOpenIndex(open ? null : index)}
                  aria-expanded={open}
                  aria-controls={detailsId}
                  aria-label={`Detalhes da expressão ${item.text}`}
                  title="Intensidade, emoção, idioma, significado, exemplo e aviso ligado"
                  className="h-8 px-2 rounded-md chip-btn text-min font-semibold flex items-center gap-1 shrink-0"
                >
                  <ChevronDown className={`w-3 h-3 transition-transform ${open ? 'rotate-180' : ''}`} /> Detalhes
                </button>
                <button
                  type="button"
                  onClick={() => remove(index)}
                  aria-label={`Remover a expressão ${item.text}`}
                  title="Remover esta expressão"
                  className="h-8 w-8 rounded-md chip-btn flex items-center justify-center shrink-0"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
              {mine?.kind === 'error' && (
                <div role="alert" className="ml-7 text-min font-medium" style={{ color: 'var(--accent-bad)' }}>
                  {mine.text}
                </div>
              )}
              {open && (
                <SlangDetails
                  id={detailsId}
                  item={item}
                  alertOptions={alertOptions}
                  onPatch={(change) => patchItem(index, change)}
                />
              )}
            </div>
          );
        })}
        {items.length === 0 && (
          <div className="text-[0.6875rem] text-app-muted">
            Nenhuma expressão na lista: o engenheiro responde sem gírias.
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-1" data-slang-add>
        <input
          type="text"
          value={draft.text}
          maxLength={SLANG_LIMITS.text}
          onChange={(e) => setDraft((prev) => ({ ...prev, text: e.target.value }))}
          onKeyDown={addOnEnter}
          placeholder="Nova expressão"
          aria-label="Nova expressão"
          className="input-field rounded-lg h-9 px-3 w-[11rem] text-[0.75rem]"
        />
        <input
          type="text"
          value={draft.when}
          maxLength={SLANG_LIMITS.when}
          onChange={(e) => setDraft((prev) => ({ ...prev, when: e.target.value }))}
          onKeyDown={addOnEnter}
          placeholder="Quando usar (a situação da corrida)"
          aria-label="Quando usar a nova expressão"
          className="input-field rounded-lg h-9 px-3 flex-1 min-w-[12rem] text-[0.75rem]"
        />
        <select
          value={draft.style}
          onChange={(e) => setDraft((prev) => ({ ...prev, style: e.target.value }))}
          aria-label="Estilos que usam a nova expressão"
          className="input-field rounded-lg w-[10.5rem] text-[0.75rem]"
        >
          {SLANG_STYLES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={add}
          disabled={Boolean(addProblem)}
          title={addProblem || 'Adicionar esta expressão à lista'}
          className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary flex items-center gap-1 shrink-0"
        >
          <Plus className="w-3.5 h-3.5" /> Adicionar
        </button>
      </div>
      {addProblem && (draftTouched || items.length >= SLANG_LIMITS.entries) && (
        <div className="text-[0.6875rem] text-app-muted">{addProblem}</div>
      )}
    </div>
  );
};
