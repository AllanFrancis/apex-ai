"""Textos que o engenheiro fala nas respostas locais: curtos, sem sigla, com singular e genero certos."""
from __future__ import annotations

from src.audio import alerts
from src.telemetry.game import IRACING, game_profile
from src.telemetry.state import PitMenuPlan, RaceState

# Abertura da confirmacao: a chave do catalogo de falas, sorteada sem repetir a ultima.
CONFIRM_KEY = "confirm_open"
AI_OFFLINE_KEY = "ai_offline"
AI_OFFLINE_NO_BOX_KEY = "ai_offline_no_box"  # no jogo em que o engenheiro nao comanda o box

_WHEEL_NAMES = {
    "lf": "dianteiro esquerdo",
    "rf": "dianteiro direito",
    "lr": "traseiro esquerdo",
    "rr": "traseiro direito",
}
_WHEEL_GROUPS = {
    ("lf", "rf", "lr", "rr"): "quatro pneus",
    ("lf", "rf"): "pneus dianteiros",
    ("lr", "rr"): "pneus traseiros",
    ("lf", "lr"): "pneus esquerdos",
    ("rf", "rr"): "pneus direitos",
}
_ENGINE_WARNINGS = {
    "temp_agua_alta": "temperatura da água alta",
    "pressao_combustivel": "pressão de combustível baixa",
    "pressao_oleo": "pressão de óleo baixa",
    "motor_apagado": "motor apagado",
    "pit_limiter": "limitador de box ligado",
    "limitador_rpm": "motor no limite de giro",
    "temp_oleo_alta": "temperatura do óleo alta",
}
NO_FUEL_AVERAGE = "Ainda não tenho média de consumo: diga a quantidade, como 'coloca 30 litros'."
LMU_NO_BOX = (
    "No Le Mans Ultimate eu não mexo no box: marque no menu de box do jogo "
    "e, se quiser a conta, pergunte 'quanto de combustível eu preciso'."
)
LMU_ASK_DIRECT = (
    "Não entendi esse pedido de box, então não mudei nada: peça direto, "
    "como 'coloca 60 por cento de energia' ou 'troca os quatro pneus'."
)
LMU_UNDO_BY_PILOT = "O box do Le Mans Ultimate só volta com você pedindo direto: diga 'desfaz'."
LMU_NO_CHAT = (
    "No Le Mans Ultimate eu não escrevo no chat: use o chat do próprio jogo "
    "e me peça algo como 'quem está na minha frente'."
)
LMU_NO_PLAN = "No Le Mans Ultimate eu não vejo o que está marcado no box: confira no menu de box do jogo."
NOTHING_TO_UNDO = "Não tenho nada para desfazer: só volto atrás no que você me pediu, como 'coloca 30 litros'."


def nothing_to_undo(game: str) -> str:
    """O exemplo e de algo que o jogo aceita: no LMU nao ha comando de box."""
    has_box = "pit.commands" in game_profile(game).capabilities
    return NOTHING_TO_UNDO if has_box else NOTHING_TO_UNDO.replace("coloca 30 litros", "esconde o mapa")


def amount(value: float) -> str:
    """Numero para a fala: inteiro acima de 10, uma casa com virgula ate 10 (e sem ",0")."""
    number = float(value)
    if abs(number) > 10:
        return str(int(abs(number) + 0.5) * (-1 if number < 0 else 1))
    text = f"{number:.1f}"
    return text[:-2] if text.endswith(".0") else text.replace(".", ",")


def qty(value: float, singular: str, plural: str) -> str:
    """Numero com a unidade no singular so quando ele e 1 ("1 volta", "2 voltas", "1,5 voltas")."""
    text = amount(value)
    return f"{text} {singular if text == '1' else plural}"


def join_and(items: list[str]) -> str:
    """"a", "a e b", "a, b e c"."""
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    if any("," in i for i in items):  # item que ja tem virgula: "100 litros, o máximo que cabe no tanque"
        return "; ".join(items)
    return ", ".join(items[:-1]) + " e " + items[-1]


def wheels(marked: list[str] | tuple[str, ...] | set[str]) -> str:
    """Rodas por extenso: "quatro pneus", "pneus dianteiros", "pneu dianteiro direito"."""
    chosen = tuple(w for w in _WHEEL_NAMES if w in {str(m).lower() for m in marked})
    if chosen in _WHEEL_GROUPS:
        return _WHEEL_GROUPS[chosen]
    if not chosen:
        return "nenhum pneu"
    names = join_and([_WHEEL_NAMES[w] for w in chosen])
    return f"pneu {names}" if len(chosen) == 1 else f"pneus {names}"


def compound(code: object) -> str:
    """Composto sem sigla: 1, "wet" ou "W" e chuva; o resto e pista seca."""
    return "pneu de chuva" if str(code).strip().lower() in ("1", "wet", "w") else "pneu de pista seca"


def engine_warnings(labels: list[str]) -> str:
    return join_and([_ENGINE_WARNINGS.get(label, "alerta de motor") for label in labels])


def percent(value: float) -> str:
    return f"{int(round(float(value)))} por cento"


def decimal(value: float, places: int) -> str:
    """Decimal com virgula: a Edge le "1.80" como "um ponto oitenta"."""
    return f"{float(value):.{places}f}".replace(".", ",")


def pressure_reply(state: RaceState) -> str:
    tire = compound(state.tires.compound_label)
    front, rear = state.tires.fl.cold_pressure_bar, state.tires.rl.cold_pressure_bar
    if front is None or rear is None:
        return f"Você está com {tire}. Ainda não tenho a pressão fria."
    return f"Você está com {tire}, pressão fria de {decimal(front, 2)} bar na dianteira e {decimal(rear, 2)} bar na traseira."


def speech_rate_vs_normal(rate: float, normal: float) -> str:
    """Velocidade aplicada (1.33) diante da normal do app (1.18), em por cento."""
    return speech_rate(int(round((float(rate) / float(normal) - 1.0) * 100)))


def speech_rate(pct_over_normal: int) -> str:
    """Velocidade da fala em relacao a normal, sem "1.33x" nem "+33%"."""
    if pct_over_normal == 0:
        return "fala na velocidade normal"
    side = "mais rápida" if pct_over_normal > 0 else "mais lenta"
    return f"fala {abs(pct_over_normal)} por cento {side}"


def one_sentence(messages: list[str]) -> str:
    """Varios avisos numa frase so, separados por ponto e virgula."""
    unique = [m.strip().rstrip(".") for m in dict.fromkeys(messages) if m and m.strip()]
    if not unique:
        return ""
    rest = [m[:1].lower() + m[1:] for m in unique[1:]]
    text = "; ".join([unique[0][:1].upper() + unique[0][1:], *rest])
    return text if text.endswith(("!", "?")) else text + "."


def confirmation(done: list[str], rest_cleared: bool = False) -> str:
    """"Fechado: 40 litros e quatro pneus." A abertura segue o estilo e nao repete a ultima."""
    book = alerts.PHRASE_BOOK
    opener = book.pick(CONFIRM_KEY)
    book.mark(CONFIRM_KEY, opener)
    if rest_cleared:
        return f"{opener}: só {join_and(done)}, o resto do box desmarcado."
    return f"{opener}: {join_and(done)}."


def reply(done: list[str], problems: list[str], rest_cleared: bool = False) -> str:
    """No maximo duas frases: o que foi feito e, juntos, os problemas."""
    parts = [confirmation(done, rest_cleared)] if done else []
    return " ".join(p for p in (*parts, one_sentence(problems)) if p)


def request_error(done: list[str]) -> str:
    """Erro no meio de um pedido, numa frase so: o que ficou feito antes dele, ou que nada foi feito."""
    if done:
        return f"Deu erro no meio do pedido e parei: ficou só {join_and(done)}."
    return "Deu erro no pedido e não fiz nada dele."


def catalog_phrase(key: str, **fields: str) -> str:
    """Versao sorteada de uma fala do catalogo, ja marcada como dita (para texto que vira resposta)."""
    book = alerts.PHRASE_BOOK
    version = book.pick(key)
    book.mark(key, version)
    return version.format(**fields)


def ai_offline_key(game: str) -> str:
    return AI_OFFLINE_KEY if "pit.commands" in game_profile(game).capabilities else AI_OFFLINE_NO_BOX_KEY


def ai_offline(game: str = IRACING) -> str:
    """Sem IA: diz isso e o que continua funcionando, sem mandar o piloto a tela nenhuma."""
    return catalog_phrase(ai_offline_key(game))


def is_ai_offline(text: str) -> bool:
    keys = (AI_OFFLINE_KEY, AI_OFFLINE_NO_BOX_KEY)
    return any(text in alerts.phrase_versions(key, style) for key in keys for style in alerts.ENGINEER_STYLE_LABELS)


def pit_plan_items(state: RaceState) -> list[str]:
    """O que esta marcado no box, do jeito que se fala."""
    flags = int(state.pit.pit_sv_flags or 0)
    items: list[str] = []
    if flags & 0x10:
        items.append(qty(max(0.0, float(state.pit.pit_sv_fuel_l or 0.0)), "litro", "litros"))
    marked = [w for w, bit in (("lf", 0x01), ("rf", 0x02), ("lr", 0x04), ("rr", 0x08)) if flags & bit]
    if marked:
        tires = wheels(marked)
        code = state.pit.pit_sv_tire_compound
        if code is not None and int(code) >= 0:
            tires += " de chuva" if int(code) == 1 else " de pista seca"
        items.append(tires)
    if flags & 0x20:
        items.append("para-brisa")
    if flags & 0x40:
        items.append("reparo rápido")
    return items


def _pit_menu_amounts(plan: PitMenuPlan) -> list[str]:
    amounts = []
    if plan.energy_pct:
        amounts.append(f"energia virtual em {percent(plan.energy_pct)}")
    if plan.fuel_l:
        amounts.append(qty(plan.fuel_l, "litro", "litros"))
    if plan.fuel_ratio and (plan.energy_pct or plan.fuel_l):  # sem nada a abastecer, a taxa nao muda nada
        amounts.append(f"taxa de combustível {decimal(plan.fuel_ratio, 2)}")
    return amounts


def _pit_menu_tires(plan: PitMenuPlan) -> list[tuple[str, str]]:
    """(rodas por extenso, composto), uma vez por composto marcado."""
    names = {"fl": "lf", "fr": "rf", "rl": "lr", "rr": "rr"}
    by_compound: dict[str, list[str]] = {}
    for corner, compound_name in plan.tires.items():
        by_compound.setdefault(compound_name, []).append(names[corner])
    return [(wheels(marked), compound_name) for compound_name, marked in by_compound.items()]


def _pit_menu_reply(plan: PitMenuPlan) -> str:
    """box/lmu-plano-lido"""
    items = _pit_menu_amounts(plan)
    items += [f"{which} com composto {name}" for which, name in _pit_menu_tires(plan)]
    if plan.repair:
        items.append(f"reparo: {plan.repair}")
    if plan.brakes:
        items.append("troca de freios")
    if not items:
        return "Nada marcado no box agora."
    stop = f" Parada de cerca de {qty(plan.stop_sec, 'segundo', 'segundos')}." if plan.stop_sec else ""
    return f"Marcado no box: {join_and(items)}.{stop}"


def pit_menu_lines(plan: PitMenuPlan) -> list[str]:
    """O mesmo plano em linhas curtas, para os cartoes e o resumo das telas."""
    lines = []
    if plan.energy_pct:
        lines.append(f"Energia {plan.energy_pct:.0f}%")
    if plan.fuel_l:
        lines.append(f"{amount(plan.fuel_l)} L")
    if plan.fuel_ratio and lines:
        lines.append(f"Taxa {decimal(plan.fuel_ratio, 2)}")
    lines += [f"{which[0].upper()}{which[1:]}: {name}" for which, name in _pit_menu_tires(plan)]
    if plan.repair:
        lines.append(f"Reparo: {plan.repair}")
    if plan.brakes:
        lines.append("Troca de freios")
    if lines and plan.stop_sec:
        lines.append(f"Parada ~{plan.stop_sec:.0f} s")
    return lines


_FORECAST_WHEN = {0: "no começo da sessão", 25: "no primeiro quarto da sessão", 50: "na metade da sessão",
                  75: "no último quarto da sessão", 100: "no fim da sessão"}


def forecast_sentence(state: RaceState) -> str:
    """ia/lmu-previsao-do-tempo: a maior chance de chuva do que falta, ou "" sem previsao."""
    if not state.forecast:
        return ""
    done = state.session_elapsed_pct
    # O ultimo ponto que passou ainda conta: nada diz que a chuva dele ja acabou antes do proximo
    passed = [p.session_pct for p in state.forecast if done is not None and p.session_pct <= done]
    left = [p for p in state.forecast if not passed or p.session_pct >= max(passed)]
    worst = max(left, key=lambda p: p.rain_pct)
    if worst.rain_pct <= 0.0:
        return " Sem chuva na previsão até o fim da sessão."
    chance = f"previsão dá até {percent(worst.rain_pct)} de chance de chuva"
    if done is None:  # sem saber quanto da sessao ja passou, o pico pode ter ficado para tras
        return f" Na sessão inteira, a {chance}, {_FORECAST_WHEN[worst.session_pct]}."
    when = "neste trecho da sessão" if worst.session_pct <= done else _FORECAST_WHEN[worst.session_pct]
    return f" A {chance}, {when}."


def pit_plan_reply(state: RaceState) -> str:
    if state.pit_menu is not None:
        return _pit_menu_reply(state.pit_menu)
    if not state.supports("pit.plan"):
        return LMU_NO_PLAN  # "nada marcado" seria mentira: o jogo nao informa o plano
    items = pit_plan_items(state)
    return f"Marcado no box: {join_and(items)}." if items else "Nada marcado no box agora."


def incidents_reply(state: RaceState) -> str:
    """Incidentes, reparo pendente e reparos rapidos em duas frases."""
    count = qty(state.incidents.my_incident_count, "incidente", "incidentes")
    limit = f" de {state.incidents.incident_limit}" if state.incidents.incident_limit else ""
    required = state.diagnostics.pit_repair_left_sec
    optional = state.diagnostics.pit_opt_repair_left_sec
    if required > 0:
        repair = f"com reparo obrigatório de {qty(required, 'segundo', 'segundos')}"
    elif "repair" in state.active_flags:
        repair = "com bandeira de reparo obrigatório: entre no box"
    elif optional > 0:
        repair = f"com reparo opcional de {qty(optional, 'segundo', 'segundos')}"
    else:
        repair = "sem reparos pendentes"
    left = state.pit.fast_repairs_remaining
    fast = (
        "Nenhum reparo rápido disponível."
        if left == 0
        else ("Um reparo rápido disponível." if left == 1 else f"{left} reparos rápidos disponíveis.")
    )
    return f"Você está com {count}{limit}, {repair}. {fast}"


def gap_reply(state: RaceState, ask_ahead: bool, ask_behind: bool) -> str:
    """Distancia para o carro da frente e o de tras."""
    if not ask_ahead and not ask_behind:
        ask_ahead = ask_behind = True
    player = next((e for e in state.standings if e.is_player), None)
    multiclass = len({e.car_class_id for e in state.standings if e.car_class_id}) > 1
    in_class = " na classe" if multiclass else ""
    parts: list[str] = []
    ahead, behind = state.rival_ahead, state.rival_behind
    if ask_ahead:
        if ahead and ahead.gap_to_player_sec is not None:
            pos = (ahead.class_position or ahead.position) if multiclass else ahead.position
            pit = " e está nos boxes" if ahead.on_pit_road else ""
            gap = qty(abs(ahead.gap_to_player_sec), "segundo", "segundos")
            parts.append(f"Carro da frente em P{pos}{in_class} está a {gap}{pit}")
        elif player and multiclass and (player.class_position or 0) == 1:
            parts.append("Você já é o líder da sua classe")
        elif state.player_position == 1:
            parts.append("Você já está liderando a corrida")
    if ask_behind:
        if behind and behind.gap_to_player_sec is not None:
            pos = (behind.class_position or behind.position) if multiclass else behind.position
            pit = " e entrou nos boxes" if behind.on_pit_road else ""
            gap = qty(abs(behind.gap_to_player_sec), "segundo", "segundos")
            parts.append(f"carro de trás em P{pos}{in_class} a {gap}{pit}")
        elif not ask_ahead:
            parts.append("Sem carro atrás registrado agora")
    if not parts:
        return "Sem adversários próximos registrados agora."
    return ". ".join(p[:1].upper() + p[1:] for p in parts) + "."
