/**
 * Vocabulário e formato das telas: uma função por grandeza, usada por todas.
 *
 * interface/formato-unico-por-grandeza, interface/vocabulario-de-piloto, interface/sem-dado-com-motivo,
 * interface/botao-sem-acao-desabilitado, telemetria/desgaste-num-campo-so.
 *
 * TypeScript puro e sem import de valor: o pytest avalia este arquivo pelo node.
 * As abreviações têm espelho em `src/ui/vocabulary.py`, com teste de igualdade.
 */

export type Num = number | null | undefined;

export const NO_DATA = '--';
export const NO_LAP_TIME = '-:--.---';

/** Rodas: a chave é a do `state` (`tires.fl`...), o rótulo é o que o piloto lê. */
export const TIRE_CORNERS = {
  fl: { short: 'DE', full: 'Dianteiro esquerdo' },
  fr: { short: 'DD', full: 'Dianteiro direito' },
  rl: { short: 'TE', full: 'Traseiro esquerdo' },
  rr: { short: 'TD', full: 'Traseiro direito' },
} as const;

export type TireCornerKey = keyof typeof TIRE_CORNERS;

/** Compostos: "D" é o seco genérico da SDK e não pode se confundir com o macio. */
export const TIRE_COMPOUNDS: Record<string, { short: string; full: string }> = {
  S: { short: 'S', full: 'Macio' },
  M: { short: 'M', full: 'Médio' },
  H: { short: 'H', full: 'Duro' },
  D: { short: 'SC', full: 'Seco' },
  W: { short: 'CH', full: 'Chuva' },
};

/** Unidades: "L" é só litro; volta é "v" depois da quantidade e "V" antes do número da volta. */
export const UNITS = {
  liters: { short: 'L', full: 'litros' },
  laps: { short: 'v', full: 'voltas' },
  lap_number: { short: 'V', full: 'Volta' },
  pressure: { short: 'bar', full: 'bar' },
  temperature: { short: '°C', full: 'graus Celsius' },
  speed: { short: 'km/h', full: 'quilômetros por hora' },
  seconds: { short: 's', full: 'segundos' },
  percent: { short: '%', full: 'por cento' },
} as const;

/** Casas decimais de cada grandeza. */
export const DIGITS = {
  liters: 1,
  fuel_per_lap: 2,
  laps: 1,
  pressure: 2,
  temperature: 0,
  wind: 0,
  speed: 0,
  gap: 1,
  delta: 3,
  percent: 0,
  brake_bias: 1,
  response_time: 1,
} as const;

/** Ambiente da sessão salva, como o usuário lê. */
export const ENVIRONMENT_LABELS: Record<string, string> = {
  online_official: 'Online oficial',
  online_unofficial: 'Online não oficial',
  offline: 'Offline',
  mock: 'Demonstração',
};

/** Filtros da lista de sessões: um por ambiente real, mais "Todas". */
export const ENVIRONMENT_FILTERS: Array<[string, string]> = [
  ['all', 'Todas'],
  ['online_official', 'Oficial'],
  ['online_unofficial', 'Não oficial'],
  ['offline', 'Offline'],
];

/** No jogo sem sessão oficial, os dois filtros de online são um só. */
const ENVIRONMENT_FILTERS_NO_OFFICIAL: Array<[string, string]> = [
  ['all', 'Todas'],
  ['online', 'Online'],
  ['offline', 'Offline'],
];

export function environmentFilters(state: GameState): Array<[string, string]> {
  return hasCap(state, 'official_sessions') ? ENVIRONMENT_FILTERS : ENVIRONMENT_FILTERS_NO_OFFICIAL;
}

/** Filtro que não existe no jogo ativo vale "Todas". */
export function matchesEnvironment(env: string, filter: string, state: GameState): boolean {
  if (filter === 'all' || !environmentFilters(state).some(([id]) => id === filter)) return true;
  return filter === 'online' ? env.startsWith('online') : env === filter;
}

/** Rodas como a SDK as chama na programação do box ("LF, RR"), traduzidas pela tela. */
export const SDK_WHEELS: Record<string, TireCornerKey> = { LF: 'fl', RF: 'fr', LR: 'rl', RR: 'rr' };

/** Resumo dos pneus marcados no box: "LF, RR" vira "DE, TD"; o resto passa como veio. */
export function tiresSummaryLabel(summary: string | null | undefined): string {
  return String(summary || '').replace(/\b(LF|RF|LR|RR)\b/g, (w) => TIRE_CORNERS[SDK_WHEELS[w]].short);
}

export const DEMO_MODE_LABEL = 'modo demonstração';
export const DEMO_BADGE = 'DEMONSTRAÇÃO';

export const REASON_NO_SIM = 'sem simulador conectado';
export const REASON_NO_LAP = 'complete uma volta';
export const REASON_NO_LAP_LIMIT = 'sessão sem limite de voltas';

/** interface/jogo-ativo-na-tela: nome do jogo ativo; antes do primeiro quadro, o iRacing. */
export function gameName(state: { game_name?: string } | null | undefined): string {
  return state?.game_name || 'iRacing';
}

type GameState =
  | { game_name?: string; capabilities?: string[]; energy?: { level_pct: number; laps_remaining: number | null } | null }
  | null
  | undefined;

/** O que só o outro jogo tem; antes do primeiro quadro, ou em quadro sem a lista, vale o iRacing. */
const NOT_IRACING = ['virtual_energy', 'live_tires', 'fcy', 'track_limits', 'driver_swap', 'damage'];

/** interface/so-mostra-o-que-o-jogo-tem: o jogo ativo tem este recurso? A tabela é a de `src/telemetry/game.py`. */
export function hasCap(state: GameState, capability: string): boolean {
  const caps = state?.capabilities;
  return Array.isArray(caps) ? caps.includes(capability) : !NOT_IRACING.includes(capability);
}

/** Linha no lugar dos botões de box, no jogo que não os aceita; `null` quando há botões. */
export function pitInGameNote(state: GameState): string | null {
  if (hasCap(state, 'pit.commands')) return null;
  return `No ${gameName(state)} o box se marca no próprio jogo; o engenheiro só aconselha.`;
}

/** interface/energia-e-pneus-ao-vivo: "62% · 7,4 v"; `null` no carro sem energia virtual. */
export function energyText(state: GameState): string | null {
  const energy = state?.energy;
  if (!energy || !isNum(energy.level_pct)) return null;
  const pct = fmtPercent(energy.level_pct);
  return isNum(energy.laps_remaining) ? `${pct} · ${fmtLaps(energy.laps_remaining)}` : pct;
}

const ENERGY_LIMITS = 'Voltas que a energia ainda dá: ela acaba antes do combustível';

/** Autonomia da tela: a do que acabar primeiro, combustível ou energia, e o rótulo que diz qual. */
export function rangeView(
  fuel: { laps_remaining: Num; range_laps?: Num; range_limit?: string } | null | undefined,
): { laps: Num; label: string; title: string; energyTitle?: string } {
  const byEnergy = fuel?.range_limit === 'energy';
  return {
    laps: fuel?.range_laps ?? fuel?.laps_remaining,
    label: byEnergy ? 'Aut. energia' : 'Autonomia',
    title: byEnergy ? ENERGY_LIMITS : 'Voltas que o tanque ainda dá',
    // Para o bloco que não tinha dica: só explica quando é a energia que limita
    energyTitle: byEnergy ? ENERGY_LIMITS : undefined,
  };
}

export const pitNoSim = (game: string = gameName(null)): string => `Sem simulador conectado: entre numa sessão do ${game}`;
export const PIT_NO_AVG = 'Sem média de consumo: complete uma volta';

function isNum(v: Num): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}

/** Número com vírgula decimal; ausente ou inválido vira "--". Nunca "-0". */
export function fmtNumber(v: Num, digits = 0): string {
  if (!isNum(v)) return NO_DATA;
  const fixed = v.toFixed(digits);
  const clean = Number(fixed) === 0 ? fixed.replace('-', '') : fixed;
  return clean.replace('.', ',');
}

/** Como `fmtNumber`, com "+" quando o valor arredondado é positivo; zero sai sem sinal. */
export function fmtSigned(v: Num, digits = 0): string {
  if (!isNum(v)) return NO_DATA;
  const text = fmtNumber(v, digits);
  return Number(v.toFixed(digits)) > 0 ? `+${text}` : text;
}

function withUnit(text: string, unit: string, glue = ' '): string {
  return text === NO_DATA ? NO_DATA : `${text}${glue}${unit}`;
}

/** Combustível no tanque, a abastecer ou marcado no box: "42,5 L". */
export function fmtLiters(v: Num, unit = true): string {
  const text = fmtNumber(v, DIGITS.liters);
  return unit ? withUnit(text, UNITS.liters.short) : text;
}

/** Litros a abastecer, com sinal: "+12,5 L". */
export function fmtLitersSigned(v: Num): string {
  return withUnit(fmtSigned(v, DIGITS.liters), UNITS.liters.short);
}

/** Consumo por volta: "2,35 L". */
export function fmtFuelPerLap(v: Num, unit = true): string {
  const text = fmtNumber(v, DIGITS.fuel_per_lap);
  return unit ? withUnit(text, UNITS.liters.short) : text;
}

/** Quantidade de voltas com fração (autonomia): "4,2 v". */
export function fmtLaps(v: Num, unit = true): string {
  const text = fmtNumber(v, DIGITS.laps);
  return unit ? withUnit(text, UNITS.laps.short) : text;
}

/** Margem de combustível em voltas: "+1,3 v". */
export function fmtLapsSigned(v: Num): string {
  return withUnit(fmtSigned(v, DIGITS.laps), UNITS.laps.short);
}

/** Contagem inteira de voltas (stint, voltas feitas): "5 v". */
export function fmtLapCount(v: Num): string {
  return withUnit(fmtNumber(v, 0), UNITS.laps.short);
}

/** Número da volta: "V12". */
export function fmtLapNumber(v: Num): string {
  return isNum(v) ? `${UNITS.lap_number.short}${Math.trunc(v)}` : NO_DATA;
}

/** Pressão do pneu: "1,72 bar". */
export function fmtPressure(v: Num, unit = true): string {
  const text = fmtNumber(v, DIGITS.pressure);
  return unit ? withUnit(text, UNITS.pressure.short) : text;
}

/** Temperatura: "32 °C". */
export function fmtTemp(v: Num): string {
  return withUnit(fmtNumber(v, DIGITS.temperature), UNITS.temperature.short);
}

export const TRACK_AIR_LABEL = 'Pista / Ar';

/** Temperaturas da pista e do ar, sempre nesta ordem: "32 °C / 24 °C". */
export function fmtTrackAir(trackC: Num, airC: Num): string {
  if (!isNum(trackC) && !isNum(airC)) return NO_DATA;
  return `${fmtTemp(trackC)} / ${fmtTemp(airC)}`;
}

/** Vento: "12 km/h". */
export function fmtWind(v: Num): string {
  return withUnit(fmtNumber(v, DIGITS.wind), UNITS.speed.short);
}

/** Velocidade sem unidade, para coluna que já diz km/h: "187". */
export function fmtSpeed(v: Num): string {
  return fmtNumber(v, DIGITS.speed);
}

/** Gap em segundos, sem unidade: "1,2"; com `signed`, "+1,2" e "-0,8". */
export function fmtGap(v: Num, signed = false): string {
  return signed ? fmtSigned(v, DIGITS.gap) : fmtNumber(v, DIGITS.gap);
}

/** Gap para o líder, sempre atrás dele: "+1,2"; sem gap, "--". */
export function fmtGapToLeader(v: Num): string {
  return isNum(v) && v > 0 ? `+${fmtNumber(v, DIGITS.gap)}` : NO_DATA;
}

/** Gap para o carro vizinho, com sinal e unidade: "+1,2 s"; sem gap, "--". */
export function fmtGapSeconds(v: Num): string {
  return withUnit(fmtSigned(v, DIGITS.gap), UNITS.seconds.short);
}

/**
 * Coluna de gap da tabela de posições. O líder mostra a volta em que está ("V12"):
 * a SDK manda o gap dele como 0, e não como ausente.
 */
export function standingsGapCell(
  row: { pos: number; lap: number; gap_leader: Num; gap_player: Num },
  mode: 'standings' | 'relative',
): { text: string; title: string | null } {
  if (mode === 'relative') {
    const text = fmtGap(row.gap_player, true);
    return { text, title: text === NO_DATA ? 'sem diferença medida ainda' : null };
  }
  if (row.pos === 1 && !(isNum(row.gap_leader) && row.gap_leader > 0)) {
    return { text: fmtLapNumber(row.lap), title: `Líder, na volta ${row.lap}` };
  }
  const text = fmtGapToLeader(row.gap_leader);
  return { text, title: text === NO_DATA ? 'sem diferença medida ainda' : null };
}

/** Delta de volta, ganho ou perda: "+0,123 s". */
export function fmtDelta(v: Num): string {
  return withUnit(fmtSigned(v, DIGITS.delta), UNITS.seconds.short);
}

/** Tempo curto sem sinal (curva, regularidade): "0,412 s". */
export function fmtSeconds(v: Num): string {
  return withUnit(fmtNumber(v, DIGITS.delta), UNITS.seconds.short);
}

/** Segundos inteiros (reparo): "45 s". */
export function fmtWholeSeconds(v: Num): string {
  return withUnit(fmtNumber(v, 0), UNITS.seconds.short);
}

/** Tempo de resposta gravado em milissegundos, mostrado em segundos: "2,3 s". */
export function fmtResponseTime(ms: Num): string {
  return withUnit(fmtNumber(isNum(ms) ? ms / 1000 : null, DIGITS.response_time), UNITS.seconds.short);
}

/** Porcentagem colada ao número: "45%"; balanço de freio usa 1 casa. */
export function fmtPercent(v: Num, digits: number = DIGITS.percent): string {
  return withUnit(fmtNumber(v, digits), UNITS.percent.short, '');
}

export function fmtBrakeBias(v: Num): string {
  return fmtPercent(v, DIGITS.brake_bias);
}

/** Tempo de volta na notação do iRacing: "1:23.456". É a única grandeza com ponto. */
export function fmtLapTime(sec: Num): string {
  if (!isNum(sec) || sec <= 0) return NO_LAP_TIME;
  const mins = Math.floor(sec / 60);
  const rem = sec - mins * 60;
  return `${mins}:${rem.toFixed(3).padStart(6, '0')}`;
}

/** Cronômetro da volta em curso, com centésimos: "1:23.45". */
export function fmtLapClock(sec: Num): string {
  if (!isNum(sec) || sec <= 0) return '--:--';
  const mins = Math.floor(sec / 60);
  const rem = sec - mins * 60;
  return `${mins}:${rem.toFixed(2).padStart(5, '0')}`;
}

export function environmentLabel(env: string | null | undefined, state: GameState = null): string {
  const key = String(env || '');
  if (key.startsWith('online') && !hasCap(state, 'official_sessions')) return 'Online';
  return ENVIRONMENT_LABELS[key] ?? key.replace(/_/g, ' ');
}

export function compoundLabel(compound: string | null | undefined): { short: string; full: string } {
  const key = String(compound || 'D').toUpperCase();
  return TIRE_COMPOUNDS[key] ?? TIRE_COMPOUNDS.D;
}

export interface TireWearView {
  pct: number | null;
  estimated: boolean;
  /** "~78% est.", "78%" ou "--". */
  text: string;
  /** Versão curta para célula apertada: "~78%". */
  short: string;
  title: string;
}

export const WEAR_TITLE_ESTIMATED =
  'Estimativa pelas voltas e pelo ritmo do stint: o iRacing só mede o desgaste quando o carro para no box.';
export const WEAR_TITLE_MEASURED = 'Última leitura medida no box; o iRacing não atualiza o desgaste na pista.';
export const WEAR_TITLE_LIVE = 'Borracha que resta, medida na pista.';
export const WEAR_TITLE_MISSING = 'Sem leitura ainda: aparece depois de uma volta ou de uma parada no box.';

/**
 * telemetria/desgaste-num-campo-so: as telas leem só `wear_pct` e `wear_estimated` da roda;
 * a escolha entre leitura do box e estimativa é feita no Python (`display_tire_wear`).
 */
export function tireWearView(
  corner: { wear_pct?: number | null; wear_estimated?: boolean; live?: boolean } | null | undefined,
): TireWearView {
  const pct = isNum(corner?.wear_pct) ? Math.round(corner!.wear_pct as number) : null;
  if (pct === null) {
    return { pct: null, estimated: false, text: NO_DATA, short: NO_DATA, title: WEAR_TITLE_MISSING };
  }
  const estimated = Boolean(corner?.wear_estimated);
  const base = fmtPercent(pct);
  return estimated
    ? { pct, estimated, text: `~${base} est.`, short: `~${base}`, title: WEAR_TITLE_ESTIMATED }
    : { pct, estimated, text: base, short: base, title: corner?.live ? WEAR_TITLE_LIVE : WEAR_TITLE_MEASURED };
}

/**
 * interface/energia-e-pneus-ao-vivo: o que a célula da roda mostra. Com leitura na pista, composto e temperatura
 * de agora; sem ela, pressão fria e temperatura da última parada.
 */
export function tireView(
  corner:
    | { cold_pressure_bar: Num; last_pit_temp_c: Num; live?: boolean; live_temp_c?: Num; compound?: string | null }
    | null
    | undefined,
  carCompound: string,
): { isWet: boolean; main: string; unit: string; temp: string; tempTitle: string } {
  if (corner?.live) {
    const code = corner.compound || carCompound;
    return {
      isWet: code === 'W',
      main: compoundLabel(code).full,
      unit: '',
      temp: fmtTemp(corner.live_temp_c),
      tempTitle: 'Temperatura do pneu na pista',
    };
  }
  return {
    isWet: carCompound === 'W',
    main: fmtPressure(corner?.cold_pressure_bar, false),
    unit: UNITS.pressure.short,
    temp: fmtTemp(corner?.last_pit_temp_c),
    tempTitle: 'Temperatura na última parada no box',
  };
}

export type FuelField = 'range' | 'margin' | 'avg';

/**
 * interface/sem-dado-com-motivo: por que um número de combustível está em "--".
 * Devolve `null` quando o valor existe.
 */
export function fuelMissingReason(
  field: FuelField,
  ctx: { connected: boolean; avg: Num; range: Num; margin: Num },
): string | null {
  const value = field === 'range' ? ctx.range : field === 'margin' ? ctx.margin : ctx.avg;
  if (isNum(value)) return null;
  if (!ctx.connected) return REASON_NO_SIM;
  if (field === 'margin' && isNum(ctx.avg) && isNum(ctx.range)) return REASON_NO_LAP_LIMIT;
  return REASON_NO_LAP;
}

const FUEL_FIELD_NAMES: Record<FuelField, string> = { range: 'autonomia', margin: 'margem', avg: 'média' };

/**
 * Linha visível abaixo do bloco de combustível; `null` quando não falta nada.
 * `fields` são os números que o bloco mostra: a linha não fala do que a tela não tem.
 */
export function fuelMissingHint(
  ctx: { connected: boolean; avg: Num; range: Num; margin: Num },
  fields: FuelField[] = ['range', 'margin', 'avg'],
): string | null {
  const byReason = new Map<string, string[]>();
  for (const field of fields) {
    const name = FUEL_FIELD_NAMES[field];
    const reason = fuelMissingReason(field, ctx);
    if (reason) byReason.set(reason, [...(byReason.get(reason) ?? []), name]);
  }
  if (byReason.size === 0) return null;
  return [...byReason.entries()].map(([reason, list]) => `Sem ${list.join(', ')}: ${reason}`).join(' · ');
}

/** Por que delta ou tempo de volta está em "--"; `null` quando o valor existe. */
export function lapMissingReason(value: Num, connected: boolean): string | null {
  if (isNum(value) && (value as number) !== 0) return null;
  return connected ? REASON_NO_LAP : REASON_NO_SIM;
}

/** Como `lapMissingReason`, para delta: zero é um valor válido. */
export function deltaMissingReason(value: Num, connected: boolean): string | null {
  if (isNum(value)) return null;
  return connected ? REASON_NO_LAP : REASON_NO_SIM;
}

/**
 * interface/botao-sem-acao-desabilitado: motivo pelo qual um botão de box não pode agir,
 * ou `null` quando pode.
 */
export function pitDisabledReason(action: string, ctx: { connected: boolean; avg: Num; game?: string }): string | null {
  if (!ctx.connected) return pitNoSim(ctx.game);
  if (action === 'fuel_auto' && !(isNum(ctx.avg) && (ctx.avg as number) > 0)) return PIT_NO_AVG;
  return null;
}

export interface PitButtonSpec {
  action: string;
  label: string;
  title: string;
}

/** Botões de serviço do Pit Wall: rótulo por extenso e o que cada um faz. */
export const PIT_BUTTONS: PitButtonSpec[] = [
  { action: 'fuel_auto', label: 'Abastecer', title: 'Marca no box o combustível que falta para chegar ao fim da corrida.' },
  { action: 'tires_all', label: '4 pneus', title: 'Marca a troca dos quatro pneus na próxima parada.' },
  { action: 'tires_front', label: 'Dianteiros', title: 'Marca a troca só dos dois pneus dianteiros.' },
  { action: 'tires_none', label: 'Sem pneus', title: 'Desmarca a troca de pneus.' },
  { action: 'windshield', label: 'Para-brisa', title: 'Marca a limpeza do para-brisa (tira uma película).' },
  { action: 'fast_repair', label: 'Reparo rápido', title: 'Marca o uso de um reparo rápido (Fast Repair) na próxima parada.' },
  { action: 'clear', label: 'Limpar', title: 'Desmarca todos os serviços de box.' },
];

/** interface/box-diz-o-que-faz: o botão vermelho só avisa os outros pilotos. */
export const BOX_CALL_BUTTON: PitButtonSpec = {
  action: 'box_this_lap',
  label: 'Avisar box',
  title:
    'Envia a mensagem de chat nº 1 do iRacing aos outros pilotos, avisando que você vai entrar no box. Não marca nenhum serviço.',
};

/** Mensagens de chat do iRacing: o nome é o uso comum; o texto é o que está gravado no jogo. */
export const CHAT_MACROS: Array<{ macro: number; label: string; title: string }> = [
  ['Box', 'entrando no box'],
  ['Saindo', 'saindo do box'],
  ['Esquerda', 'passando pela esquerda'],
  ['Direita', 'passando pela direita'],
  ['Desculpa', 'pedido de desculpa'],
  ['Obrigado', 'agradecimento'],
].map(([name, use], idx) => ({
  macro: idx + 1,
  label: `${idx + 1} ${name}`,
  title: `Envia a mensagem de chat nº ${idx + 1} do iRacing aos outros pilotos (uso comum: ${use}). O texto é o que está gravado no jogo.`,
}));
