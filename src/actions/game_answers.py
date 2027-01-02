"""Respostas sem IA que dependem do que o jogo ativo tem: o que so ele informa, o que nele nao existe e o conselho de box.

Tudo consulta a capacidade do jogo (`src/telemetry/game.py`); no iRacing, nenhuma funcao daqui responde nada.
"""

from __future__ import annotations

import math
import re
from typing import Any

from src.actions import spoken
from src.telemetry.game import game_name
from src.telemetry.state import RaceState, TrackWetness, compute_fuel_strategy

EXTRA_LAPS = 0.8  # a mesma margem de box/combustivel-ate-o-fim
_COMPOUNDS = {"S": "macio", "M": "médio", "H": "duro", "W": "de chuva"}
_CORNERS = ("dianteira esquerda", "dianteira direita", "traseira esquerda", "traseira direita")
NO_BOX_NUMBERS = "Ainda não tenho consumo e tempo de corrida para a conta do box"

_RATING_RE = re.compile(
    r"\bi?rating\b|\bi hate\b|\bsof\b|\blicenca\b|\b(?:ganho|pontos) de ir\b"
    r"|\bqual (?:e )?(?:o )?soft\b|\bsoft (?:estimado|da sala|do split)\b"  # "soft" e como a transcricao ouve SOF
)
_INCIDENTS_RE = re.compile(r"\bincidentes?\b|\boff[- ]?tracks?\b")
_PIT_LIMIT_RE = re.compile(r"\blimite (?:de velocidade|d[oe] (?:box|pit))\b")
_FAST_REPAIR_RE = re.compile(r"\breparos? rapidos?\b|\bfast repairs?\b")
_ENERGY_RE = re.compile(r"\benergia\b")
_PENALTY_RE = re.compile(r"\bpunic(?:ao|oes)\b|\bpenalidades?\b|\bpenalizad[oa]\b|\blimites? de pista\b|\btrack limits?\b")
_WHEEL_RE = re.compile(r"\bquem (?:e que )?(?:esta|ta) (?:pilotando|dirigindo|guiando|no carro|no volante|com o carro)\b|\bao volante\b")
_FUEL_RE = re.compile(r"\bcombustivel\b|\bgasolina\b|\bautonomia\b|\bno tanque\b")
_DAMAGE_RE = re.compile(
    r"\bdanos?\b|\b(?:condicao|condicoes|estado|situacao) do carro\b|\bcomo (?:ta|esta) (?:o carro|a mecanica)\b"
    r"|\bcarro (?:ta|esta) inteiro\b"
)
_PRESSURE_RE = re.compile(r"\bpressao\b")
_TIRES_RE = re.compile(
    r"\bdesgaste (?:dos|do) pneus?\b|\bcomo (?:ta|tao|estao|esta) (?:a condicao dos |os )pneus\b|\bcondicao dos pneus\b"
    r"|\bpressao (?:dos pneus|fria)\b|\bqual (?:o )?composto\b|\b(?:qual|que) pneu (?:eu )?(?:estou|to)\b"
)
_ADVICE_RE = re.compile(
    r"\bquant[oa]s?\b.*\b(?:coloco|colocar|ponho|boto|botar|marco|marcar|abasteco|abastecer)\b"
    r"|\bpreciso (?:abastecer|parar)\b|\b(?:qual|que) pneus? (?:eu )?(?:devo |vou )?(?:uso|usar|coloco|colocar|ponho|boto|botar|marco|marcar)\b"
    r"|\bcombustivel (?:vai dar|suficiente|pra terminar|para terminar)\b|\bvai dar combustivel\b"
    r"|\bo que (?:eu )?(?:vamos|vou|iamos) fazer\b|\bplano de box\b"
)
_NEED_RE = re.compile(r"\bquant[oa]s?\b.*\bprecis(?:o|a|amos)\b")
_ON_BOARD_RE = re.compile(r"\bcombustivel\b|\bgasolina\b|\benergia\b|\blitros?\b|\btanque\b|\babastec\w*")
# Sem acento, a preposicao "da" e o verbo "da" ficam iguais: o verbo vem antes de "ate", "pra" ou "sem"
_LASTS_RE = re.compile(
    r"\b(?:da (?=ate|pra|para|pro|sem)|dar\b|cheg(?:a|o|ar|amos)\b|suficiente\b|termin(?:ar|o|a)\b)"
    r".*\b(?:(?:o|ao) (?:fim|final)\b(?! d[ao] (?:stint|volta|reta|curva|treino))|sem (?:abastecer|parar)\b)"
    r"|\b(?:da|dar) (?:pra|para) (?:terminar|acabar)\b"
)
# Assunto de pista, que so parece pergunta de box por causa do verbo
_OFF_BOX_RE = re.compile(
    r"\btempo\b|\bsegundos?\b|\bdecimos?\b|\bposic(?:ao|oes)\b|\blider\b|\bpodio\b|\brival\b|\bultrapass\w*|\bpassar\b|\bfrente\b"
    r"|\bfaltam?\b|\bganhar\b|\btirar\b|\basa\b|\bfreios?\b|\bpressao\b|\bmotor\b|\britmo\b"
)
_TIRES_LAST_RE = re.compile(r"\bpneus?\b")
_OTHER_CAR_RE = re.compile(
    r"\brival\b|\blider\b|\badversarios?\b|\b(?:carro|cara|piloto) (?:da frente|de tras|atras)\b|\bdel[ea]s?\b|\boutros? (?:carro|piloto)s?\b"
)
_LOOSE_LIMIT_RE = re.compile(r"\blimites?\b(?! d[aeo]\b)")
_LOOSE_ADVICE_RE = re.compile(r"\bestrateg\w*|\bjanela\b|\bbox\b|\bboxes\b|\bpit\b|\bparar\b|\bparada\b|\babastec\w*")
_LOOSE_TIRES_RE = re.compile(r"\bpneus?\b|\bcomposto\b|\bdesgaste\b|\bpressao\b")
# Conceito, e nao estado: "o que acontece se eu tomar punicao"
_CONCEPT_RE = re.compile(r"\bo que (?:e|acontece|significa|sao)\b|\bcomo (?:funciona|faco|eu faco|evito)\b|\bpra que serve\b")
_ASKS_MARKED_RE = re.compile(r"\b(?:marcad|programa|configura)\w*")


def _gives_advice(state: RaceState) -> bool:
    return not state.supports("pit.commands")


def box_advice(state: RaceState) -> dict[str, Any] | None:
    """box/conselho-de-box-no-lmu: o que por no carro na parada, ou None enquanto falta consumo ou tempo de corrida.

    Energia lida e ainda sem media tambem e falta de consumo: a conta so dos litros diria que chega sem ela.
    """
    laps, avg = compute_fuel_strategy(state)["race_laps_remaining_est"], state.fuel.avg_per_lap_l
    if laps is None or not avg or avg <= 0.0:
        return None
    capacity = state.fuel.max_capacity_l
    stores = [(state.fuel.level_l, avg, capacity if capacity else math.inf)]
    energy = state.energy
    if energy is not None:
        if not energy.avg_per_lap_pct:
            return None
        stores.append((energy.level_pct, energy.avg_per_lap_pct, 100.0))
    laps_now = min(level / per_lap for level, per_lap, _cap in stores)
    full_laps = min(cap / per_lap for _level, per_lap, cap in stores)
    target = min(laps + EXTRA_LAPS, full_laps)
    to_add = [max(0.0, target * per_lap - level) for level, per_lap, _cap in stores]
    return {
        "can_finish_without_pit": laps <= 0.0 or laps_now >= laps + 0.15,
        "margin_laps": round(laps_now - laps, 2),
        "fuel_to_add_l": round(to_add[0], 1),
        "energy_to_add_pct": round(to_add[1], 1) if len(to_add) > 1 else None,
        "reaches_finish_after_stop": max(full_laps, laps_now) >= laps,
        "laps_after_stop": round(max(target, laps_now), 1),
        "tires": tire_advice(state),
    }


def tire_advice(state: RaceState) -> str:
    """"chuva", "pista seca", "novos" ou "manter"."""
    from src.rules.engine import RulesEngine

    wetness = state.weather.track_wetness
    on_wets = (state.tires.compound_label or "").upper() == "W"
    if wetness >= TrackWetness.LIGHTLY_WET and not on_wets:
        return "chuva"
    if on_wets and wetness in (TrackWetness.DRY, TrackWetness.MOSTLY_DRY):
        return "pista seca"
    return "manter" if RulesEngine.estimate_stint_status(state).wear_level == "baixo" else "novos"


def box_advice_reply(state: RaceState) -> str:
    """O conselho numa frase so, deixando claro que quem marca e o piloto."""
    advice = box_advice(state)
    tires = {"chuva": "pneus de chuva", "pista seca": "pneus de pista seca", "novos": "pneus novos"}.get(tire_advice(state))
    if advice is None:
        return f"{NO_BOX_NUMBERS}{f', mas marque você {tires} no menu do box' if tires else ''}."
    if advice["can_finish_without_pit"]:
        margin = spoken.qty(max(0.0, advice["margin_laps"]), "volta", "voltas")
        extra = f"; se parar, marque você {tires} no menu do box" if tires else ""
        return f"Dá até o fim sem abastecer, com cerca de {margin} de margem{extra}."
    items = []
    if advice["fuel_to_add_l"] > 0:
        items.append(spoken.qty(math.ceil(advice["fuel_to_add_l"]), "litro", "litros"))
    if advice["energy_to_add_pct"]:
        items.append(f"{math.ceil(advice['energy_to_add_pct'])} por cento de energia virtual")
    if tires:
        items.append(tires)
    left = spoken.qty(advice["laps_after_stop"], "volta", "voltas")
    outcome = "chega ao fim" if advice["reaches_finish_after_stop"] else f"não chega ao fim, são cerca de {left}"
    if not items:
        return f"Não cabe mais nada no carro e {outcome}."
    kept = "" if tires else ", sem trocar os pneus"
    return f"Marque você no menu do box {spoken.join_and(items)}{kept}: {outcome}."


def box_plan_reply(text: str, state: RaceState) -> str:
    """O que vai ser feito no box: o que esta marcado, no jogo que informa; no outro, o conselho."""
    if not _gives_advice(state) or _ASKS_MARKED_RE.search(text):
        return spoken.pit_plan_reply(state)
    return box_advice_reply(state)


def range_reply(state: RaceState) -> str:
    """Combustivel e energia virtual, com as voltas de cada um."""
    def part(amount: str, laps: float | None) -> str:
        return amount if laps is None else f"{amount}, para {spoken.qty(laps, 'volta', 'voltas')}"

    fuel = part(spoken.qty(state.fuel.level_l, "litro", "litros") + " no tanque", state.fuel.laps_remaining)
    if state.energy is None:
        return f"Você tem {fuel}. Este carro não está informando energia virtual."
    energy = part(f"{spoken.percent(state.energy.level_pct)} de energia virtual", state.energy.laps_remaining)
    return f"Você tem {energy}, e {fuel}."


def _pending_penalties(state: RaceState) -> str:
    if state.track_limits is None:
        return "Ainda não tenho os dados de punição."
    pending = state.track_limits.pending_penalties
    return f"Você tem {spoken.qty(pending, 'punição', 'punições')} a cumprir." if pending else "Nenhuma punição a cumprir."


def penalty_reply(state: RaceState) -> str:
    limits, head = state.track_limits, _pending_penalties(state)
    if limits is None or limits.points_per_penalty is None:
        return head
    points = f"{spoken.amount(limits.points)} de {spoken.qty(limits.points_per_penalty, 'ponto', 'pontos')}"
    return f"{head} Limites de pista em {points}."


def damage_reply(state: RaceState) -> str:
    damage = state.damage
    if damage is None:
        return "Ainda não tenho os dados de dano do carro."
    found = []
    if damage.wheels_detached:
        found.append(spoken.qty(damage.wheels_detached, "roda solta", "rodas soltas"))
    if damage.flat_tires:
        found.append(spoken.qty(damage.flat_tires, "pneu furado", "pneus furados"))
    if damage.parts_detached:
        found.append("peça solta")
    worst = max(damage.dents, default=0)
    if worst:
        found.append("batida forte na lataria" if worst >= 2 else "amassado leve")
    if state.diagnostics.engine_warning_labels:
        found.append(f"alerta de {spoken.engine_warnings(state.diagnostics.engine_warning_labels)}")
    return f"Carro com {spoken.join_and(found)}." if found else "Carro sem danos."


def condition_reply(state: RaceState) -> str:
    diag = state.diagnostics
    temps = [(diag.water_temp_c, "água"), (diag.oil_temp_c, "óleo")]
    facts = [f"{name} a {value:.0f} graus" for value, name in temps if value is not None]
    facts.append(f"{spoken.qty(state.fuel.level_l, 'litro', 'litros')} no tanque")
    second = spoken.join_and(facts)
    return f"{damage_reply(state)} {second[:1].upper()}{second[1:]}."


def _worst_tire(state: RaceState) -> tuple[float, str] | None:
    corners = (state.tires.fl, state.tires.fr, state.tires.rl, state.tires.rr)
    worn = [(c.live_wear_pct, name) for c, name in zip(corners, _CORNERS) if c.live_wear_pct is not None]
    return min(worn) if worn else None


def tires_reply(state: RaceState) -> str:
    """Composto e desgaste medidos na pista; sem a leitura, o que falta e dito."""
    def kind(code: str | None) -> str:
        return _COMPOUNDS.get((code or "").upper(), "")

    front, rear = kind(state.tires.fl.compound), kind(state.tires.rl.compound)
    worst = _worst_tire(state)
    if not front or not rear:
        fitted = "Ainda não sei o composto"
    elif front == rear:
        fitted = f"Você está com pneu {front}"
    else:
        fitted = f"Você está com pneu {front} na frente e {rear} atrás"
    if worst is None:
        return f"{fitted}. Ainda não tenho o desgaste medido."
    return f"{fitted}. A roda mais gasta é a {worst[1]}, com {spoken.percent(worst[0])} de pneu."


def _wheel_reply(state: RaceState) -> str:
    if state.player_at_wheel is None:
        return "Ainda não sei quem está ao volante."
    if state.player_at_wheel:
        return "Você está ao volante."
    name = next((e.driver_name for e in state.standings if e.is_player and e.driver_name), "")
    return f"Quem está ao volante é {name}." if name else "Outro piloto da equipe está ao volante."


def own_topic(norm: str) -> bool:
    """Assunto que so o contador de dominios daqui conhece, para pergunta composta ir para a IA."""
    return any(r.search(norm) for r in (_PENALTY_RE, _WHEEL_RE, _ENERGY_RE))


def asks_fuel(norm: str) -> bool:
    return bool(_FUEL_RE.search(norm))


def _asks_if_lasts(norm: str) -> bool:
    return bool(_LASTS_RE.search(norm)) and not _TIRES_LAST_RE.search(norm)


def _asks_advice(norm: str) -> bool:
    on_board = bool(_ON_BOARD_RE.search(norm))
    if _CONCEPT_RE.search(norm) or (_OFF_BOX_RE.search(norm) and not on_board):
        return False
    return bool(_ADVICE_RE.search(norm)) or _asks_if_lasts(norm) or (on_board and bool(_NEED_RE.search(norm)))


def advice_answer(norm: str, state: RaceState) -> str | None:
    """Pergunta de box no jogo em que o engenheiro so aconselha."""
    if _gives_advice(state) and not _OTHER_CAR_RE.search(norm) and _asks_advice(norm):
        reply = box_plan_reply(norm, state)
        return f"Sem parar não chega. {reply}" if reply.startswith("Marque") and _asks_if_lasts(norm) else reply
    return None


def _missing_answer(norm: str, state: RaceState) -> str | None:
    where = f"No {game_name(state.game)}"
    if not state.supports("rating") and _RATING_RE.search(norm):
        return f"{where} não há iRating, SOF nem licença que eu possa ver. Posso falar de posição, distância e ritmo."
    if not state.supports("incidents") and _INCIDENTS_RE.search(norm):
        return f"{where} não há contagem de incidentes. {_pending_penalties(state)}"
    if not state.supports("pit.fast_repair") and _FAST_REPAIR_RE.search(norm):
        return f"{where} não existe reparo rápido. {damage_reply(state)}"
    if not state.supports("pit.speed_limit") and _PIT_LIMIT_RE.search(norm):
        return f"{where} eu não recebo o limite de velocidade do box."
    return None


def _other_car_answer(norm: str) -> str | None:
    """Pergunta sobre outro carro nao recebe o dado do piloto."""
    topics = (_PENALTY_RE, _ENERGY_RE, _FUEL_RE, _DAMAGE_RE, _LOOSE_TIRES_RE, _WHEEL_RE)
    return "Sem IA, isso eu só respondo do seu carro." if any(r.search(norm) for r in topics) else None


def answer(norm: str, state: RaceState, loose: bool = False) -> str | None:
    """ia/pergunta-por-jogo: a resposta do jogo ativo, ou None se a pergunta segue o caminho comum.

    `norm` vem sem acento e em minusculas. `loose`: sem IA, a pergunta aberta sobre o assunto tambem serve.
    """
    missing = _missing_answer(norm, state)
    if missing is not None:
        return missing
    if not loose and _CONCEPT_RE.search(norm):
        return None
    if _gives_advice(state) and _OTHER_CAR_RE.search(norm):
        return _other_car_answer(norm) if loose else None
    advice = advice_answer(norm, state)
    if advice is not None:
        return advice
    if state.supports("driver_swap") and _WHEEL_RE.search(norm):
        return _wheel_reply(state)
    if state.supports("track_limits") and (_PENALTY_RE.search(norm) or (loose and _LOOSE_LIMIT_RE.search(norm))):
        return penalty_reply(state)
    if state.supports("virtual_energy") and (_ENERGY_RE.search(norm) or (state.energy is not None and _FUEL_RE.search(norm))):
        return range_reply(state)
    if state.supports("damage") and _DAMAGE_RE.search(norm):
        return condition_reply(state)
    if state.supports("live_tires") and (_LOOSE_TIRES_RE if loose else _TIRES_RE).search(norm):
        if _PRESSURE_RE.search(norm):
            return f"No {game_name(state.game)} eu não recebo a pressão dos pneus. {tires_reply(state).split('. ')[-1]}"
        return tires_reply(state)
    if loose and _gives_advice(state) and _LOOSE_ADVICE_RE.search(norm):
        return box_plan_reply(norm, state)
    return None
