import React, { useState } from 'react';
import { MessageSquareQuote, Plus, Trash2 } from 'lucide-react';
import { SLANG_LIMITS, SLANG_STYLES, slangAddProblem, withNewSlang, type SlangItem } from '../config/settingsDraft';

/**
 * Gírias do engenheiro (interface/dicionario-na-tela): as expressões que ele pode usar quando responde.
 * A lista vive no rascunho das Configurações (`audio.engineer_slang`) e grava pelo salvamento automático.
 * A linha de adicionar fica fora do rascunho: assim nunca vai expressão incompleta no pedido.
 */
export const SlangSection: React.FC<{
  items: SlangItem[];
  /** Estilo "Sério" escolhido: a lista continua editável, mas o engenheiro não usa nenhuma. */
  seriousStyle: boolean;
  onChange: (items: SlangItem[]) => void;
}> = ({ items, seriousStyle, onChange }) => {
  const [draft, setDraft] = useState<{ text: string; when: string; style: string }>({
    text: '',
    when: '',
    style: SLANG_STYLES[0].value,
  });
  const addProblem = slangAddProblem(items, draft.text, draft.when);
  const draftTouched = Boolean(draft.text.trim() || draft.when.trim());

  const patchItem = (index: number, change: Partial<SlangItem>) =>
    onChange(items.map((item, i) => (i === index ? { ...item, ...change } : item)));
  const add = () => {
    if (addProblem) return;
    onChange(withNewSlang(items, draft.text, draft.when, draft.style));
    setDraft((prev) => ({ text: '', when: '', style: prev.style }));
  };
  const addOnEnter = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') add();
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
        quando a situação da corrida combina com o que está escrito em “quando usar”. Os avisos automáticos têm
        frases próprias e não mudam aqui.
      </div>
      {seriousStyle && (
        <div role="status" className="text-[0.6875rem] font-medium" style={{ color: 'var(--accent-warn)' }}>
          No estilo “Sério” o engenheiro não usa gírias. A lista fica guardada para os outros estilos.
        </div>
      )}

      {/* Rola por dentro para a lista não empurrar o resto da aba; a folga preserva o contorno de foco */}
      <div className="space-y-1.5 max-h-[21rem] overflow-y-auto p-1 -m-1" data-slang-list>
        {items.map((item, index) => (
          <div key={index} className="flex flex-wrap items-center gap-2" data-slang-row>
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
              onClick={() => onChange(items.filter((_, i) => i !== index))}
              aria-label={`Remover a expressão ${item.text}`}
              title="Remover esta expressão"
              className="h-8 w-8 rounded-md chip-btn flex items-center justify-center shrink-0"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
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
