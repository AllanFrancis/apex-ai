/** Decisões puras do primeiro uso e dos testes de microfone e voz: o que a tela mostra, sem React. */

type Dict = Record<string, any>;

const isDict = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v);

// --- Sensibilidade (interface/sensibilidade-sobe-mais-sensivel)

/** Faixa de `voice.energy_threshold` que o controle cobre: o volume mínimo para captar a voz. */
export const THRESHOLD_LEAST_SENSITIVE = 0.08;
export const THRESHOLD_MOST_SENSITIVE = 0.004;
export const DEFAULT_THRESHOLD = 0.015;

const SPAN = THRESHOLD_LEAST_SENSITIVE - THRESHOLD_MOST_SENSITIVE;

/** Valor salvo (volume mínimo) -> posição do controle, de 0 a 100: maior é mais sensível. */
export function sensitivityPct(threshold: unknown): number {
  const raw = typeof threshold === 'number' && Number.isFinite(threshold) ? threshold : DEFAULT_THRESHOLD;
  const clamped = Math.max(THRESHOLD_MOST_SENSITIVE, Math.min(THRESHOLD_LEAST_SENSITIVE, raw));
  return Math.round(((THRESHOLD_LEAST_SENSITIVE - clamped) / SPAN) * 100);
}

/** Posição do controle -> valor que vai para `voice.energy_threshold`, com 4 casas. */
export function thresholdFromSensitivity(pct: number): number {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(pct) ? pct : 0));
  return Math.round((THRESHOLD_LEAST_SENSITIVE - (clamped / 100) * SPAN) * 10000) / 10000;
}

// --- Medidor de nível (interface/teste-de-microfone-e-voz)

export const METER_KEEPALIVE_MS = 2000;
const METER_FULL_RMS = 0.25;

/** Posição (0 a 100) de um nível na barra; a raiz dá espaço à voz baixa, que é onde se ajusta. */
export function meterPct(rms: unknown): number {
  const level = typeof rms === 'number' && Number.isFinite(rms) ? Math.max(0, rms) : 0;
  return Math.round(Math.min(1, Math.sqrt(level / METER_FULL_RMS)) * 100);
}

/** O nível passa do volume mínimo: a escuta captaria esta voz. */
export function meterHears(rms: unknown, threshold: unknown): boolean {
  const limit = typeof threshold === 'number' && Number.isFinite(threshold) ? threshold : DEFAULT_THRESHOLD;
  return typeof rms === 'number' && Number.isFinite(rms) && rms >= limit;
}

// --- "Fale algo"

export const LISTEN_SECONDS = 4;

export type TestOutcome = { kind: 'ok' | 'warn' | 'error'; message: string };

const LISTEN_PROBLEMS: Record<string, string> = {
  silence: 'Não captei som. Confira o microfone escolhido e o volume dele no Windows, ou aumente a sensibilidade.',
  not_understood: 'Captei som, mas não entendi a frase. Fale mais perto do microfone e tente de novo.',
};

/** Resposta de `POST /api/mic/test/listen` como a tela a mostra. */
export function listenOutcome(httpOk: boolean, body: unknown): TestOutcome {
  if (!httpOk || !isDict(body) || body.ok === false) {
    const error = isDict(body) && typeof body.error === 'string' && body.error.trim();
    return { kind: 'error', message: error || 'O teste de microfone falhou. Tente de novo.' };
  }
  const text = typeof body.text === 'string' ? body.text.trim() : '';
  if (text) return { kind: 'ok', message: text };
  return { kind: 'warn', message: LISTEN_PROBLEMS[String(body.problem)] ?? LISTEN_PROBLEMS.not_understood };
}

/** Resposta de `POST /api/voice/test` e `POST /api/mic/test/meter`: vazio quando deu certo, senão o motivo. */
export function testError(httpOk: boolean, body: unknown, fallback: string): string {
  if (httpOk && isDict(body) && body.ok !== false) return '';
  return isDict(body) && typeof body.error === 'string' && body.error.trim() ? body.error.trim() : fallback;
}

// --- Assistente de primeiro uso (interface/assistente-de-primeiro-uso)

export type WizardStepId = 'game' | 'mic' | 'ptt' | 'voice' | 'ai' | 'test';

export const WIZARD_STEPS: Array<{ id: WizardStepId; title: string; optional: boolean }> = [
  { id: 'game', title: 'Escolha o jogo', optional: false },
  { id: 'mic', title: 'Escolha o microfone', optional: false },
  { id: 'ptt', title: 'Grave o botão de falar (Push-to-Talk)', optional: true },
  { id: 'voice', title: 'Ouça a voz do engenheiro', optional: false },
  { id: 'ai', title: 'Chave de IA', optional: true },
  { id: 'test', title: 'Faça um pedido de teste', optional: false },
];

/** Opções do passo do jogo, com os jogos que o app diz saber ler; automático é o padrão. */
export function gameOptions(settings: unknown): Array<{ value: string; label: string }> {
  const games = isDict(settings) && isDict(settings.telemetry) && Array.isArray(settings.telemetry.games) ? settings.telemetry.games : [];
  return [
    { value: 'auto', label: 'Automático (o que estiver aberto)' },
    ...games.filter((g: unknown) => isDict(g) && g.id && g.name).map((g: Dict) => ({ value: String(g.id), label: `Sempre ${g.name}` })),
  ];
}

/** projeto/funciona-sem-ia: o que o passo da chave diz a quem não tem chave. */
export const WITHOUT_AI_TEXT =
  'A chave é opcional. Sem ela, box, combustível, alertas, overlays, telemetria e a voz local ' +
  'continuam funcionando; só as perguntas livres ao engenheiro ficam com respostas locais mais simples.';

export const GEMINI_KEY_URL = 'https://aistudio.google.com/apikey';

/** Chave mascarada do Gemini na resposta do app, ou vazio se não há chave salva. */
export function savedGeminiKeyMask(settings: unknown): string {
  const providers = isDict(settings) && isDict(settings.ai) && Array.isArray(settings.ai.providers) ? settings.ai.providers : [];
  const gemini = providers.find((p: unknown) => isDict(p) && p.id === 'gemini');
  return isDict(gemini) && gemini.has_key && typeof gemini.key_masked === 'string' ? gemini.key_masked : '';
}

/** Modo de ativação depois de gravar um Push-to-Talk: o mesmo que Configurações faz (palavra de chamada vira PTT). */
export function modeAfterPttCapture(mode: unknown): string {
  return mode === 'wake_word' || typeof mode !== 'string' || !mode ? 'ptt' : mode;
}
