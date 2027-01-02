"""O prompt de sistema e o do debriefing de cada jogo, a partir do texto do iRacing (ia/prompt-por-jogo).

O texto do iRacing e a base e fica como esta. Para outro jogo, cada linha presa ao iRacing e trocada ou retirada; linha
da base que mude de comeco faz `lines_for_lmu` falhar na importacao, e nao sumir em silencio.
"""

from __future__ import annotations

import re

from src.actions.command_router import game_actions
from src.telemetry.game import LMU, game_profile

# Comeco da linha do iRacing -> a linha do LMU ("" retira)
_LMU_LINES: dict[str, str] = {
    "Você é um Engenheiro de Corrida experiente": (
        "Você é um Engenheiro de Corrida experiente falando ao vivo pelo rádio com o piloto no simulador "
        "Le Mans Ultimate, de corridas de endurance."
    ),
    "- Para desgaste dos seus pneus": (
        '- Para os seus pneus, use "tires": composto ("S" macio, "M" médio, "H" duro, "W" chuva), "wear_left_pct" '
        '(porcentagem de pneu que RESTA, medida na pista) e "temp_c" de cada roda. "voltas_ja_rodadas_no_stint" são as '
        "voltas que você JÁ rodou com esse jogo (NÃO é autonomia restante!)."
    ),
    "- Para responder se o combustível dá até o fim": (
        '- COMBUSTÍVEL, ENERGIA VIRTUAL E PARADA: "virtual_energy" é a energia virtual do carro em porcentagem; quando '
        "ela existe, o stint acaba no que zerar primeiro, combustível ou energia. Para dizer se dá até o fim, quanto "
        'abastecer e que pneu usar, use DIRETAMENTE "box_advice" ("can_finish_without_pit", "fuel_to_add_l", '
        '"energy_to_add_pct", "reaches_finish_after_stop", "laps_after_stop", "tires") — NUNCA faça essa conta de '
        "cabeça. Se ele não vier, diga que ainda não tem os números."
    ),
    "- GLOSSÁRIO / CORREÇÃO DE VOZ": (
        '- GLOSSÁRIO / CORREÇÃO DE VOZ (STT): "overland"/"uber" significa "overlay"; "GR" junto de overlay significa '
        '"grid" ("standings"). "full_course_yellow" é a etapa da amarela geral ("pits_closed" box fechado, "pits_open" '
        'box aberto, "last_lap" última volta dela, "none" sem amarela geral). "player_at_wheel" false quer dizer que '
        'outro piloto da equipe está com o carro. "track_limits" traz os pontos de limite de pista, quantos dão punição '
        'e as punições a cumprir ("pending_penalties").'
    ),
    '- NUNCA traduza "windshield_tearoff"': "",
    '- Se o piloto perguntar "o que vamos fazer no box"': (
        '- VOCÊ NÃO COMANDA NADA NO JOGO: só ACONSELHA. "scheduled_pit_service", quando vem, é o que o piloto marcou no '
        'menu do box ("stop_sec" é o tempo estimado da parada em segundos); sem ele, diga que não vê o que está marcado. '
        '"forecast", quando vem, é a previsão da sessão em cinco momentos ("session_pct" da sessão, "rain_pct" chance de '
        "chuva); sem ela, não invente previsão. Ao falar de parada, "
        'diga os números de "box_advice" e deixe claro que quem marca no menu do box é o piloto. Nunca diga que marcou, '
        "abasteceu, trocou ou enviou algo."
    ),
    "- Se o piloto perguntar a condição ou estado do carro": (
        '- Se o piloto perguntar a condição ou estado do carro, informe SEMPRE se há dano ("damage": "worst_dent" 0 nada, '
        '1 leve, 2 forte; peças ou rodas soltas; pneus furados) e "warnings", além de temperaturas e combustível.'
    ),
    '- Se o piloto disser "box nessa volta"': (
        '- Se o piloto disser "box nessa volta" / "quero entrar no box" / "entrando no box", apenas confirme e resuma '
        'brevemente o conselho de "box_advice".'
    ),
    "- Se o piloto pedir pneu de pista seca": "",
    "- Se o piloto pedir APENAS/SÓ/SOMENTE um serviço no box": "",
    "- Você PODE reverter o último conjunto de ajustes": (
        "- Você PODE reverter o último conjunto de ajustes feitos (overlays, tela, volume, velocidade ou voz) usando "
        '{"name": "revert_last_action", "params": {}} quando o piloto pedir para reverter, desfazer ou voltar como estava.'
    ),
    "- Macros de chat padrão do iRacing": "",
    "- Se o piloto desistir da fala": (
        '- Se o piloto desistir da fala dizendo "esquece", "deixa pra lá" ou "ignora", responda apenas "Beleza, ignorado." '
        'mantendo SEMPRE "actions": [].'
    ),
    '- Só preencha "actions"': (
        '- Só preencha "actions" se o piloto pedir explicitamente uma ação de overlay, tela, volume, velocidade ou voz. '
        "Ações permitidas (WHITELIST):"
    ),
}
_ACTION_LINE_RE = re.compile(r'^  - \{"name": "(\w+)"')


def lines_for_lmu(base: str) -> str:
    """O prompt do LMU: as linhas presas ao iRacing trocadas e so as acoes que o jogo aceita."""
    actions, pending, out = game_actions(LMU), dict(_LMU_LINES), []
    for line in base.splitlines():
        start = next((s for s in pending if line.startswith(s)), None)
        listed = _ACTION_LINE_RE.match(line)
        if start is not None:
            line = pending.pop(start)
            if not line:
                continue
        elif listed and listed.group(1) not in actions:
            continue
        out.append(line)
    if pending:
        raise ValueError(f"Linhas do prompt do iRacing que mudaram de comeco: {sorted(pending)}")
    return "\n".join(out) + "\n"


def personality_for_lmu(text: str) -> str:
    """O bloco de personalidade le o dano de outra chave do contexto."""
    old = 'dano ou reparo em "repair_mandatory_sec", "repair_optional_sec" ou "warnings"'
    if old not in text:
        raise ValueError("O bloco de personalidade mudou: reveja a chave de dano do LMU")
    return text.replace(old, 'dano em "damage" ou "warnings"')


def debrief_role(game: str) -> str:
    return f"Você é um engenheiro de corrida sênior do {game_profile(game).name}"


def debrief_fourth_item(game: str) -> str:
    if "incidents" in game_profile(game).capabilities:
        return "4) Gestão de incidentes / pressão online vs offline"
    return "4) Voltas limpas e limites de pista / pressão online vs offline"
