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

export type WelcomeStep = 'video' | 'tour' | 'discord';

interface WelcomeFlags {
  v2_video_watched?: boolean;
  v2_tour_completed?: boolean;
  show_discord_card?: boolean;
}

/** Próximo modal pendente depois de `after`; `start` é a abertura do app. */
export function nextWelcomeStep(
  after: 'start' | 'video' | 'tour',
  ui: WelcomeFlags | null | undefined
): WelcomeStep | null {
  if (after === 'start' && ui?.v2_video_watched === false) return 'video';
  if (after !== 'tour' && ui?.v2_tour_completed === false) return 'tour';
  return ui?.show_discord_card ? 'discord' : null;
}

/** Qual modal de boas-vindas o Esc fecha, pelo mesmo caminho do botão. */
export function escapeWelcomeAction(videoOpen: boolean, tourOpen: boolean): 'video' | 'tour' | null {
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
