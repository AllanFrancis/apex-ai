"""Textos, formatos e cores comuns dos overlays, do nativo e do OBS.

Uma tabela so: o overlay nativo chama as funcoes daqui e a pagina do OBS recebe as mesmas tabelas
e um espelho em JavaScript das funcoes (`shared_js`), conferido por teste contra o Python.
Abreviacoes e casas decimais vem de `src/vocabulary.py` (interface/vocabulario-de-piloto).
"""
from __future__ import annotations

import json
from typing import Any

from src.telemetry.game import IRACING, game_profile
from src.vocabulary import (
    DIGITS,
    NO_DATA,
    SDK_WHEELS,
    TIRE_COMPOUNDS,
    TIRE_CORNERS,
    UNITS,
    format_delta,
    format_fuel_per_lap,
    format_gap,
    format_gap_seconds,
    format_gap_to_leader,
    format_lap_count,
    format_lap_number,
    format_laps,
    format_laps_signed,
    format_liters,
    format_liters_signed,
    format_number,
    format_percent,
    format_whole_seconds,
    with_unit,
)

# overlays/nomes-em-portugues: id -> (nome, o que mostra). O id nunca muda.
OVERLAY_NAMES: dict[str, tuple[str, str]] = {
    "standings": ("Classificação", "Grid, bandeiras e iRating"),
    "relative": ("Relativo", "Carros ao redor na pista"),
    "spotter_rejoin": ("Spotter e Retorno", "Carro ao lado e volta segura à pista"),
    "inputs": ("Pedais e Volante", "Pedais, giro e volante a 60 Hz"),
    "radar": ("Radar de Proximidade", "Carros ao redor, vistos de cima"),
    "pit_lane": ("Barra do Box", "Velocidade, limite e reparos"),
    "delta_bar": ("Barra de Delta", "Melhor volta e volta ótima"),
    "gap_rivals": ("Frente & Trás", "Rivais mais próximos na pista"),
    "mini_fuel": ("Mini Combustível", "Tanque, margem e box"),
    "track_map": ("Mapa da Pista", "Carros no traçado e saída do box"),
    "apex_ai": ("Legenda do Rádio", "Pergunta + Resposta + Estado da voz"),
}
# O OBS chama o spotter de "spotter"; o nativo, de "spotter_rejoin" (armadilha spotter-tem-dois-nomes)
OBS_ID_ALIASES: dict[str, str] = {"spotter": "spotter_rejoin"}
# Nomes de antes, que nao podem voltar a nenhuma lista
OLD_OVERLAY_NAMES: tuple[str, ...] = (
    "Standings BO2",
    "Relative BO2",
    "Radar Forza",
    "Forza Style",
    "Delta Bar F1",
    "Pit Exit Ghost",
    "Pit Lane Bar",
    "Inputs Telemetry",
    "Inputs 60",
    "Spotter Visual",
    "Spotter + Rejoin",
    "click-through",
)


def overlay_name(overlay_id: str) -> str:
    return OVERLAY_NAMES[OBS_ID_ALIASES.get(overlay_id, overlay_id)][0]


def overlay_label(overlay_id: str) -> str:
    """Nome e descricao, como as listas mostram: "Barra do Box (Velocidade, limite e reparos)"."""
    name, desc = OVERLAY_NAMES[OBS_ID_ALIASES.get(overlay_id, overlay_id)]
    return f"{name} ({desc})"


# overlays/vazio-unico: um marcador so, nesta cor, em qualquer overlay
NEUTRAL_COLOR = "#94a3b8"
COLORS: dict[str, str] = {
    "ok": "#4ade80",
    "warn": "#fbbf24",
    "bad": "#f87171",
    "neutral": NEUTRAL_COLOR,
    "text": "#f8fafc",
}
# Marcadores de vazio de antes, que nao podem voltar
OLD_EMPTY_MARKERS: tuple[str, ...] = ("--:--", "-:--.---", "--.---", "—", "-.-k", "---", "9.9+", "--%")

# overlays/gap-margem-tendencia
GAP_CLOSE_SEC = 1.0
MARGIN_OK_LAPS = 0.5
MARGIN_WARN_LAPS = 0.0
TREND_DIGITS = 2
TREND_MIN_SEC = 0.05
# overlays/pit-lane-excesso
PIT_LIMIT_FALLBACK_KPH = 60.0
# overlays/radar-de-proximidade: o que se escreve sobre o carro, alem da cor
RADAR_MARKS: dict[str, str] = {"danger": "!!", "near": "!", "far": ""}

LABELS: dict[str, str] = {
    "lap": "Volta",
    "best": "MELHOR",
    "last": "ÚLTIMA",
    "last_short": "Últ",
    "gap": "DIF",
    "stint": "STINT",
    "tow": "REBOQUE",
    "pit": "BOX",
    "out": "SAIU",
    "class": "Classe",
    "session": "Sessão",
    "track": "PISTA",
    "incidents": "INC",
    "cars": "carros",
    "you": "VOCÊ",
    "lap_ahead": "+1V",
    "lap_behind": "-1V",
    "rejoin_hold": "ESPERE",
    "rejoin_caution": "ATENÇÃO",
    "rejoin_clear": "LIVRE",
    "limiter_on": "LIMITADOR LIGADO",
    "limiter_off": "LIMITADOR DESLIGADO",
    "repair_required": "REPARO OBRIG.",
    "repair_optional": "REPARO OPC.",
    "no_repairs": "SEM REPAROS",
    "stop": "PARADA",
    "in_stall": "PARADO NO BOX",
    "pit_road": "NA VIA DO BOX",
    "limit": "LIMITE",
    "limit_assumed": "suposto: pista não informou",
    "tank": "TANQUE",
    "range": "AUTONOMIA",
    "range_energy": "AUT. ENERGIA",
    "energy": "ENERGIA",
    "margin": "MARGEM",
    "critical": "CRÍTICO",
    "box_fuel": "BOX:",
    "box_no_fuel": "BOX: SEM COMBUSTÍVEL",
    "per_lap": "por volta",
    "average": "Média",
    "no_average": "complete uma volta",
    "delta_best": "MELHOR",
    "delta_optimal": "ÓTIMO",
    "no_delta": "sem volta de referência",
    "ahead": "À FRENTE",
    "behind": "ATRÁS",
    "close": "PERTO",
    "no_traffic": "Sem tráfego",
    "rivals_header": "NA PISTA  ·  FRENTE & TRÁS",
    "trend_closing": "fecha",
    "trend_opening": "abre",
    "wear_unknown": "sem leitura",
    "tires": "PNEUS",
    "tires_rain": "CHUVA",
    "tires_dry": "SECO",
    "refuel": "ABASTECER",
    "no": "NÃO",
    "pit_limit": "LIMITE DO BOX",
    "repair": "REPARO",
    "no_repair": "SEM REPARO",
    "in_pit": "NO BOX",
    "on_track": "NA PISTA",
    "fast_repair": "REPARO RÁPIDO",
    "windshield": "PARA-BRISA",
    "clean": "LIMPAR",
    "active": "ATIVO",
    "fuel": "COMBUSTÍVEL",
    "pit_plan": "PLANO DE BOX",
    "grid_card": "GRID / AO REDOR",
    "no_grid": "Sem dados de grid.",
    "weather": "CLIMA & VENTO",
    "weather_short": "CLIMA",
    "rain": "CHUVA",
    "track_word": "pista",
    "map": "MAPA DA PISTA",
    "speed_unit": "km/h",
    "throttle": "ACEL",
    "brake": "FREIO",
    "clutch": "EMBR",
    "throttle_letter": "A",
    "brake_letter": "F",
    "clutch_letter": "E",
    "drag": "ARRASTE",
    "how_to_lock": 'Travar: botão no app ou diga "travar overlays"',
}

SESSION_LABELS: dict[str, str] = {
    "unknown": "Sessão",
    "race": "Corrida",
    "practice": "Treino",
    "open practice": "Treino",
    "offline testing": "Teste",
    "qualify": "Classificação",
    "lone qualify": "Classificação",
    "open qualify": "Classificação",
    "warmup": "Aquecimento",
}


def session_label(raw: str | None) -> str:
    """Tipo de sessao da SDK em portugues; o que a tabela nao conhece sai como veio."""
    text = (raw or "").strip()
    if not text:
        return LABELS["session"]
    return SESSION_LABELS.get(text.lower(), text)


def lap_progress(lap: int | None, laps_total: int | None) -> str:
    """"Volta 5/~20"; sem total estimado, "Volta 5"."""
    if lap is None:
        return f"{LABELS['lap']} {NO_DATA}"
    if laps_total is not None and laps_total > lap:
        return f"{LABELS['lap']} {int(lap)}/~{int(laps_total)}"
    return f"{LABELS['lap']} {int(lap)}"


def session_clock(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return NO_DATA
    tot = int(seconds)
    hh, rem = divmod(tot, 3600)
    mm, ss = divmod(rem, 60)
    return f"{hh}:{mm:02d}:{ss:02d}" if hh > 0 else f"{mm:02d}:{ss:02d}"


def lap_time(seconds: float | None) -> str:
    """Tempo de volta "1:23.456" (a unica grandeza com ponto); sem volta, "--"."""
    if seconds is None or seconds != seconds or seconds <= 0:
        return NO_DATA
    mins = int(seconds // 60)
    rem = seconds - mins * 60
    return f"{mins}:{rem:06.3f}"


def sof_text(sof_k: str | None) -> str:
    """SOF e iRating ja formatados, com virgula ("2,4k"); o vazio de `format_irating_k` vira o marcador unico."""
    return NO_DATA if not sof_k or sof_k.startswith("-") else sof_k.replace(".", ",")


def empty_color(text: str, color: str) -> str:
    """overlays/vazio-unico: o marcador de vazio sai sempre na cor neutra, sozinho ou depois do rotulo ("SOF --")."""
    return NEUTRAL_COLOR if text == NO_DATA or text.endswith(f" {NO_DATA}") else color


def standings_gap(position: int | None, lap: int | None, gap_to_leader_sec: float | None) -> str:
    """Coluna DIF da classificacao: o lider mostra a volta ("V12"), os outros "+1,2"."""
    if position == 1 and not (gap_to_leader_sec is not None and gap_to_leader_sec > 0):
        return format_lap_number(max(1, int(lap or 1)))
    return format_gap_to_leader(gap_to_leader_sec)


def relative_gap(gap_to_player_sec: float | None) -> str:
    """Gap para o piloto, com o sinal de telemetria/sinal-do-gap: "+1,2" a frente, "-0,8" atras."""
    return format_gap(gap_to_player_sec, signed=True)


def lap_rel_mark(lap_rel: int | None) -> str:
    """Volta a mais ou a menos, escrita: "+1V" esta uma volta a frente, "-1V" e retardatario."""
    if not lap_rel:
        return ""
    return LABELS["lap_ahead"] if lap_rel > 0 else LABELS["lap_behind"]


def stint_text(stint_laps: int | None) -> str:
    return format_lap_count(max(1, int(stint_laps or 0)))


def incidents_text(count: int | None, limit: int | None) -> str:
    """"INC 4/17"; sem limite na sessao, "INC 4"."""
    base = f"{LABELS['incidents']} {int(count or 0)}"
    return f"{base}/{int(limit)}" if limit else base


def rejoin_label(status: str | None) -> str:
    return LABELS.get(f"rejoin_{status}", LABELS["rejoin_clear"])


def rejoin_gap(gap_sec: float | None) -> str:
    """Distancia do carro que chega: "2,4 s"; ninguem chegando, "--"."""
    return with_unit(format_gap(gap_sec), UNITS["seconds"]["short"])


def pit_limit(limit_kph: float | None) -> tuple[float, bool]:
    """Limite do box e se ele e suposto (overlays/pit-lane-excesso)."""
    if limit_kph is None or limit_kph <= 0:
        return PIT_LIMIT_FALLBACK_KPH, True
    return float(limit_kph), False


def pit_limit_text(limit_kph: float | None) -> str:
    """"/ 80 km/h"; suposto, "/ ~60 km/h"."""
    value, assumed = pit_limit(limit_kph)
    return f"/ {'~' if assumed else ''}{format_number(value, 0)} {LABELS['speed_unit']}"


def pit_limit_footer(limit_kph: float | None) -> str:
    """"LIMITE 80"; suposto, "LIMITE ~60 (suposto: pista não informou)"."""
    value, assumed = pit_limit(limit_kph)
    if assumed:
        return f"{LABELS['limit']} ~{format_number(value, 0)} ({LABELS['limit_assumed']})"
    return f"{LABELS['limit']} {format_number(value, 0)}"


def repair_text(kind: str, seconds: float | None) -> str:
    """"REPARO OBRIG. 12 s", "REPARO OPC. 14 s" ou "PARADA 6,4 s"."""
    if kind == "stop":
        return f"{LABELS['stop']} {with_unit(format_number(seconds, 1), UNITS['seconds']['short'])}"
    label = LABELS["repair_required"] if kind == "required" else LABELS["repair_optional"]
    return f"{label} {format_whole_seconds(seconds)}"


def margin_tone(margin_laps: float | None) -> str:
    """Cor da margem em todo overlay: verde de +0,5 v para cima, ambar de 0 a +0,5 e vermelho abaixo de 0."""
    text = format_number(margin_laps, DIGITS["laps"])
    if text == NO_DATA:
        return "neutral"
    shown = float(text.replace(",", "."))  # a cor decide pelo numero que esta escrito
    if shown >= MARGIN_OK_LAPS:
        return "ok"
    return "warn" if shown >= MARGIN_WARN_LAPS else "bad"


def margin_text(margin_laps: float | None) -> str:
    return format_laps_signed(margin_laps)


def box_fuel_text(liters: float | None) -> str:
    """O que o box vai por: "BOX: +12,0 L" ou "BOX: SEM COMBUSTÍVEL"."""
    if liters is None or liters <= 0.05:
        return LABELS["box_no_fuel"]
    return f"{LABELS['box_fuel']} {format_liters_signed(liters)}"


def range_label(limit: str | None) -> str:
    """Rotulo da autonomia: no carro em que a energia acaba antes do combustivel, ele diz isso."""
    return LABELS["range_energy"] if limit == "energy" else LABELS["range"]


def energy_text(level_pct: float | None, laps: float | None) -> str:
    """"ENERGIA 62% · 7,4 v"; sem media de gasto ainda, "ENERGIA 62%"; carro sem energia virtual, vazio."""
    if level_pct is None:
        return ""
    base = f"{LABELS['energy']} {format_percent(level_pct)}"
    return base if laps is None else f"{base} · {format_laps(laps)}"


def fuel_avg_text(avg_l: float | None) -> str:
    """Media de consumo: "2,85 L por volta"; sem media, "-- (complete uma volta)"."""
    text = format_fuel_per_lap(avg_l if avg_l and avg_l > 0 else None)
    if text == NO_DATA:
        return f"{NO_DATA} ({LABELS['no_average']})"
    return f"{text} {LABELS['per_lap']}"


def delta_footer(kind: str, delta_sec: float | None) -> str:
    """"MELHOR +0,123 s" e "ÓTIMO -0,118 s"."""
    return f"{LABELS['delta_' + kind]} {format_delta(delta_sec)}"


def gap_tone(gap_sec: float | None) -> str:
    """Cor do gap em todo overlay: neutra sem dado, ambar abaixo de 1 s, branca no resto; o lado e do sinal."""
    if gap_sec is None or gap_sec != gap_sec:
        return "neutral"
    return "warn" if abs(gap_sec) < GAP_CLOSE_SEC else "text"


def rival_side_label(side: str, gap_sec: float | None) -> str:
    """"À FRENTE" ou "ATRÁS"; a menos de 1 s entra "· PERTO", para a cor nao ser o unico sinal."""
    base = LABELS["ahead"] if side == "ahead" else LABELS["behind"]
    return f"{base} · {LABELS['close']}" if gap_tone(gap_sec) == "warn" else base


def trend_text(diff_abs_gap_sec: float | None) -> str:
    """Tendencia do gap, igual para o carro da frente e o de tras: "fecha 0,12 s" ou "abre 0,12 s"."""
    if diff_abs_gap_sec is None or abs(diff_abs_gap_sec) < TREND_MIN_SEC:
        return ""
    word = LABELS["trend_closing"] if diff_abs_gap_sec < 0 else LABELS["trend_opening"]
    return f"{word} {with_unit(format_number(abs(diff_abs_gap_sec), TREND_DIGITS), UNITS['seconds']['short'])}"


def trend_tone(side: str, diff_abs_gap_sec: float | None) -> str:
    """Verde quando e bom para o piloto: fechar no da frente, abrir do de tras; ambar no contrario."""
    if not trend_text(diff_abs_gap_sec):
        return "neutral"
    closing = (diff_abs_gap_sec or 0.0) < 0
    return "ok" if closing == (side == "ahead") else "warn"


def wear_text(wear_pct: float | None, estimated: bool = False) -> str:
    """Desgaste de uma roda: "82%", "~82%" quando e estimativa, "--" sem leitura."""
    text = format_percent(wear_pct)
    return f"~{text}" if estimated and text != NO_DATA else text


def wear_tone(wear_pct: float | None) -> str:
    """Sem leitura a cor e neutra, nunca verde."""
    if wear_pct is None or wear_pct != wear_pct:
        return "neutral"
    if wear_pct >= 65:
        return "ok"
    return "warn" if wear_pct >= 35 else "bad"


def live_tire_text(compound: str | None, temp_c: float | None) -> str:
    """Composto e temperatura da roda na pista: "Médio · 88°C" (overlays/cartao-pneus-mostra-pneu)."""
    name = TIRE_COMPOUNDS[compound]["full"] if compound in TIRE_COMPOUNDS else NO_DATA
    return f"{name} · {with_unit(format_number(temp_c, 0), '°C', '')}"


def pit_tires_text(summary: str) -> str:
    """Pneus marcados no box, em maiusculas; roda avulsa da SDK ("LF, RR") vira "DE, TD"."""
    text = summary
    for sdk, key in SDK_WHEELS.items():
        text = text.replace(sdk, TIRE_CORNERS[key]["short"])
    return text.upper() or LABELS["no"]


def tank_text(liters: float | None) -> str:
    return format_liters(liters)


def range_text(laps: float | None) -> str:
    return format_laps(laps)


def lock_hint(title: str) -> tuple[str, str]:
    """Etiqueta do overlay destravado, em duas linhas: que ele arrasta, e como travar de novo."""
    return f"⠿ {LABELS['drag']}: {title}", LABELS["how_to_lock"]


def js_tables() -> dict[str, Any]:
    return {
        "no_data": NO_DATA,
        "labels": LABELS,
        "colors": COLORS,
        "digits": DIGITS,
        "units": {key: unit["short"] for key, unit in UNITS.items()},
        "corners": {key: corner["short"] for key, corner in TIRE_CORNERS.items()},
        "compounds": {key: compound["short"] for key, compound in TIRE_COMPOUNDS.items()},
        "default_caps": sorted(game_profile(IRACING).capabilities),
        "compound_names": {key: compound["full"] for key, compound in TIRE_COMPOUNDS.items()},
        "sessions": SESSION_LABELS,
        "radar_marks": RADAR_MARKS,
        "gap_close": GAP_CLOSE_SEC,
        "margin_ok": MARGIN_OK_LAPS,
        "margin_warn": MARGIN_WARN_LAPS,
        "pit_limit_fallback": PIT_LIMIT_FALLBACK_KPH,
    }


def shared_js() -> str:
    """Espelho em JavaScript das funcoes acima, para as paginas do OBS (armadilha desenho-duplicado-em-js)."""
    return "const OV = " + json.dumps(js_tables(), ensure_ascii=False) + ";\n" + _SHARED_JS


_SHARED_JS = r"""
const ovT = (key) => OV.labels[key];
// overlays/so-mostra-o-que-o-jogo-tem: o quadro diz o que o jogo tem; quadro sem a lista e do iRacing
const ovHas = (st, cap) => (Array.isArray(st.caps) ? st.caps : OV.default_caps).includes(cap);
const ovColor = (tone) => OV.colors[tone] || OV.colors.neutral;
function ovIsNum(v) { return typeof v === 'number' && Number.isFinite(v); }
function ovNum(v, digits) {
  if (!ovIsNum(v)) return OV.no_data;
  const fixed = v.toFixed(digits || 0);
  const clean = Number(fixed) === 0 ? fixed.replace('-', '') : fixed;
  return clean.replace('.', ',');
}
function ovSigned(v, digits) {
  if (!ovIsNum(v)) return OV.no_data;
  const text = ovNum(v, digits);
  return Number(v.toFixed(digits || 0)) > 0 ? '+' + text : text;
}
function ovUnit(text, unit, glue) {
  return text === OV.no_data ? OV.no_data : text + (glue === undefined ? ' ' : glue) + unit;
}
function ovSessionLabel(raw) {
  const text = String(raw || '').trim();
  if (!text) return ovT('session');
  return OV.sessions[text.toLowerCase()] || text;
}
function ovLapProgress(lap, total) {
  if (!ovIsNum(lap)) return ovT('lap') + ' ' + OV.no_data;
  if (ovIsNum(total) && total > lap) return ovT('lap') + ' ' + Math.trunc(lap) + '/~' + Math.trunc(total);
  return ovT('lap') + ' ' + Math.trunc(lap);
}
function ovLapTime(sec) {
  if (!ovIsNum(sec) || sec <= 0) return OV.no_data;
  const mins = Math.floor(sec / 60);
  return mins + ':' + (sec - mins * 60).toFixed(3).padStart(6, '0');
}
function ovSof(sofK) { return (!sofK || String(sofK).startsWith('-')) ? OV.no_data : String(sofK).replace('.', ','); }
function ovDim(text) {
  const s = String(text);
  return (s === OV.no_data || s.endsWith(' ' + OV.no_data)) ? `<span style="color:${OV.colors.neutral}">${s}</span>` : s;
}
function ovTire(compound) { return OV.compounds[compound] || OV.compounds.D; }
function ovStandingsGap(pos, lap, gap) {
  if (pos === 1 && !(ovIsNum(gap) && gap > 0)) return OV.units.lap_number + Math.max(1, Math.trunc(lap || 1));
  return (ovIsNum(gap) && gap > 0) ? '+' + ovNum(gap, OV.digits.gap) : OV.no_data;
}
function ovRelativeGap(gap) { return ovSigned(gap, OV.digits.gap); }
function ovLapRelMark(lapRel) { return !lapRel ? '' : (lapRel > 0 ? ovT('lap_ahead') : ovT('lap_behind')); }
function ovStint(laps) { return ovUnit(ovNum(Math.max(1, Math.trunc(laps || 0)), 0), OV.units.laps); }
function ovIncidents(count, limit) {
  const base = ovT('incidents') + ' ' + Math.trunc(count || 0);
  return limit ? base + '/' + Math.trunc(limit) : base;
}
function ovRejoinLabel(status) { return OV.labels['rejoin_' + status] || ovT('rejoin_clear'); }
function ovRejoinGap(gap) { return ovUnit(ovNum(gap, OV.digits.gap), OV.units.seconds); }
function ovPitLimit(limit) {
  return (!ovIsNum(limit) || limit <= 0) ? [OV.pit_limit_fallback, true] : [limit, false];
}
function ovPitLimitText(limit) {
  const [value, assumed] = ovPitLimit(limit);
  return '/ ' + (assumed ? '~' : '') + ovNum(value, 0) + ' ' + ovT('speed_unit');
}
function ovPitLimitFooter(limit) {
  const [value, assumed] = ovPitLimit(limit);
  return assumed
    ? ovT('limit') + ' ~' + ovNum(value, 0) + ' (' + ovT('limit_assumed') + ')'
    : ovT('limit') + ' ' + ovNum(value, 0);
}
function ovRepair(kind, sec) {
  if (kind === 'stop') return ovT('stop') + ' ' + ovUnit(ovNum(sec, 1), OV.units.seconds);
  return (kind === 'required' ? ovT('repair_required') : ovT('repair_optional')) + ' ' + ovUnit(ovNum(sec, 0), OV.units.seconds);
}
function ovMarginTone(m) {
  if (!ovIsNum(m)) return 'neutral';
  const shown = Number(m.toFixed(OV.digits.laps));
  if (shown >= OV.margin_ok) return 'ok';
  return shown >= OV.margin_warn ? 'warn' : 'bad';
}
function ovMargin(m) { return ovUnit(ovSigned(m, OV.digits.laps), OV.units.laps); }
function ovBoxFuel(liters) {
  if (!ovIsNum(liters) || liters <= 0.05) return ovT('box_no_fuel');
  return ovT('box_fuel') + ' ' + ovUnit(ovSigned(liters, OV.digits.liters), OV.units.liters);
}
function ovRangeLabel(limit) { return limit === 'energy' ? ovT('range_energy') : ovT('range'); }
function ovEnergy(pct, laps) {
  if (!ovIsNum(pct)) return '';
  const base = ovT('energy') + ' ' + ovUnit(ovNum(pct, OV.digits.percent), OV.units.percent, '');
  return ovIsNum(laps) ? base + ' · ' + ovRange(laps) : base;
}
function ovFuelAvg(avg) {
  const text = ovUnit(ovNum((ovIsNum(avg) && avg > 0) ? avg : null, OV.digits.fuel_per_lap), OV.units.liters);
  return text === OV.no_data ? OV.no_data + ' (' + ovT('no_average') + ')' : text + ' ' + ovT('per_lap');
}
function ovDelta(d) { return ovUnit(ovSigned(d, OV.digits.delta), OV.units.seconds); }
function ovDeltaFooter(kind, d) { return OV.labels['delta_' + kind] + ' ' + ovDelta(d); }
function ovGapSeconds(gap) { return ovUnit(ovSigned(gap, OV.digits.gap), OV.units.seconds); }
function ovGapTone(gap) {
  if (!ovIsNum(gap)) return 'neutral';
  return Math.abs(gap) < OV.gap_close ? 'warn' : 'text';
}
function ovRivalSideLabel(side, gap) {
  const base = side === 'ahead' ? ovT('ahead') : ovT('behind');
  return ovGapTone(gap) === 'warn' ? base + ' · ' + ovT('close') : base;
}
function ovWear(pct, estimated) {
  const text = ovUnit(ovNum(pct, OV.digits.percent), OV.units.percent, '');
  return (estimated && text !== OV.no_data) ? '~' + text : text;
}
function ovWearTone(pct) {
  if (!ovIsNum(pct)) return 'neutral';
  if (pct >= 65) return 'ok';
  return pct >= 35 ? 'warn' : 'bad';
}
function ovLiveTire(compound, temp) {
  return (OV.compound_names[compound] || OV.no_data) + ' · ' + ovUnit(ovNum(temp, 0), '°C', '');
}
function ovTank(l) { return ovUnit(ovNum(l, OV.digits.liters), OV.units.liters); }
function ovRange(v) { return ovUnit(ovNum(v, OV.digits.laps), OV.units.laps); }
"""
