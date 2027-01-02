/** Organização da tela de Configurações: abas, velocidade da fala num controle só e "Restaurar padrão". */

type Dict = Record<string, any>;

const isDict = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v);

// --- Abas por assunto (interface/configuracoes-por-assunto): a primeira do grupo é a que abre

export const SETTINGS_TABS = [
  { id: 'voz', label: 'Voz e microfone' },
  { id: 'alertas', label: 'Alertas' },
  { id: 'ia', label: 'Inteligência artificial' },
  { id: 'box', label: 'Box e combustível' },
  { id: 'telas', label: 'Celular, OBS e janela' },
  { id: 'aparencia', label: 'Aparência e desempenho' },
] as const;

export type SettingsTabId = (typeof SETTINGS_TABS)[number]['id'];

// --- Grupos (interface/configuracoes-por-jogo): o que vale para tudo e o que é de cada jogo

export const GENERAL_GROUP = 'geral';

/** Um jogo, como o app o descreve no catálogo; `box`: o app comanda o box dele. */
export interface SettingsGame {
  id: string;
  name: string;
  box: boolean;
}

const GAME_TABS: readonly SettingsTabId[] = ['alertas', 'box'];

/** As abas com conteúdo no grupo, na ordem de `SETTINGS_TABS`. */
export function tabsOfGroup(game: SettingsGame | null): ReadonlyArray<(typeof SETTINGS_TABS)[number]> {
  if (!game) return SETTINGS_TABS.filter((tab) => tab.id !== 'box');
  return SETTINGS_TABS.filter((tab) => GAME_TABS.includes(tab.id) && (tab.id !== 'box' || game.box));
}

/** Padrões de fábrica do grupo aberto: os do jogo dele, ou os do jogo ativo no grupo Geral. */
export function defaultsOfGroup(catalog: SettingsCatalog | null, game: SettingsGame | null): Dict | null {
  if (!catalog) return null;
  return (game && catalog.defaults_by_game?.[game.id]) || catalog.defaults;
}

/** interface/leitor-de-tela-voz-e-chaves: os ids que ligam cada aba ao painel dela. */
export const SETTINGS_PANEL_ID = 'settings-tabpanel';
export const settingsTabDomId = (id: SettingsTabId): string => `settings-tab-${id}`;

// --- Velocidade da fala (interface/velocidade-num-controle-so)

export const SPEED_MIN = 0.8;
export const SPEED_MAX = 1.6;
export const SPEED_STEP = 0.05;

export type VoiceEngine = 'piper' | 'edge' | 'other';

/** Motor da voz escolhida, pelo prefixo do id ("piper:pt_BR-faber-medium", "edge:pt-BR-AntonioNeural"). */
export function voiceEngineOf(voiceId: unknown): VoiceEngine {
  const prefix = typeof voiceId === 'string' ? voiceId.split(':')[0] : '';
  return prefix === 'piper' || prefix === 'edge' ? prefix : 'other';
}

const clampSpeed = (value: number): number => {
  const v = Number.isFinite(value) ? value : 1;
  return Math.round(Math.min(SPEED_MAX, Math.max(SPEED_MIN, v)) * 100) / 100;
};

/**
 * "+40%" -> 1.4; texto que não é percentual com sinal vale 1 (velocidade normal). Sem corte: valor
 * gravado fora da faixa do controle (pela interface antiga ou à mão) aparece como é.
 */
export function edgeRateToSpeed(rate: unknown): number {
  const match = typeof rate === 'string' ? /^\s*([+-]?\d+(?:\.\d+)?)\s*%\s*$/.exec(rate) : null;
  return match ? Math.round((1 + Number(match[1]) / 100) * 100) / 100 : 1;
}

/** 1.4 -> "+40%", 0.8 -> "-20%", 1 -> "+0%": o formato que a voz online aceita. */
export function speedToEdgeRate(speed: number): string {
  const pct = Math.round((clampSpeed(speed) - 1) * 100);
  return `${pct < 0 ? '-' : '+'}${Math.abs(pct)}%`;
}

/**
 * Velocidade em uso no motor da voz, como está gravada (o rótulo não mente se ela estiver fora da
 * faixa do controle); `null` quando a voz não tem velocidade.
 */
export function speechSpeedOf(engine: VoiceEngine, audio: Dict | null | undefined): number | null {
  if (engine === 'piper') {
    const speed = Number(audio?.piper_speed ?? 1);
    return Number.isFinite(speed) ? Math.round(speed * 100) / 100 : 1;
  }
  if (engine === 'edge') return edgeRateToSpeed(audio?.edge_rate);
  return null;
}

/** O que gravar em `audio` quando o controle muda: só o campo do motor da voz escolhida. */
export function speechSpeedPatch(engine: VoiceEngine, speed: number): Dict {
  if (engine === 'piper') return { piper_speed: clampSpeed(speed) };
  if (engine === 'edge') return { edge_rate: speedToEdgeRate(speed) };
  return {};
}

// --- Restaurar padrão por seção (interface/restaurar-padrao-por-secao)

/**
 * Campos que cada seção devolve ao valor de fábrica. Os valores vêm do app (`defaults` de
 * `/api/settings/catalog`, lidos de `config/settings.default.yaml`); aqui ficam só os nomes.
 * De fora, de propósito: chaves de IA, atalho Push-to-Talk, voz escolhida, PIN e Modo Economia.
 */
export const SECTION_DEFAULT_FIELDS = {
  microfone: {
    voice: [
      'enabled',
      'mode',
      'stt_provider',
      'groq_whisper_auto',
      'wake_words',
      'mic_device',
      'energy_threshold',
      'silence_timeout_sec',
    ],
  },
  voz: {
    audio: ['volume', 'engineer_style', 'engineer_slang', 'radio_filter', 'output_device', 'piper_speed', 'edge_rate'],
  },
  falacao: { alerts: ['chatter'] },
  alertas: { alerts: ['rules'] },
  plano_lmu: { local_api: ['enabled', 'port', 'write'] },
  box: { auto_fuel: ['enabled', 'safety_margin_laps', 'trigger_mode'] },
  celular: { companion: ['enabled', 'port', 'allow_controls'] },
  janela: { obs: ['enabled', 'port'], ui: ['minimize_to_tray', 'start_minimized_to_tray', 'show_discord_card'] },
} as const;

export type RestorableSection = keyof typeof SECTION_DEFAULT_FIELDS;

/**
 * Rascunho com os valores de fábrica da seção. Campo que o app não mandou em `defaults` fica como
 * está; um objeto (as regras de alerta) é mesclado por chave, para não apagar o que o padrão não cita.
 */
export function withSectionDefaults(
  cfg: Dict,
  defaults: unknown,
  section: RestorableSection,
  economyOn = false
): Dict {
  if (!isDict(defaults)) return cfg;
  const next: Dict = { ...cfg };
  for (const [group, fields] of Object.entries(SECTION_DEFAULT_FIELDS[section])) {
    const source = defaults[group];
    if (!isDict(source)) continue;
    const target: Dict = { ...(cfg[group] ?? {}) };
    for (const name of fields as readonly string[]) {
      if (!(name in source)) continue;
      const value = source[name];
      target[name] = isDict(value) ? { ...(isDict(target[name]) ? target[name] : {}), ...value } : value;
    }
    next[group] = target;
  }
  return economyOn ? keepEconomyChoices(next, cfg) : next;
}

/**
 * Com o Modo Economia ligado, o que ele trocou (reconhecimento pela internet, coach de curvas
 * desligado) fica: restaurar uma seção não desfaz o Modo Economia pela metade.
 */
function keepEconomyChoices(next: Dict, cfg: Dict): Dict {
  const out = { ...next };
  if (isDict(cfg.voice) && 'stt_provider' in cfg.voice) {
    out.voice = { ...out.voice, stt_provider: cfg.voice.stt_provider };
  }
  const rules = cfg.alerts?.rules;
  if (isDict(rules) && 'corner_coaching' in rules) {
    out.alerts = { ...out.alerts, rules: { ...out.alerts?.rules, corner_coaching: rules.corner_coaching } };
  }
  return out;
}

/** A seção já está toda no padrão? (o botão "Restaurar padrão" fica apagado) */
export function sectionIsDefault(
  cfg: Dict,
  defaults: unknown,
  section: RestorableSection,
  economyOn = false
): boolean {
  return JSON.stringify(withSectionDefaults(cfg, defaults, section, economyOn)) === JSON.stringify(cfg);
}

/** Rascunho do cartão de IA no padrão de fábrica: ordem, ligado/desligado, modelo e endereço local. */
export function aiDraftDefaults<T extends { priority: string[]; models: Dict; enabled: Dict; urls: Dict }>(
  draft: T,
  defaults: unknown
): T {
  const ai = isDict(defaults) && isDict(defaults.ai) ? defaults.ai : null;
  if (!ai) return draft;
  const next = { ...draft, models: { ...draft.models }, enabled: { ...draft.enabled }, urls: { ...draft.urls } };
  if (Array.isArray(ai.provider_priority) && ai.provider_priority.length > 0) {
    next.priority = ai.provider_priority.map(String);
  }
  for (const [pid, conf] of Object.entries(isDict(ai.providers) ? ai.providers : {})) {
    if (!isDict(conf) || !(pid in draft.enabled)) continue;
    if (typeof conf.model === 'string') next.models[pid] = conf.model;
    if (typeof conf.enabled === 'boolean') next.enabled[pid] = conf.enabled;
    if (typeof conf.base_url === 'string') next.urls[pid] = conf.base_url;
  }
  return next;
}

// --- Catálogo dos alertas (alertas/catalogo-unico): a tela só mostra o que o app serve

export interface AlertRuleInfo {
  id: string;
  label: string;
  when: string;
  /** Jogo -> "quando dispara" diferente do geral. */
  when_in?: Record<string, string>;
  priority: string;
  quiet_on_low_chatter: boolean;
  /** Aviso que aceita gíria ligada (alertas/giria-ligada-ao-aviso). */
  slang_ok: boolean;
}

export interface AlertGroupInfo {
  id: string;
  label: string;
  rules: AlertRuleInfo[];
}

export interface ChatterLevelInfo {
  value: string;
  label: string;
  effect: string;
}

export interface SettingsCatalog {
  defaults: Dict;
  /** Os padrões de cada jogo, no mesmo formato de `defaults`. */
  defaults_by_game?: Record<string, Dict>;
  alerts: { groups: AlertGroupInfo[]; chatter_levels: ChatterLevelInfo[]; default_chatter: string };
}

/** Resposta de `/api/settings/catalog` conferida; `null` se não tiver o formato esperado. */
export function readSettingsCatalog(ok: boolean, body: unknown): SettingsCatalog | null {
  if (!ok || !isDict(body) || !isDict(body.defaults) || !isDict(body.alerts)) return null;
  const { groups, chatter_levels: levels, default_chatter: fallback } = body.alerts;
  if (!Array.isArray(groups) || !Array.isArray(levels) || typeof fallback !== 'string') return null;
  const ruleOk = (r: unknown) =>
    isDict(r) && typeof r.id === 'string' && typeof r.label === 'string' && typeof r.when === 'string';
  const groupOk = (g: unknown) =>
    isDict(g) && typeof g.id === 'string' && typeof g.label === 'string' && Array.isArray(g.rules) && g.rules.every(ruleOk);
  const levelOk = (l: unknown) => isDict(l) && typeof l.value === 'string' && typeof l.label === 'string';
  if (!groups.every(groupOk) || !levels.every(levelOk)) return null;
  return body as SettingsCatalog;
}
