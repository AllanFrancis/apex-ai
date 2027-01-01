/**
 * Feed de rádio: etiqueta por tipo, última fala do engenheiro, descarte da escuta e avisos de sistema.
 * O tipo, a etiqueta e o motivo do descarte vêm prontos do Python (`src/ui/radio_feed.py`); aqui fica
 * só o que a tela decide, e a leitura de registro antigo gravado como "RÁDIO · chave".
 */

export type FeedType = 'engineer' | 'pilot' | 'alert' | 'system';

/** As mesmas etiquetas de `FEED_LABELS` do Python; um teste exige que sejam iguais. */
export const FEED_LABELS: Record<FeedType, string> = {
  engineer: 'Engenheiro',
  pilot: 'Piloto',
  alert: 'Alerta',
  system: 'Sistema',
};

/** Chaves da fila do player que são fala do engenheiro, como em `ENGINEER_KEY_PREFIXES` do Python. */
const ENGINEER_KEY_PREFIXES = ['ai_reply_', 'feedback_', 'voice_sample_', 'replay_last'];

const OLD_RADIO_TAG = /^R[ÁA]DIO\s*·\s*(.*)$/i;

export interface FeedRow {
  id?: unknown;
  kind?: unknown;
  type?: unknown;
  tag?: unknown;
  key?: unknown;
  text?: unknown;
}

const isFeedType = (v: unknown): v is FeedType => typeof v === 'string' && v in FEED_LABELS;

/** interface/feed-etiqueta-por-tipo: o tipo que o app mandou; registro antigo é lido por `kind` e pela etiqueta. */
export function feedTypeOf(row: FeedRow | null | undefined): FeedType {
  if (isFeedType(row?.type)) return row.type;
  const kind = String(row?.kind ?? '');
  if (kind === 'pilot') return 'pilot';
  if (kind === 'radio') {
    const old = OLD_RADIO_TAG.exec(String(row?.tag ?? ''));
    const key = String(row?.key ?? (old ? old[1] : '')).trim();
    return ENGINEER_KEY_PREFIXES.some((p) => key.startsWith(p)) ? 'engineer' : 'alert';
  }
  return 'system';
}

/** A etiqueta que a tela mostra: nunca a chave interna da fila (como "ai_reply_12"). */
export function feedLabel(row: FeedRow | null | undefined): string {
  return FEED_LABELS[feedTypeOf(row)];
}

/** Etiqueta de uma linha do registro salvo da sessão; a auditoria de pergunta e resposta não é mensagem do feed. */
export function recordLabel(row: (FeedRow & { source?: unknown }) | null | undefined): string {
  if (String(row?.kind ?? '') === 'qa_audit') return `Pergunta e resposta${row?.source ? ` · ${String(row.source)}` : ''}`;
  return feedLabel(row);
}

/** interface/ouvir-de-novo: a posição da última fala do engenheiro, a única com o botão; -1 se não houver. */
export function lastEngineerIndex(feed: FeedRow[] | null | undefined): number {
  const list = feed ?? [];
  for (let i = list.length - 1; i >= 0; i -= 1) {
    if (feedTypeOf(list[i]) === 'engineer' && String(list[i].text ?? '').trim()) return i;
  }
  return -1;
}

/** O botão repete a fala como foi dita; por voz, "repete" pede ao engenheiro que diga de novo. */
export const REPLAY_LABEL = 'Ouvir de novo';
export const REPLAY_HINT = 'ou diga “repete”';

/** interface/ouvir-de-novo: a fala que leva o botão, mesmo quando já saiu da parte visível do histórico. */
export function replayTarget<T extends FeedRow>(feed: T[] | null | undefined): T | null {
  const idx = lastEngineerIndex(feed);
  return idx >= 0 && feed ? feed[idx] : null;
}

export interface ReplayResult {
  ok: boolean;
  error: string;
}

/** Pede ao app a repetição da última fala. Nunca rejeita: recusa e falha de rede voltam com `error`. */
export async function requestRadioReplay(pin?: string): Promise<ReplayResult> {
  try {
    const res = await fetch('/api/radio/replay', {
      method: 'POST',
      headers: pin ? { 'X-Apex-Pin': pin } : {},
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data?.ok) return { ok: true, error: '' };
    return { ok: false, error: String(data?.error || 'Não deu para repetir a fala. Tente de novo.') };
  } catch {
    return { ok: false, error: 'Sem resposta do app. Tente de novo.' };
  }
}

export interface DiscardLike {
  reason?: string | null;
  reason_label?: string | null;
  heard?: string | null;
  age_sec?: number | null;
}

/** interface/descarte-discreto-com-motivo: o que a escuta ouviu e descartou, com o motivo que o app mandou. */
export function discardLine(discard: DiscardLike | null | undefined): string | null {
  const reason = String(discard?.reason_label ?? '').trim();
  if (!reason) return null;
  const heard = String(discard?.heard ?? '').trim();
  return heard ? `Ouvi “${heard}” e descartei: ${reason}` : `Ouvi algo e descartei: ${reason}`;
}

/** interface/aviso-de-sistema-fora-da-conversa: o aviso mais novo, para a linha "Sistema". */
export function latestSystemNotice<T extends FeedRow>(notices: T[] | null | undefined): T | null {
  const list = notices ?? [];
  return list.length ? list[list.length - 1] : null;
}

/** interface/leitor-de-tela-voz-e-chaves: a última fala do engenheiro ou alerta, que o leitor de tela anuncia; '' se não houver. */
export function lastSpokenText(feed: FeedRow[] | null | undefined): string {
  const list = feed ?? [];
  for (let i = list.length - 1; i >= 0; i -= 1) {
    const type = feedTypeOf(list[i]);
    const text = String(list[i]?.text ?? '').trim();
    if ((type === 'engineer' || type === 'alert') && text) return text;
  }
  return '';
}

/**
 * O texto da região `aria-live`: a última fala, com um espaço invisível no fim quando o número da
 * mensagem é ímpar. Sem isso, a mesma frase dita duas vezes seguidas não muda o texto e não é anunciada.
 */
export function lastSpokenAnnouncement(feed: FeedRow[] | null | undefined): string {
  const list = feed ?? [];
  for (let i = list.length - 1; i >= 0; i -= 1) {
    const type = feedTypeOf(list[i]);
    const text = String(list[i]?.text ?? '').trim();
    if ((type === 'engineer' || type === 'alert') && text) {
      const id = Number(list[i]?.id);
      return Number.isInteger(id) && Math.abs(id) % 2 === 1 ? `${text}\u00a0` : text;
    }
  }
  return '';
}
