/** Rascunho da tela de Configurações: distingue o que o usuário editou do que mudou fora dela. */

type Dict = Record<string, any>;

const isDict = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v);
const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);

/** Traz o valor atual do app para tudo o que não foi editado desde `base`. */
export function refreshDraft(draft: any, base: any, server: any): any {
  if (isDict(draft) && isDict(base) && isDict(server)) {
    const next: Dict = {};
    for (const key of new Set([...Object.keys(server), ...Object.keys(draft)])) {
      next[key] = refreshDraft(draft[key], base[key], server[key]);
    }
    return next;
  }
  return same(draft, base) ? server : draft;
}

/** Só os campos de `payload` que diferem de `base`; seção sem mudança fica de fora. */
export function onlyChanges(payload: Dict, base: Dict): Dict {
  const changes: Dict = {};
  for (const [key, value] of Object.entries(payload)) {
    const before = base[key];
    if (isDict(value) && isDict(before)) {
      const inner = onlyChanges(value, before);
      if (Object.keys(inner).length > 0) changes[key] = inner;
    } else if (!same(value, before)) {
      changes[key] = value;
    }
  }
  return changes;
}

// --- Salvamento automático

/** Espera depois da última mudança em caixa, seletor, slider ou botão antes de gravar. */
export const AUTOSAVE_DELAY_MS = 600;

/** Estilos do engenheiro (`audio.engineer_style`); a mesma lista de `ENGINEER_STYLE_LABELS` no Python. */
export const ENGINEER_STYLES = [
  { value: 'serio', label: 'Sério' },
  { value: 'parceiro', label: 'Parceiro' },
  { value: 'resenha', label: 'Resenha' },
] as const;
export const DEFAULT_ENGINEER_STYLE = 'parceiro';

// --- Gírias do engenheiro (`audio.engineer_slang`)

/** Limites do dicionário; os mesmos de `src/ai/slang.py`, conferidos por teste. */
export const SLANG_LIMITS = { entries: 40, text: 40, when: 80, meaning: 80, example: 120 } as const;

/** Estilo a partir do qual a expressão vale (`SLANG_STYLE_LABELS` no Python); o "Sério" não usa nenhuma. */
export const SLANG_STYLES = [
  { value: 'parceiro', label: 'Parceiro e Resenha' },
  { value: 'resenha', label: 'Só no Resenha' },
] as const;

/** `SLANG_INTENSITY_LABELS` no Python. */
export const SLANG_INTENSITIES = [
  { value: 'baixa', label: 'Baixa' },
  { value: 'media', label: 'Média' },
  { value: 'alta', label: 'Alta' },
] as const;

/** `SLANG_EMOTION_LABELS` no Python; o valor vazio é "sem emoção marcada". */
export const SLANG_EMOTIONS = [
  { value: '', label: 'Sem emoção marcada' },
  { value: 'empolgacao', label: 'Empolgação' },
  { value: 'tensao', label: 'Tensão' },
  { value: 'incentivo', label: 'Incentivo' },
  { value: 'calma', label: 'Calma' },
  { value: 'frustracao', label: 'Frustração' },
  { value: 'comemoracao', label: 'Comemoração' },
] as const;

/** `SLANG_LANGUAGE_LABELS` no Python. */
export const SLANG_LANGUAGES = [
  { value: 'pt', label: 'Português' },
  { value: 'en', label: 'Inglês' },
] as const;

/** Com o que a expressão nova nasce (`DEFAULT_INTENSITY` e `DEFAULT_LANGUAGE` no Python). */
export const DEFAULT_SLANG_INTENSITY = 'media';
export const DEFAULT_SLANG_LANGUAGE = 'pt';

/** Uma expressão, com as 10 chaves e na ordem de `SlangEntry.as_dict()`. */
export interface SlangItem {
  text: string;
  when: string;
  style: string;
  enabled: boolean;
  intensity: string;
  emotion: string;
  language: string;
  meaning: string;
  example: string;
  /** Chave do aviso automático que ela pode fechar; vazio = nenhum. */
  alert: string;
}

export interface SlangOption {
  value: string;
  label: string;
}

/** Do catálogo dos alertas, só o que o seletor de aviso lê. */
interface SlangAlertCatalog {
  alerts: { groups: Array<{ rules: Array<{ id: string; label: string; slang_ok?: boolean }> }> };
}

/** A lista que o app mandou, ou vazia se o campo não veio. */
export const slangOf = (value: unknown): SlangItem[] => (Array.isArray(value) ? (value as SlangItem[]) : []);

/** O texto como o app o guarda: sem espaço nas pontas nem espaço repetido no meio. */
export const slangClean = (text: string): string => text.trim().split(/\s+/).join(' ');

/** Por que a linha de adicionar ainda não pode entrar na lista; vazio quando pode. */
export function slangAddProblem(items: SlangItem[], text: string, when: string): string {
  if (items.length >= SLANG_LIMITS.entries) return `O dicionário já tem ${SLANG_LIMITS.entries} expressões.`;
  const wanted = slangClean(text).toLowerCase();
  if (!wanted || !slangClean(when)) return 'Preencha a expressão e quando usar.';
  if (text.includes('|') || when.includes('|')) return 'A barra vertical (|) não pode ser usada.';
  if (items.some((item) => slangClean(item.text).toLowerCase() === wanted)) return 'Essa expressão já está na lista.';
  return '';
}

/** A lista com a expressão nova no fim, ligada; a mesma lista se ela ainda não pode entrar. */
export function withNewSlang(items: SlangItem[], text: string, when: string, style: string): SlangItem[] {
  if (slangAddProblem(items, text, when)) return items;
  const added: SlangItem = {
    text: slangClean(text),
    when: slangClean(when),
    style,
    enabled: true,
    intensity: DEFAULT_SLANG_INTENSITY,
    emotion: '',
    language: DEFAULT_SLANG_LANGUAGE,
    meaning: '',
    example: '',
    alert: '',
  };
  return [...items, added];
}

/** O que o "Ouvir" fala: o exemplo, se preenchido; senão a expressão. Vazio quando não há o que falar. */
export const slangListenText = (item: SlangItem): string => slangClean(item.example) || slangClean(item.text);

/** Os avisos que aceitam gíria (`slang_ok`), na ordem do catálogo; `null` enquanto o catálogo não chegou. */
export function slangAlertOptions(catalog: SlangAlertCatalog | null): SlangOption[] | null {
  if (!catalog) return null;
  return catalog.alerts.groups.flatMap((group) =>
    group.rules.filter((rule) => rule.slang_ok === true).map((rule) => ({ value: rule.id, label: rule.label }))
  );
}

/** O seletor de aviso: "Nenhum", os avisos do catálogo e o valor atual, se não estiver entre eles. */
export function slangAlertChoices(options: SlangOption[] | null, current: string): SlangOption[] {
  const known: SlangOption[] = [{ value: '', label: 'Nenhum' }, ...(options ?? [])];
  return known.some((option) => option.value === current) ? known : [...known, { value: current, label: current }];
}

export const DEFAULT_AI_PRIORITY = ['groq', 'gemini', 'openrouter', 'xai', 'openai', 'ollama'];

/** Campo em que se digita: grava ao sair dele ou no Enter, nunca a cada tecla. */
export function isTypedField(tagName: string, type: string | null | undefined): boolean {
  const tag = tagName.toUpperCase();
  if (tag === 'TEXTAREA') return true;
  if (tag !== 'INPUT') return false;
  return ['', 'text', 'number', 'password', 'url', 'search', 'email', 'tel'].includes((type ?? '').toLowerCase());
}

export type AutosaveStep = 'idle' | 'wait' | 'schedule';

/**
 * O que fazer com as mudanças pendentes: nada, esperar (digitando, salvando ou recusa ainda não
 * respondida pelo usuário) ou agendar a gravação. `blockedKey` é a mudança que o app recusou por último.
 */
export function autosaveStep(changesKey: string, typing: boolean, saving: boolean, blockedKey: string | null): AutosaveStep {
  if (!changesKey) return 'idle';
  if (typing || saving || changesKey === blockedKey) return 'wait';
  return 'schedule';
}

export type SaveStatus = 'idle' | 'pending' | 'saving' | 'saved' | 'error';

/** O que o cabeçalho mostra; "saved" só existe com a confirmação do app (`confirmed`). */
export function saveStatusOf(changesKey: string, saving: boolean, error: string, confirmed: boolean): SaveStatus {
  if (saving) return 'saving';
  if (error) return 'error';
  if (changesKey) return 'pending';
  return confirmed ? 'saved' : 'idle';
}

export interface AiDraft {
  priority: string[];
  models: Record<string, string>;
  enabled: Record<string, boolean>;
  urls: Record<string, string>;
}

/** Rascunho do cartão de IA a partir do que o app devolve em `ai`. */
export function aiDraftOf(ai: any): AiDraft {
  const providers: any[] = Array.isArray(ai?.providers) ? ai.providers : [];
  const draft: AiDraft = {
    priority:
      Array.isArray(ai?.provider_priority) && ai.provider_priority.length > 0 ? ai.provider_priority : DEFAULT_AI_PRIORITY,
    models: {},
    enabled: {},
    urls: {},
  };
  for (const p of providers) {
    draft.models[p.id] = p.model;
    draft.enabled[p.id] = Boolean(p.enabled);
    draft.urls[p.id] = p.base_url || '';
  }
  return draft;
}

const typedKeys = (keys: string[] | undefined): string[] => (keys ?? []).map((k) => k.trim()).filter(Boolean);

/**
 * Seção `ai` do pedido: `null` se nada do cartão de IA mudou (salvar outra coisa não mexe nas
 * esperas dos provedores); mudou, vão todos os provedores, como o app espera.
 */
export function buildAiPatch(
  providers: any[],
  draft: AiDraft,
  base: AiDraft,
  newKeys: Record<string, string[]>,
  removedKeyIds: Record<string, string[]>
): Dict | null {
  const keysTouched = providers.some(
    (p) => typedKeys(newKeys[p.id]).length > 0 || (removedKeyIds[p.id] ?? []).length > 0
  );
  if (same(draft, base) && !keysTouched) return null;
  const out: Dict = {};
  for (const p of providers) {
    const entry: Dict = {
      enabled: draft.enabled[p.id] ?? p.enabled,
      model: String(draft.models[p.id] ?? p.model).trim() || p.model,
    };
    if (p.id === 'ollama') entry.base_url = String(draft.urls[p.id] ?? p.base_url ?? '').trim();
    const addKeys = typedKeys(newKeys[p.id]);
    const removeIds = removedKeyIds[p.id] ?? [];
    if (addKeys.length > 0) entry.add_keys = addKeys;
    if (removeIds.length > 0) entry.remove_key_ids = removeIds;
    out[p.id] = entry;
  }
  return { provider_priority: draft.priority, providers: out };
}

/** Depois de gravadas, saem do rascunho só as chaves que foram enviadas; a digitada durante o envio fica. */
export function withoutSentKeys(
  current: Record<string, string[]>,
  sent: Record<string, string[]>
): Record<string, string[]> {
  const next: Record<string, string[]> = {};
  for (const [pid, keys] of Object.entries(current)) {
    const gone = new Set(typedKeys(sent[pid]));
    const left = keys.filter((k) => k.trim() && !gone.has(k.trim()));
    if (left.length > 0) next[pid] = left;
  }
  return next;
}
