/** Decisões puras das telas: o que aceitar de uma resposta, o que o Esc fecha e quem manda na escala de fonte. */

type Dict = Record<string, any>;

const isDict = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v);

const errorText = (body: unknown, fallback: string): string =>
  isDict(body) && typeof body.error === 'string' && body.error.trim() ? body.error.trim() : fallback;

// --- Escala de fonte

/** O All-in-One, em janela separada ou aberto dentro do painel, é quem grava `--font-scale` no `:root`. */
export function appOwnsRootFontScale(route: string, allInOneOpen: boolean): boolean {
  return route !== 'allinone' && !allInOneOpen;
}

// --- Boas-vindas

export type WelcomeStep = 'wizard' | 'video' | 'tour' | 'discord';

interface WelcomeFlags {
  first_run_wizard_seen?: boolean;
  v2_video_watched?: boolean;
  v2_tour_completed?: boolean;
  show_discord_card?: boolean;
}

/**
 * Próximo modal pendente depois de `after`; `start` é a abertura do app. O assistente de primeiro uso
 * vem antes de tudo e não chama outro ao fechar: vídeo, tour e convite ficam para a abertura seguinte.
 */
export function nextWelcomeStep(
  after: 'start' | 'wizard' | 'video' | 'tour',
  ui: WelcomeFlags | null | undefined
): WelcomeStep | null {
  if (after === 'wizard') return null;
  if (after === 'start' && ui?.first_run_wizard_seen === false) return 'wizard';
  if (after === 'start' && ui?.v2_video_watched === false) return 'video';
  if (after !== 'tour' && ui?.v2_tour_completed === false) return 'tour';
  return ui?.show_discord_card ? 'discord' : null;
}

/** Qual modal de boas-vindas o Esc fecha, pelo mesmo caminho do botão. */
export function escapeWelcomeAction(
  videoOpen: boolean,
  tourOpen: boolean,
  wizardOpen = false
): 'wizard' | 'video' | 'tour' | null {
  if (wizardOpen) return 'wizard';
  if (videoOpen) return 'video';
  return tourOpen ? 'tour' : null;
}

// --- Configurações

/** Uma resposta só é configuração se traz as seções que a tela lê sem conferir. */
export function isSettingsPayload(v: unknown): boolean {
  return isDict(v) && isDict(v.voice) && isDict(v.audio);
}

export type LoadResult<T> = { kind: 'ok'; data: T } | { kind: 'error'; message: string };

const SETTINGS_LOAD_ERROR = 'Não foi possível carregar as configurações.';

export function readSettingsLoad(
  settingsOk: boolean,
  settings: unknown,
  devicesOk: boolean,
  devices: unknown
): LoadResult<{ settings: Dict; devices: Dict }> {
  if (!settingsOk || !isSettingsPayload(settings)) {
    return { kind: 'error', message: errorText(settings, SETTINGS_LOAD_ERROR) };
  }
  if (!devicesOk || !isDict(devices)) {
    return { kind: 'error', message: errorText(devices, 'Não foi possível listar os dispositivos de áudio.') };
  }
  return { kind: 'ok', data: { settings: settings as Dict, devices } };
}

export type DeviceOption = { value: string; label: string };

/** Itens do seletor de microfone ou saída, pelo nome; o salvo que não está na lista entra como indisponível. */
export function deviceOptions(devices: unknown, saved: unknown, defaultLabel: string): DeviceOption[] {
  const names = (Array.isArray(devices) ? devices : [])
    .map((d) => (isDict(d) && typeof d.name === 'string' ? d.name : ''))
    .filter((name) => name !== '');
  const options: DeviceOption[] = [{ value: '', label: defaultLabel }];
  for (const name of names) {
    if (!options.some((o) => o.value === name)) options.push({ value: name, label: name });
  }
  if (saved !== null && saved !== undefined && saved !== '' && !names.includes(String(saved))) {
    options.push({ value: String(saved), label: `${String(saved)} (indisponível)` });
  }
  return options;
}

/** O app confirmou a gravação: devolveu as configurações já aplicadas. */
/** Aviso de salvamento parcial (ex.: as chaves de IA não foram gravadas): as chaves digitadas ficam na tela. */
export function saveWarningOf(res: unknown): string {
  return isDict(res) && typeof res.warning === 'string' ? res.warning.trim() : '';
}

export function readSaveResult(res: unknown): LoadResult<Dict> {
  if (isDict(res) && res.ok !== false && isSettingsPayload(res.settings)) {
    return { kind: 'ok', data: res.settings };
  }
  return { kind: 'error', message: errorText(res, 'Não foi possível salvar: o app não confirmou as configurações.') };
}

// --- Gravação feita por qualquer tela

export const NO_ANSWER_ERROR = 'Sem resposta do app.';

/**
 * Resposta de `PATCH /api/settings` como as telas a leem: recusa (HTTP de erro, corpo que não é
 * objeto ou `ok: false`) vira sempre `{ ok: false, error }`, com o motivo dado pelo app quando há.
 */
export function patchOutcome(httpOk: boolean, body: unknown): Dict {
  if (httpOk && isDict(body) && body.ok !== false) return body;
  return { ...(isDict(body) ? body : {}), ok: false, error: errorText(body, 'O app recusou a mudança.') };
}

export interface SaveFailure {
  message: string;
  patch: Dict;
  /** Pedidos de outros jogos que também falharam: um pedido só grava no grupo de um jogo. */
  more?: Dict[];
}

/** `done` gravou todos os campos de `failed` (os mesmos caminhos, com qualquer valor). */
function covers(done: Dict, failed: Dict): boolean {
  return Object.entries(failed).every(([key, value]) => {
    if (key.startsWith('_')) return true;
    if (!(key in done)) return false;
    return isDict(value) ? isDict(done[key]) && covers(done[key], value) : true;
  });
}

function mergePatches(older: Dict, newer: Dict): Dict {
  const out: Dict = { ...older };
  for (const [key, value] of Object.entries(newer)) {
    out[key] = isDict(value) && isDict(out[key]) ? mergePatches(out[key], value) : value;
  }
  return out;
}

function saveFailureOf(message: string, [patch, ...more]: Dict[]): SaveFailure | null {
  if (!patch) return null;
  return more.length > 0 ? { message, patch, more } : { message, patch };
}

/**
 * Aviso de gravação que falhou fora da tela de Configurações. Falha nova se soma à anterior, para o
 * "Tentar de novo" reenviar tudo o que não foi gravado; sucesso só apaga o aviso se gravou os mesmos
 * campos (tema que falhou não some porque a fonte gravou).
 */
export function nextSaveFailure(current: SaveFailure | null, patch: Dict, outcome: Dict): SaveFailure | null {
  // interface/configuracoes-por-jogo: pedidos de jogos diferentes não viram um só, que gravaria no jogo errado
  const waiting = current ? [current.patch, ...(current.more ?? [])] : [];
  const sameGame = (p: Dict) => p._game === patch._game;
  if (outcome.ok === false) {
    const next = waiting.some(sameGame)
      ? waiting.map((p) => (sameGame(p) ? mergePatches(p, patch) : p))
      : [...waiting, patch];
    return saveFailureOf(errorText(outcome, 'O app recusou a mudança.'), next);
  }
  return current && saveFailureOf(current.message, waiting.filter((p) => !(sameGame(p) && covers(patch, p))));
}

// --- Telemetria

export type SessionResult<T> = LoadResult<T> | { kind: 'stale' };

export function isSessionDetail(v: unknown): boolean {
  return isDict(v) && isDict(v.kpis) && Array.isArray(v.laps) && Array.isArray(v.corner_summary) && Array.isArray(v.radio);
}

/** Resposta de sessão que não é mais a selecionada é descartada antes de qualquer outra conferência. */
export function readSessionDetail(
  ok: boolean,
  body: unknown,
  requestedId: string,
  selectedId: string | null
): SessionResult<Dict> {
  if (requestedId !== selectedId) return { kind: 'stale' };
  if (!ok || !isSessionDetail(body)) {
    return { kind: 'error', message: errorText(body, 'Não foi possível carregar esta sessão.') };
  }
  return { kind: 'ok', data: body as Dict };
}

export function readDebrief(
  ok: boolean,
  body: unknown,
  requestedId: string,
  selectedId: string | null
): SessionResult<string> {
  if (requestedId !== selectedId) return { kind: 'stale' };
  if (!ok || !isDict(body) || body.ok === false || typeof body.error === 'string') {
    return { kind: 'error', message: errorText(body, 'Não foi possível gerar o debriefing.') };
  }
  const text = typeof body.debrief === 'string' ? body.debrief.trim() : '';
  return { kind: 'ok', data: text || 'Sem dados suficientes para o debriefing.' };
}

// --- Campos com rascunho

/** Texto digitado no campo hexadecimal: cor `#rrggbb` em minúsculas quando completo, senão `null`. */
export function hexDraftToColor(text: string): string | null {
  const raw = text.trim().toLowerCase();
  const withHash = raw.startsWith('#') ? raw : `#${raw}`;
  return /^#[0-9a-f]{6}$/.test(withHash) ? withHash : null;
}

/** Slider com rascunho: enquanto há arrasto ou envio pendente vale o valor local; solto, vale o do app. */
export function heldSliderValue(local: number, server: number, held: boolean): number {
  return held || !Number.isFinite(server) ? local : server;
}

// --- Teclado (interface/leitor-de-tela-voz-e-chaves)

/** A aba que recebe o foco com as setas, Home e End; `null` quando a tecla não é de navegação. */
export function tabKeyTarget(index: number, key: string, count: number): number | null {
  if (!(count > 0)) return null;
  if (key === 'ArrowRight') return (index + 1) % count;
  if (key === 'ArrowLeft') return (index - 1 + count) % count;
  if (key === 'Home') return 0;
  if (key === 'End') return count - 1;
  return null;
}

// --- Contraste (interface/desativado-com-contraste)

/** Piso do contraste entre o texto e o fundo do controle desativado. */
export const DISABLED_MIN_CONTRAST = 3;

const HEX_COLOR = /^#[0-9a-f]{6}$/i;

function luminance(hex: string): number {
  const lin = (c: number) => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  const ch = (at: number) => lin(parseInt(hex.slice(at, at + 2), 16) / 255);
  return 0.2126 * ch(1) + 0.7152 * ch(3) + 0.0722 * ch(5);
}

/** Contraste WCAG entre duas cores `#rrggbb`, de 1 a 21; cor fora do formato devolve `null`. */
export function contrastRatio(a: string, b: string): number | null {
  if (typeof a !== 'string' || typeof b !== 'string' || !HEX_COLOR.test(a) || !HEX_COLOR.test(b)) return null;
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
