/**
 * A voz na tela: o mapa único de rótulos das fases e as decisões puras de dica, frase ouvida e dado antigo.
 * As fases são as de `VOICE_PHASES` em `src/audio/voice_state.py`; um teste confere que as duas listas são iguais.
 */

export const VOICE_PHASE_LABELS = {
  unavailable: 'VOZ INDISPONÍVEL',
  speaking: 'FALANDO',
  thinking: 'PENSANDO',
  off: 'MICROFONE DESLIGADO',
  mic_error: 'ERRO NO MICROFONE',
  reconnecting: 'RECONECTANDO MICROFONE',
  loading: 'CARREGANDO VOZ',
  standby: 'EM ESPERA',
  hearing: 'OUVINDO VOCÊ',
  transcribing: 'TRANSCREVENDO',
  armed: 'PODE FALAR',
  muted: 'ENGENHEIRO MUDO',
  ptt_ready: 'PTT PRONTO',
  listening: 'ESCUTANDO',
} as const;

export type VoicePhase = keyof typeof VOICE_PHASE_LABELS;
export type VoiceTone = 'bad' | 'warn' | 'good' | 'sky' | 'muted';

export const VOICE_PHASE_TONES: Record<VoicePhase, VoiceTone> = {
  unavailable: 'bad',
  speaking: 'sky',
  thinking: 'warn',
  off: 'muted',
  mic_error: 'bad',
  reconnecting: 'warn',
  loading: 'warn',
  standby: 'muted',
  hearing: 'good',
  transcribing: 'warn',
  armed: 'good',
  muted: 'warn',
  ptt_ready: 'good',
  listening: 'good',
};

export const VOICE_TONE_STYLES: Record<VoiceTone, { color: string; background: string; borderColor: string }> = {
  bad: { color: 'var(--accent-bad)', background: 'var(--accent-bad-soft)', borderColor: 'var(--accent-bad-border)' },
  warn: { color: 'var(--accent-warn)', background: 'var(--accent-warn-soft)', borderColor: 'var(--accent-warn-border)' },
  good: { color: 'var(--accent-good)', background: 'var(--accent-good-soft)', borderColor: 'var(--accent-good-border)' },
  sky: { color: 'var(--accent-sky)', background: 'var(--accent-sky-soft)', borderColor: 'var(--accent-sky-border)' },
  muted: { color: 'var(--text-muted)', background: 'var(--bg-tile)', borderColor: 'var(--border-app)' },
};

export interface VoiceProblem {
  code: string;
  text: string;
  action: string;
}

/** O que as funções daqui leem de `state.voice`; tudo opcional porque o primeiro `state` pode não ter chegado. */
export interface VoiceLike {
  phase?: string | null;
  problem?: VoiceProblem | null;
  mode?: string | null;
  ptt_binding?: string | null;
  ptt_formatted?: string | null;
  wake_words?: string[] | null;
  last_heard?: string | null;
  last_heard_age_sec?: number | null;
}

interface FeedLike {
  kind: string;
  text: string;
}

/** Por quantos segundos a frase ouvida fica na tela depois de transcrita. */
export const HEARD_FRESH_SEC = 30;

const SETTINGS_PATH = 'Configurações > Voz';

/** interface/fase-da-voz-em-toda-tela: fase ausente ou desconhecida aparece como microfone desligado. */
export function voicePhaseOf(voice: VoiceLike | null | undefined): VoicePhase {
  const phase = voice?.phase;
  return typeof phase === 'string' && Object.prototype.hasOwnProperty.call(VOICE_PHASE_LABELS, phase) ? (phase as VoicePhase) : 'off';
}

export function voicePhaseLabel(voice: VoiceLike | null | undefined): string {
  return VOICE_PHASE_LABELS[voicePhaseOf(voice)];
}

export function voiceProblemOf(voice: VoiceLike | null | undefined): VoiceProblem | null {
  const p = voice?.problem;
  return p && typeof p.text === 'string' && p.text.trim() ? p : null;
}

/** interface/microfone-com-erro-diz-o-que-fazer: o problema e o que fazer, numa frase só. */
export function voiceProblemText(voice: VoiceLike | null | undefined): string | null {
  const p = voiceProblemOf(voice);
  if (!p) return null;
  return p.action ? `${p.text} ${p.action}` : p.text;
}

const capitalize = (word: string): string => (word ? word.charAt(0).toUpperCase() + word.slice(1) : word);

/** interface/dica-segue-a-ativacao: como chamar o engenheiro com o modo, o atalho e a palavra de chamada de agora. */
export function voiceHint(voice: VoiceLike | null | undefined): string {
  const mode = voice?.mode === 'ptt' || voice?.mode === 'both' ? voice.mode : 'wake_word';
  const wake = capitalize(String(voice?.wake_words?.[0] ?? '').trim()) || 'Apex';
  const binding = voice?.ptt_binding ? String(voice.ptt_formatted || voice.ptt_binding).trim() : '';
  const sayWake = `Diga “${wake}” e o comando`;
  const recordShortcut = `grave um atalho de Push-to-Talk em ${SETTINGS_PATH}`;
  if (mode === 'wake_word') return sayWake;
  if (mode === 'ptt') return binding ? `Segure ${binding} e fale` : capitalize(recordShortcut);
  return binding ? `${sayWake}, ou segure ${binding} e fale` : `${sayWake}, ou ${recordShortcut}`;
}

/** interface/frase-ouvida-com-a-resposta: a frase aceita, enquanto tem até `HEARD_FRESH_SEC` segundos. */
export function heardLine(voice: VoiceLike | null | undefined): string | null {
  const text = String(voice?.last_heard ?? '').trim();
  const age = voice?.last_heard_age_sec;
  if (!text || typeof age !== 'number' || !(age >= 0) || age > HEARD_FRESH_SEC) return null;
  return text;
}

/** A resposta que acompanha a frase ouvida: o último item do feed, se ele não for a própria fala do piloto. */
export function replyLine(feed: FeedLike[] | null | undefined): string | null {
  const last = feed && feed.length ? feed[feed.length - 1] : null;
  if (!last || last.kind === 'pilot') return null;
  return String(last.text ?? '').trim() || null;
}

export interface VoiceCaption {
  heard: string | null;
  text: string;
  isError: boolean;
}

/** Fases em que a resposta à frase ouvida ainda não chegou: o último item do feed é de antes dela. */
const REPLY_PENDING: VoicePhase[] = ['armed', 'hearing', 'transcribing', 'thinking'];
const NO_MIC_YET: VoicePhase[] = ['unavailable', 'mic_error', 'reconnecting', 'loading'];

export const standbyText = (game: string): string => `Aguardando sessão do ${game} (chat e voz em espera)`;

/** O que dizer a quem quer falar com o engenheiro agora: a dica de ativação só quando a escuta está de pé. */
export function voiceHowTo(voice: VoiceLike | null | undefined): string {
  const phase = voicePhaseOf(voice);
  if (phase === 'off') return 'Microfone desligado: ligue o MIC ou digite o pedido';
  if (NO_MIC_YET.includes(phase)) return 'Voz fora do ar por enquanto: digite o pedido';
  return voiceHint(voice);
}

/**
 * A legenda da voz, igual em todas as telas: problema, depois frase ouvida com a resposta, depois a dica.
 * O aviso de microfone ausente (`mic_missing`, com a escuta funcionando) cede a vez à frase ouvida enquanto ela é recente.
 * `simConnected` falso (sem sessão no simulador) troca dica e resposta antiga pelo aviso de espera.
 */
export function voiceCaption(
  voice: VoiceLike | null | undefined,
  feed: FeedLike[] | null | undefined,
  simConnected: boolean = true,
  game: string = 'iRacing'
): VoiceCaption {
  const phase = voicePhaseOf(voice);
  const heard = heardLine(voice);
  const problem = voiceProblemText(voice);
  if (problem && !(voiceProblemOf(voice)?.code === 'mic_missing' && heard)) {
    return { heard: null, text: problem, isError: true };
  }
  const reply = replyLine(feed);
  if (heard) return { heard, text: REPLY_PENDING.includes(phase) ? '' : reply ?? '', isError: false };
  if (!simConnected || phase === 'standby') return { heard: null, text: standbyText(game), isError: false };
  if (reply) return { heard: null, text: reply, isError: false };
  return { heard: null, text: voiceHowTo(voice), isError: false };
}

export interface StaleNotice {
  title: string;
  detail: string;
}

const two = (n: number): string => String(n).padStart(2, '0');

function ageText(sec: number): string {
  if (sec < 60) return `${sec} s`;
  const min = Math.floor(sec / 60);
  return min < 60 ? `${min} min ${two(sec % 60)} s` : `${Math.floor(min / 60)} h ${two(min % 60)} min`;
}

/**
 * interface/dado-antigo-sem-conexao: aviso de dado parado, ou `null` com a conexão de pé ou antes do primeiro dado.
 * `lastDataAtMs` é a hora do último quadro recebido.
 */
export function staleNotice(wsConnected: boolean, lastDataAtMs: number | null, nowMs: number): StaleNotice | null {
  if (wsConnected || lastDataAtMs === null || !Number.isFinite(lastDataAtMs)) return null;
  const at = new Date(lastDataAtMs);
  const clock = `${two(at.getHours())}:${two(at.getMinutes())}:${two(at.getSeconds())}`;
  const age = Math.max(0, Math.floor((nowMs - lastDataAtMs) / 1000));
  return {
    title: 'SEM CONEXÃO COM O APP',
    detail: `dados de ${clock}, parados há ${ageText(age)} · reconectando…`,
  };
}
