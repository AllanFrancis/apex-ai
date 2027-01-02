from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import math
import re
from typing import Any
import unicodedata

from src.actions.box_phrases import (
    BoxPhrase,
    asks_relative_fuel,
    drop_fuel_reports,
    drop_questions,
    ends_as_question,
    fix_spoken_numbers,
    fix_spoken_percent,
    mentions_service,
    read_box_phrase,
    read_liters,
    wheels_by_stretch,
    wheels_of,
)
from src.actions import game_answers, lmu_box, spoken
from src.actions.pit_controller import PitController
from src.telemetry.game import IRACING, game_profile
from src.telemetry.state import RaceState, compute_fuel_strategy


VALID_OVERLAY_IDS = (
    "standings",
    "relative",
    "spotter_rejoin",
    "inputs",
    "radar",
    "pit_lane",
    "delta_bar",
    "gap_rivals",
    "mini_fuel",
    "track_map",
    "apex_ai",
)
OVERLAY_LABELS = {
    # overlays/nomes-em-portugues: o nome falado e o da tabela `OVERLAY_NAMES`, em minusculas
    "standings": "classificação",
    "relative": "relativo",
    "spotter_rejoin": "spotter e retorno",
    "inputs": "overlay de pedais e volante",
    "radar": "radar de proximidade",
    "pit_lane": "barra do box",
    "delta_bar": "barra de delta",
    "gap_rivals": "overlay frente e trás",
    "mini_fuel": "mini combustível",
    "track_map": "mapa da pista",
    "apex_ai": "legenda do rádio",
    "all": "todos os overlays",
}

VALID_UI_TABS = ("pitwall", "grid", "telemetry", "overlays", "discord", "help", "settings", "credits", "allinone")
VALID_UI_SUBVIEWS = ("standings", "relative", "map")
UI_TAB_LABELS = {
    "pitwall": "Pit Wall",
    "grid": "Grid & Mapa",
    "telemetry": "Telemetria",
    "overlays": "Overlays & OBS",
    "discord": "Discord Paddock 47",
    "help": "Ajuda",
    "settings": "Configurações",
    "credits": "Créditos",
    "allinone": "Painel All-in-One",
}

ALLOWED_ACTIONS = {
    "set_fuel",
    "set_fuel_auto",
    "set_fuel_only",
    "clear_fuel",
    "change_tires",
    "set_tire_compound",
    "clear_tires",
    "tearoff_windshield",
    "clear_windshield",
    "fast_repair",
    "clear_fast_repair",
    "clear_all",
    "send_chat_macro",
    "send_chat_text",
    "set_overlay",
    "set_overlays_locked",
    "navigate_ui",
    "set_volume",
    "adjust_volume",
    "set_speech_speed",
    "adjust_speech_speed",
    "set_voice",
    "revert_last_action",
}

# ia/acoes-da-lista-permitida: o que o jogo precisa ter; as outras acoes sao do proprio app
_ACTION_NEEDS: dict[str, str] = {
    **dict.fromkeys(("send_chat_macro", "send_chat_text"), "pit.chat"),
    **dict.fromkeys(
        ("set_fuel", "set_fuel_auto", "set_fuel_only", "clear_fuel", "change_tires", "set_tire_compound", "clear_tires",
         "tearoff_windshield", "clear_windshield", "fast_repair", "clear_fast_repair", "clear_all"),
        "pit.commands",
    ),
}


def game_actions(game: str) -> set[str]:
    """As acoes de `ALLOWED_ACTIONS` que existem no jogo."""
    have = game_profile(game).capabilities
    return {name for name in ALLOWED_ACTIONS if name not in _ACTION_NEEDS or _ACTION_NEEDS[name] in have}


REVERSIBLE_ACTION_DOMAINS: dict[str, str] = {
    "set_fuel": "pit",
    "set_fuel_auto": "pit",
    "set_fuel_only": "pit",
    "clear_fuel": "pit",
    "change_tires": "pit",
    "set_tire_compound": "pit",
    "clear_tires": "pit",
    "tearoff_windshield": "pit",
    "clear_windshield": "pit",
    "fast_repair": "pit",
    "clear_fast_repair": "pit",
    "clear_all": "pit",
    "set_energy": "pit",  # so o LMU; fora de ALLOWED_ACTIONS, para a IA nunca pedir
    "lmu_unclear": "pit",  # parte do pedido que nao se entendeu: nada do box e feito
    "lmu_menu_changed": "pit_menu",  # o que mudou no menu do LMU, para o desfazer
    "set_overlay": "overlays",
    "set_overlays_locked": "overlays",
    "navigate_ui": "ui_nav",
    "set_volume": "volume",
    "adjust_volume": "volume",
    "set_speech_speed": "speech_speed",
    "adjust_speech_speed": "speech_speed",
    "set_voice": "voice",
}


@dataclass(frozen=True, slots=True)
class CommandAction:
    name: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RoutedExecution:
    handled: bool
    reply: str
    executed_descriptions: list[str] = field(default_factory=list)
    # O comando mexeu no combustivel ou limpou o box: e isto, e nao o texto, que pausa o Auto-Fuel
    pauses_auto_fuel: bool = False


def _as_bool(value: Any, default: bool) -> bool:
    """Interpreta booleanos da IA, que as vezes chegam como texto ("false" nao pode virar True)."""
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in ("true", "1", "yes", "sim", "on"):
            return True
        if norm in ("false", "0", "no", "nao", "não", "off", "null", "none", ""):
            return False
        return default
    return bool(value)


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    clean = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", clean).strip()


def _strip_inner_punct(norm: str) -> str:
    cleaned = re.sub(r"(?<!\d)[,.;:!?]+|[,.;:!?]+(?!\d)", " ", norm)
    return re.sub(r"\s+", " ", cleaned).strip()


def _fix_stt_typos(norm: str) -> str:
    """Corrige erros foneticos inequivocos do STT pt-BR sem alterar o sentido."""
    fixed = re.sub(r"\b(?:xat|chete)\b", "chat", norm)
    fixed = re.sub(r"\b(?:volumi|volum)\b", "volume", fixed)
    fixed = re.sub(r"\b(?:abastesse|abastese|ababstec\w*)\b", "abastecer", fixed)
    fixed = re.sub(r"\b(?:pitwall|pit uol)\b", "pit wall", fixed)
    fixed = re.sub(r"\b(?:discorde|discor)\b", "discord", fixed)
    fixed = re.sub(r"\b(?:gris|griche|gride)\b", "grid", fixed)
    fixed = re.sub(r"\bcom\s+mutar\b", "como ta", fixed)
    fixed = re.sub(r"\bfabir\b", "faber", fixed)
    fixed = re.sub(r"\bcadupe?\b", "cadu", fixed)
    fixed = re.sub(r"\b(?:voz|vozes)(\s+(?:para|pra|da|de)(?:\s+a)?)?\s+elena\b", r"voz\1 helena", fixed)
    fixed = re.sub(r"\bprocar\b", "trocar", fixed)
    fixed = re.sub(r"\bpaul\s+gap\b", "qual o gap", fixed)
    fixed = re.sub(r"\b(?:caudando|call\s+dano|qual\s+dando)\b", "qual dano", fixed)
    fixed = re.sub(r"\b(?:espineo|espineus|os\s+pineo|pinio)\b", "os pneus", fixed)
    fixed = re.sub(r"\b(?:nao|no)\s+e\s+racing\b", "no iracing", fixed)
    fixed = re.sub(r"\b(?:overlilicoes|overleis|overlei)\b", "overlays", fixed)
    fixed = re.sub(r"\bpetiva\b", "ativa", fixed)
    fixed = re.sub(r"\binisativa\b", "desativa", fixed)
    fixed = re.sub(r"\breparar\s+o\s+rapida\b", "reparo rapido", fixed)
    fixed = re.sub(r"\bboz\b", "box", fixed)
    fixed = re.sub(r"\b(?:voleide|volei|vole)\s+(?:(?:de|do|da)\s+)?", "overlay de ", fixed)
    fixed = re.sub(r"\b(?:optemos|pouco temos)\s+no\s+(?:box|pit)\b", "o que temos no box", fixed)
    fixed = re.sub(r"\bcome\s+a\s+posicao\b", "qual e a posicao", fixed)
    fixed = re.sub(r"\b(?:4|quatro|cola)\s+condicao\s+do\s+(?:carro|cao)\b", "qual a condicao do carro", fixed)
    fixed = re.sub(r"\bcondicao\s+do\s+cao\b", "condicao do carro", fixed)
    fixed = re.sub(r"\bcontos\s+acidente\s*s?\s*seutive\b", "quantos incidentes eu tive", fixed)
    fixed = re.sub(r"\brepair\s+o\s+rapido\b", "reparo rapido", fixed)
    fixed = re.sub(r"\bcall\s+plan\s+de\s+box\b", "qual o plano de box", fixed)
    fixed = re.sub(r"\bcomo\s+tal\s+desgaste\b", "como ta o desgaste", fixed)
    fixed = re.sub(r"\bsof(?:icais|\s+cais)\b", "qual o sof", fixed)
    # Erros foneticos reais das corridas de 29/12/2026 + variacoes PT-PT/PT-BR
    fixed = re.sub(
        r"^(?:e\s+vestir|devistei|revestes?|revertei?)(?:[\s,.;:!?]+(?:porra|caralho|merda))?[\s,.;:!?]*$",
        "reverter",
        fixed,
    )
    fixed = re.sub(r"\be\s+zaciv(a|ar)\b", r"desativ\1", fixed)
    fixed = re.sub(r"\b(?:zaciv|disativ)(a|ar)\b", r"desativ\1", fixed)
    fixed = re.sub(r"\bdesativ(a|ar)[\s,.;:!?]+(?:a[\s,.;:!?]+)?(?:todos|todo)\b", r"desativ\1 tudo", fixed)
    fixed = re.sub(r"\broca(?:[\s,.;:!?]+to[\s,.;:!?]+dos|[\s,.;:!?]+todos)\b", "troca todos", fixed)
    fixed = re.sub(r"\b(?:em[\s,.;:!?]+put[sz]?|imput[sz]?|in[\s,.;:!?]+put[sz]?)(?:[\s,.;:!?]*60[\s,.;:!?]*(?:hz|h|hertz))?\b", "inputs", fixed)
    fixed = re.sub(
        r"\bo\s+verde\s+(?:de|do|da|e)\s+(grid|grigia|grintes|relative|relativo|radar|inputs|delta|mapa)\b",
        r"overlay de \1",
        fixed,
    )
    fixed = re.sub(r"\b(?:grintes|grigia)\b", "grid", fixed)
    fixed = re.sub(r"\brelativ\b", "relative", fixed)
    fixed = re.sub(r"\b(?:alvivo|ai[\s,.;:!?]+vivo)\b", "apex ai", fixed)
    fixed = re.sub(r"\bdeota\b", "delta", fixed)
    fixed = re.sub(r"\b(?:estint|estinte|extint)\b", "stint", fixed)
    fixed = re.sub(r"\bdiante[\s,.;:!?]+direto\b", "dianteiro direito", fixed)
    fixed = re.sub(r"\bdiante[\s,.;:!?]+esquerdo\b", "dianteiro esquerdo", fixed)
    fixed = re.sub(r"\bpara\s+mulhar\b", "para molhado", fixed)
    fixed = re.sub(r"\bpaul\s+plano\b", "qual o plano", fixed)
    fixed = re.sub(r"\bvota\s+as\s+pessoas\b", "quantas pessoas", fixed)
    fixed = re.sub(r"\bboxe\b", "box", fixed)
    fixed = re.sub(r"\bdetras\b", "de tras", fixed)
    fixed = re.sub(r"\batraz\b", "atras", fixed)
    return fixed


_FILLER_ONLY_WORDS = {
    "e",
    "eh",
    "a",
    "ah",
    "ha",
    "o",
    "uh",
    "uhm",
    "hm",
    "hmm",
    "ta",
    "ne",
    "tipo",
    "entao",
    "assim",
    "ok",
    "oi",
    "ei",
    "ola",
}

_DANGLING_END_WORDS = {
    "o",
    "a",
    "os",
    "as",
    "um",
    "uma",
    "de",
    "do",
    "da",
    "dos",
    "das",
    "no",
    "na",
    "nos",
    "nas",
    "pro",
    "pra",
    "para",
    "com",
    "e",
    "ou",
    "que",
    "em",
    "sobre",
    "nessa",
    "nesta",
}


_TRUNCATED_CORRUPTED_COMMANDS = {
    "manda no chat",
    "mandar no chat",
    "escreve no chat",
    "escrever no chat",
    "digita no chat",
    "digitar no chat",
    "fala no chat",
    "falar no chat",
    "envia no chat",
    "enviar no chat",
    "avisa no chat",
    "avisar no chat",
    "fala sobre",
    "coloca",
    "colocar",
    "abastece",
    "abastecer",
    "troca",
    "trocar",
    "troca os",
    "troca as",
    "troca so",
    "box nessa",
    "desativa",
    "ativa",
    "oculta",
    "esconde",
    "abre",
    "mostra",
    "volume",
    "volume para",
    "volume em",
    "muda volume",
    "aumenta",
    "abaixa",
    "diminui",
    "apex",
    "engenheiro",
    "ei",
    "oi",
    "ola",
    "ok",
    "uh",
    "uhm",
    "hm",
    "hmm",
    "ah",
    "eh",
    "krrr",
    "a",
    "o",
    "e",
}

_MACRO_TEXT_ALIASES: dict[str, int] = {
    "entrando no box": 1,
    "entrando nos boxes": 1,
    "entrar no box": 1,
    "pitting in": 1,
    "saindo do box": 2,
    "saindo dos boxes": 2,
    "sair do box": 2,
    "pitting out": 2,
    "passa pela esquerda": 3,
    "passa esquerda": 3,
    "pass left": 3,
    "esquerda": 3,
    "passa pela direita": 4,
    "passa direita": 4,
    "pass right": 4,
    "direita": 4,
    "desculpa": 5,
    "desculpe": 5,
    "desculpas": 5,
    "foi mal": 5,
    "perdao": 5,
    "sorry": 5,
    "sory": 5,
    "obrigado": 6,
    "obrigada": 6,
    "valeu": 6,
    "thanks": 6,
    "thank you": 6,
}

_CHAT_PREFIX_STRIP_RE = re.compile(
    r"^(?:a\s+mensagem\s+|o\s+texto\s+|uma?\s+mensagem\s+|mensagem\s+|texto\s+|uma?\s+|dizendo\s+|escrito\s+|que\s+|pra\s+|para\s+|pro\s+|enviar\s+|mandar\s+)+",
    re.IGNORECASE,
)


def _strip_wake_prefix(text: str) -> str:
    return re.sub(
        r"^(?:(?:ei|oi|ola|ok)\s+)?(?:apex|engenheiro)[,\s:!?.-]*",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    ).strip()


def _sanitize_chat_text(text: str) -> str:
    cleaned = "".join(ch if ch.isprintable() and ch not in "\r\n\t" else " " for ch in (text or ""))
    cleaned = " ".join(cleaned.strip(" \"'.,;:-!?").split())
    cleaned = _CHAT_PREFIX_STRIP_RE.sub("", cleaned).strip(" \"'.,;:-!?")
    cleaned = cleaned[:80].strip()
    if not cleaned:
        return ""
    return cleaned[0].upper() + cleaned[1:]


_FACTUAL_BLOCK_MARKERS = (
    "vale a pena",
    "devo ",
    "compensa",
    "melhor momento",
    "estrateg",
    "undercut",
    "overcut",
    "estender",
    "esticar",
    "economiz",
    "poupar",
    "curva",
    "setor",
    "apex",
    "freada",
    "entrada",
    "saida",
    "historico",
    "carreira",
    "evolu",
    "melhorei",
    "por que",
    "porque",
    "como melhorar",
    "o que acha",
    "analis",
    "explica",
    "resumo",
    "como esta a corrida",
    "como ta a corrida",
    "quais overlays",
    "qual overlay",
    "quais comandos",
    "o que voce faz",
    "e se ",
    "compar",
    "diferenca",
    "ritmo",
    "mais rapido",
    "mais lento",
    "alcancar",
    "vale parar",
    "paro agora",
    "parar agora",
    "entro agora",
    "faco undercut",
)

# box/diferenca-para-o-carro: com estas, "diferenca" e pergunta de distancia e nao de comparacao
_GAP_DIFFERENCE_PHRASES = (
    "diferenca pro carro da frente",
    "diferenca para o carro da frente",
    "diferenca pro carro de tras",
    "diferenca para o carro de tras",
)
# O que pode vir junto sem mudar a pergunta: "qual e a diferenca pro carro da frente agora"
_GAP_DIFFERENCE_FILLER = frozenset(
    {"qual", "quanto", "e", "a", "o", "ta", "esta", "de", "em", "agora", "segundos", "tempo", "me", "diz", "fala"}
)


def _is_gap_difference_question(norm: str) -> bool:
    for phrase in _GAP_DIFFERENCE_PHRASES:
        if phrase in norm:
            return all(word in _GAP_DIFFERENCE_FILLER for word in norm.replace(phrase, " ").split())
    return False


_FACTUAL_ACTION_INTENT_RE = re.compile(
    r"\b("
    r"prepara|preparar|agenda|agendar|programa|programar|coloca|colocar|bota|botar|poe|por|"
    r"troca|trocar|abastece|abastecer|ativa|ativar|desativa|desativar|desmarca|desmarcar|"
    r"limpa|limpar|zera|zerar|oculta|ocultar|esconde|esconder|mostra|mostrar|abre|abrir|"
    r"manda|mandar|envia|enviar|avisa|avisar|aumenta|abaixa|diminui|muta|silencia|"
    r"reverte|reverter|reverta|desfaz|desfazer|desfaca|"
    r"deixa\s+preparad[oa]|deixa\s+marcad[oa]|deixa\s+programad[oa]"
    r")\b"
)

_CLEAR_BOX_PHRASES = (
    "limpa tudo",
    "limpar tudo",
    "desativa tudo",
    "desativar tudo",
    "desmarca tudo",
    "desmarcar tudo",
    "desmarque tudo",
    "desmarquei tudo",
    "nao fazer nada",
    "nao faca nada",
    "sem fazer nada",
    "nao faz nada",
    "sem nenhum servico",
    "sem servicos no box",
    "limpa o box",
    "limpar o box",
    "limpa box",
    "limpar box",
    "limpa todas as selecoes",
    "limpar todas as selecoes",
    "limpa as selecoes",
    "limpar as selecoes",
    "limpa selecoes",
    "limpar selecoes",
    "cancela o box",
    "cancelar box",
    "cancela pit",
    "zerar box",
)

_FUEL_TO_END_PHRASES = (
    "abastece pro fim",
    "abastece pro final",
    "abastecer pro final",
    "combustivel pro fim",
    "combustivel pro final",
    "combustivel ate o fim",
    "combustivel ate o final",
    "combustivel pra terminar",
    "combustivel para terminar",
    "combustivel pra acabar",
    "abastece ate o fim",
    "abastece pra terminar",
    "calcula combustivel",
)

# Servicos de box, na ordem em que as acoes sao enviadas, e o comando que desmarca cada um
_CLEAR_ACTION_BY_SERVICE = {
    "fuel": "clear_fuel",
    "tires": "clear_tires",
    "windshield": "clear_windshield",
    "repair": "clear_fast_repair",
}

_BOX_ACTIONS = {name for name, domain in REVERSIBLE_ACTION_DOMAINS.items() if domain == "pit"}
_CHAT_ACTIONS = {"send_chat_macro", "send_chat_text"}


def _drop_unsupported(
    actions: list[CommandAction], pit: PitController | None, executed: list[str], errors: list[str]
) -> list[CommandAction]:
    """box/lmu-recusa-com-fala: tira o que o jogo ativo nao aceita e diz isso uma vez; o resto do pedido segue."""
    for names, chat in ((_BOX_ACTIONS, False), (_CHAT_ACTIONS, True)):
        if pit is None or not any(a.name in names for a in actions):
            continue
        refusal = pit.refusal(chat=chat)
        if refusal is not None:
            actions = [a for a in actions if a.name not in names]
            executed.append(refusal)
            errors.append(refusal)
    return actions


def _change_lmu_menu(
    actions: list[CommandAction],
    editor: lmu_box.LmuBoxEditor | None,
    executed: list[str],
    errors: list[str],
    reversible: list[str],
) -> tuple[list[CommandAction], list[CommandAction]]:
    """box/lmu-altera-o-menu: faz a parte do box no menu do LMU. Devolve o que falta fazer e o que mudou, para o desfazer."""
    box = [a for a in actions if a.name in _BOX_ACTIONS]
    if editor is None or not box:
        return actions, []
    done, failed, rows = editor.apply(box)
    executed.extend(done + failed)
    errors.extend(failed)
    reversible.extend(done or (failed if rows else []))
    rest = [a for a in actions if a.name not in _BOX_ACTIONS]
    return rest, [CommandAction("lmu_menu_changed", {"rows": rows})] if rows else []


_NEG_HELPERS = r"(?:(?:quero|queria|precisa|preciso|vai|vou|pode|e\s+pra|e\s+para|era\s+pra|que|voce|me)\s+)*"

# Desfazer: frase negada ou pergunta nao desfaz nada
_REVERT_WORD = r"(?:reverter|reverte|reverta|desfazer|desfaz|desfaca|desfas|undo)\b"
_REVERT_NEGATED_RE = re.compile(r"\b(?:nao|nunca|sem)\s+" + _NEG_HELPERS + _REVERT_WORD)
_REVERT_ASKED_RE = re.compile(
    r"\b(?:da\s+(?:pra|para)|posso|podemos|consigo|conseguimos|tem\s+como|sera\s+que)\s+(?:\w+\s+){0,2}?" + _REVERT_WORD + r"[^,.;!]*\?"
    r"|\bse\s+(?:eu\s+|a\s+gente\s+)?(?:consigo|conseguimos|posso|podemos|da|tem)\s+(?:\w+\s+){0,2}?" + _REVERT_WORD
)

# Chat: verbos que pedem uma mensagem ("coloca" e de box, nao de chat)
_CHAT_VERB = (
    r"(?:manda|mandar|mande|escreve|escrever|escreva|digita|digitar|digite|fala|falar|fale|envia|enviar|envie|"
    r"avisa|avisar|avise|pede|pedir|peca|diga|diz)"
)
_CHAT_TYPO_RE = re.compile(r"\b(?:xat|chete)\b", re.IGNORECASE)
_CHAT_CLAUSE_START_RE = re.compile(r"(?:^|[,.;:!?]|\b(?:e|mas|depois|entao|ai))\s*$", re.IGNORECASE)
# A negacao que cancela e a do verbo que introduz o recado; "manda no chat que eu nao vou pedir desculpa" envia
_CHAT_FIRST_VERB_RE = re.compile(r"\b" + _CHAT_VERB + r"\b")
_CHAT_NEGATION_BEFORE_RE = re.compile(r"\b(?:nao|nunca)\s+" + _NEG_HELPERS + r"$")
_CHAT_TARGET_RAW_RE = re.compile(r"\s+(?:no|pro|para\s+o|ao)\s+chat\b", re.IGNORECASE)
_CHAT_MACRO_RE = re.compile(
    r"\bmacro\s*(?:numero\s*)?(\d{1,2})\b|\bchat\s*numero\s*(\d{1,2})\b|\bchat\s*(\d{1,2})(?:\s+(?:por\s+favor|agora|ai))?$"
)
_CHAT_TARGET_RE = re.compile(r"\b(?:no|pro|para\s+o|ao)\s+chat\b|\bmacros?\b")

# Overlays
_OVERLAY_HIDE = (
    r"(?:oculta|ocultar|oculto|ocultou|ocultaram|esconde|esconder|desativa|desativar|desativou|desativaram|desliga|desligar|"
    r"fecha|fechar|tira|tirar|remove|remover|some|sumir|desabilita|desabilitar)"
)
_OVERLAY_SHOW = (
    r"(?:ativa|ativar|ativou|ativaram|ativando|liga|ligar|ligou|ligaram|mostra|mostrar|mostrou|mostrando|exibe|exibir|"
    r"abre|abrir|coloca|colocar|habilita|habilitar|volta|voltar)"
)
_OVERLAY_LOCK = r"(?:trava|travar|fixa|fixar|bloqueia|bloquear|destrava|destravar|libera|liberar)"
_OVERLAY_HIDE_RE = re.compile(r"\b" + _OVERLAY_HIDE + r"\b")
_OVERLAY_SHOW_RE = re.compile(r"\b" + _OVERLAY_SHOW + r"\b")
_OVERLAY_NEGATED_RE = re.compile(
    r"\b(?:nao|nunca|(?:para|pare|parar|deixa|deixe)\s+de)\s+" + _NEG_HELPERS
    + r"(?:" + _OVERLAY_HIDE + "|" + _OVERLAY_SHOW + "|" + _OVERLAY_LOCK + r")\b"
)
_OVERLAY_QUESTION_RE = re.compile(
    r"^(?:(?:e|mas|entao)\s+)*(?:como|por\s+que|porque|pq|onde|qual|quais|o\s+que|sera\s+que)\b"
)
# "onde estiver o carro mostra o radar": imperativo de overlay longe da palavra de pergunta e ordem
_OVERLAY_ORDER_AFTER_QUESTION_RE = re.compile(
    r"^(?:(?:e|mas|entao)\s+)*(?:como|por\s+que|porque|pq|onde|qual|quais|o\s+que|sera\s+que)\s+(?:\w+\s+){3,}?"
    r"(?:oculta|esconde|desativa|desliga|fecha|tira|remove|desabilita|ativa|liga|mostra|exibe|abre|coloca|habilita)\b"
)
_OVERLAY_SPLIT_RE = re.compile(r"\s+e\s+(?=(?:\w+\s+){0,2}?(?:" + _OVERLAY_HIDE + "|" + _OVERLAY_SHOW + r")\b)")
_VOLUME_STEP = 15

_VOICE_INFO_PHRASES = ("trocar a voz", "trocar de voz", "mudar a voz")


def _spoken_lap_time(sec: float | None) -> str:
    if sec is None or sec <= 0:
        return "ainda não registrada"
    mins = int(sec // 60)
    rem = sec - mins * 60
    whole = int(rem)
    tenth = int(round((rem - whole) * 10))
    if tenth == 10:
        whole += 1
        tenth = 0
    if whole == 60:
        mins += 1
        whole = 0
    if mins > 0:
        return f"{mins} minuto{'s' if mins != 1 else ''} e {whole} ponto {tenth}"
    return f"{whole} ponto {tenth} segundos"


spoken_lap_time = _spoken_lap_time
# Sinais que `execute_actions` devolve em `out_signals`
SIGNAL_FUEL = "fuel"
SIGNAL_BOX_CLEARED = "box_cleared"
PAUSE_AUTO_FUEL_SIGNALS = frozenset({SIGNAL_FUEL, SIGNAL_BOX_CLEARED})
_FEMININE_OVERLAYS = frozenset({"standings", "pit_lane", "delta_bar", "apex_ai"})  # "classificação ativada", "barra do box ativada"
_EXAMPLE_FUEL = "como 'coloca 30 litros'"
_BOX_CLEARED_DESC = "box limpo"


def _kept_liters(liters: float) -> str:
    kept = math.ceil(liters)
    return f"{kept} litro mantido" if kept == 1 else f"{kept} litros mantidos"


# Nomes que a IA usa para dizer "nenhuma acao": nao sao pedido, entao nao ha o que recusar
NO_ACTION_NAMES = frozenset({"", "none", "null", "noop", "no_action", "nenhuma"})
_REFUSED_ACTION_DEFAULT = "Esse pedido eu não consigo executar daqui: peça de outro jeito, como 'coloca 30 litros'."
_REFUSED_ACTION_REPLIES = {
    "set_fuel": "Não marquei o combustível: só aceito de 0 a 150 litros, como 'coloca 30 litros'.",
    "change_tires": "Não marquei os pneus: diga quais, como 'troca os dianteiros'.",
    "set_tire_compound": "Não mudei o pneu: peça 'pneu de chuva' ou 'pneu de pista seca'.",
    "send_chat_macro": "Não enviei a macro: só existem as de 1 a 15, como 'manda a macro 3'.",
    "send_chat_text": "Não enviei o chat: diga a mensagem, como 'escreve no chat boa corrida'.",
    "set_volume": "Não mudei o volume: só vai de 0 a 100 por cento, como 'volume em 80'.",
}
_NO_HANDLER_REPLY = "Não consegui fazer um dos ajustes agora: tente de novo ou ajuste pela tela."
_CHAT_COOLDOWN_REPLY = "Acabei de mandar uma mensagem no chat: espere uns segundos e peça de novo, como 'manda a macro 3'"
# No jogo sem comando de box, o exemplo nao pode ser um pedido que ele recusa
_NO_BOX_EXAMPLE = ("como 'coloca 30 litros'", "como 'mostra o radar'")
_BAD_FUEL_REPLY = "Não marquei o combustível: não entendi a quantidade, diga algo " + _EXAMPLE_FUEL
_UNKNOWN_OVERLAY_REPLY = "Não achei esse overlay. Peça pelo nome, como 'mostra o radar' ou 'esconde o mapa'."
_NOISE_REPLY = "Não entendi pelo rádio. Repete o pedido, como 'coloca 30 litros'."


def _limited(was_limited: bool) -> dict[str, bool]:
    """Marca a acao cujo valor foi levado ao limite, para a resposta dizer o valor aplicado."""
    return {"limited": True} if was_limited else {}


def _with_example(text: str, game: str) -> str:
    return text if "pit.commands" in game_profile(game).capabilities else text.replace(*_NO_BOX_EXAMPLE)


def _refused_action_reply(name: str, game: str) -> str:
    """O que dizer da acao da IA que nao roda: falta do jogo ou pedido invalido."""
    if name in ALLOWED_ACTIONS and name not in game_actions(game):
        return spoken.LMU_NO_CHAT if _ACTION_NEEDS[name] == "pit.chat" else spoken.LMU_NO_BOX
    return _with_example(_REFUSED_ACTION_REPLIES.get(name, _REFUSED_ACTION_DEFAULT), game)


def _raw_action_name(item: Any) -> str:
    raw_name = (item.get("name") or item.get("action")) if isinstance(item, dict) else item
    return str(raw_name or "").strip().lower()


def asks_for_action(item: Any) -> bool:
    """Diz se um item de `actions` pede algo: sem nome mas com conteudo ainda e um pedido, so que ilegivel."""
    name = _raw_action_name(item)
    if name:
        return name not in NO_ACTION_NAMES
    return isinstance(item, dict) and any(item.values())


def _fuel_to_finish_outcome(liters: float, state: RaceState) -> tuple[str, bool]:
    """O que dizer do abastecimento ate o fim, e se isso difere de um "marquei ate o fim"."""
    laps, avg = compute_fuel_strategy(state)["race_laps_remaining_est"], state.fuel.avg_per_lap_l
    falls_short = bool(laps and avg) and state.fuel.level_l + liters < laps * avg
    if falls_short and liters <= 0.0:
        return "tanque já cheio, mas não chega até o fim — abastecimento desmarcado", True
    if falls_short:
        return f"{spoken.qty(math.ceil(liters), 'litro', 'litros')}, o que cabe no tanque, mas não chega até o fim", True
    if liters <= 0.0:
        return "tanque já suficiente até o fim — abastecimento desmarcado", True
    return f"{spoken.qty(math.ceil(liters), 'litro', 'litros')} até o fim", False


def _car_condition_reply(state: RaceState) -> str:
    """Estado do carro em duas frases: dano e alerta de motor; temperaturas, incidentes e tanque."""
    diag = state.diagnostics
    if diag.pit_repair_left_sec > 0:
        damage = f"Carro com reparo obrigatório de {spoken.qty(diag.pit_repair_left_sec, 'segundo', 'segundos')}"
    elif "repair" in state.active_flags:
        damage = "Carro com bandeira de reparo obrigatório"
    elif diag.pit_opt_repair_left_sec > 0:
        damage = f"Carro com reparo opcional de {spoken.qty(diag.pit_opt_repair_left_sec, 'segundo', 'segundos')}"
    else:
        damage = "Carro sem danos e sem reparos pendentes"
    if diag.engine_warning_labels:
        damage += f", com alerta de {spoken.engine_warnings(diag.engine_warning_labels)}"
    facts: list[str] = []
    if diag.water_temp_c is not None:
        facts.append(f"água a {diag.water_temp_c:.0f} graus")
    if diag.oil_temp_c is not None:
        facts.append(f"óleo a {diag.oil_temp_c:.0f} graus")
    count = spoken.qty(state.incidents.my_incident_count, "incidente", "incidentes")
    limit = f" de {state.incidents.incident_limit}" if state.incidents.incident_limit else ""
    facts.append(count + limit)
    facts.append(f"{spoken.qty(state.fuel.level_l, 'litro', 'litros')} no tanque")
    second = spoken.join_and(facts)
    return f"{damage}. {second[:1].upper()}{second[1:]}."


def join_sentences(messages: list[str]) -> str:
    """Junta avisos numa fala so: sem repetir, cada um com maiuscula e ponto final."""
    unique = [m for m in dict.fromkeys(messages) if m]
    return " ".join(m[0].upper() + m[1:] + ("" if m.endswith((".", "!", "?")) else ".") for m in unique)


class CommandRouter:
    """Parser deterministico rapido em pt-BR + validador estrito anti-alucinacao de comandos."""

    @staticmethod
    def is_corrupted_or_noise(text: str) -> bool:
        """Detecta transcricao vazia, ruido curto ou comando truncado sem argumento."""
        raw = _strip_wake_prefix(text or "")
        if not raw:
            return True
        if not re.search(r"[a-zA-Z0-9áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]", raw):
            return True
        norm = _fix_stt_typos(_normalize(raw))
        norm = re.sub(r"[^\w\s]", "", norm).strip()
        if not norm:
            return True
        if norm in _TRUNCATED_CORRUPTED_COMMANDS:
            return True
        if re.search(r"\b(?:ctrl|control)\s*z\b", norm):
            return False
        tokens = norm.split()
        if tokens and all(tok in _FILLER_ONLY_WORDS for tok in tokens):
            return True
        if 1 <= len(tokens) <= 4 and tokens[-1] in _DANGLING_END_WORDS:
            return True
        compact = norm.replace(" ", "")
        if len(compact) <= 2:
            return True
        # Sequencia de consoantes sem vogal (ex: "krrr", "pssst") ou mesma letra repetida
        if len(set(compact)) == 1 and len(compact) >= 3:
            return True
        if len(compact) >= 4 and not re.search(r"[aeiouy0-9]", compact):
            return True
        return False

    @staticmethod
    def _is_aborted_speech(norm: str) -> bool:
        return bool(
            re.search(
                r"\b(?:esquece|esqueca|deixa\s+pra\s+la|deixa\s+quieto|nada\s+nao|cancela\s+a\s+fala|ignora\s+isso|nao\s+era\s+nada)\b",
                norm,
            )
        )

    @staticmethod
    def _parse_revert_action(norm: str, spoken: str = "") -> list[CommandAction]:
        """`spoken` e a frase ainda com pontuacao: "nao, desfaz" corrige e desfaz; "nao desfaz" nao."""
        if re.match(r"^(?:como|o\s+que|pra\s+que|para\s+que|qual)\b", norm):
            return []
        if _REVERT_NEGATED_RE.search(spoken or norm) or _REVERT_ASKED_RE.search(spoken or norm):
            return []
        if re.search(r"\b(?:reverter|reverte|reverta|desfazer|desfaz|desfaca|desfas|undo)\b", norm):
            return [CommandAction("revert_last_action")]
        if re.search(r"\b(?:ctrl|control)\s*z\b", norm):
            return [CommandAction("revert_last_action")]
        if re.search(r"\bnao\s+era\s+isso\b[\s,.:;-]*\b(?:volta|cancela)\b", norm):
            return [CommandAction("revert_last_action")]
        phrases = (
            "volta como estava",
            "voltar como estava",
            "volta como tava",
            "voltar como tava",
            "volta ao que estava",
            "voltar ao que estava",
            "volta ao estado anterior",
            "voltar ao estado anterior",
            "volta pro que estava",
            "volta para o que estava",
            "volta o que estava",
            "volta o que voce fez",
            "volta o que fez",
            "voltar o que voce fez",
            "voltar o que fez",
            "cancela o que voce fez",
            "cancela o que fez",
            "cancelar o que voce fez",
            "cancelar o que fez",
            "cancela o ultimo comando",
            "cancelar o ultimo comando",
            "cancela a ultima acao",
            "cancelar a ultima acao",
            "cancela o ultimo ajuste",
            "cancelar o ultimo ajuste",
            "cancela a ultima alteracao",
            "cancelar a ultima alteracao",
            "cancela isso que voce fez",
        )
        if any(p in norm for p in phrases):
            return [CommandAction("revert_last_action")]
        return []

    @staticmethod
    def _parse_volume_actions(norm: str) -> list[CommandAction]:
        has_audio_ctx = any(w in norm for w in ("volume", "audio", "voz", "som", "engenheiro", "radio", "apex"))
        if re.search(r"\b(desmuta|desmutar|tirar do mudo|tira do mudo|reativa o som|ativa o som|volta o som|liga o audio|liga o som)\b", norm):
            return [CommandAction("set_volume", {"percent": -1})]
        if re.search(r"\b(muta|mutar|silencia|silenciar|ficar mudo|fica mudo|deixa mudo)\b", norm):
            if has_audio_ctx or norm.strip() in ("muta", "mutar", "silencia", "silenciar"):
                return [CommandAction("set_volume", {"percent": 0})]

        if "volume" in norm:
            up = bool(re.search(r"\b(?:aumenta|aumentar|aumente|sobe|subir|suba|eleva|elevar)\b", norm))
            down = bool(re.search(r"\b(?:abaixa|abaixar|abaixe|baixa|baixar|baixe|diminui|diminuir|reduz|reduzir)\b", norm))
            # "aumenta o volume em 20": soma ao volume atual, nao vira 20%
            m_rel = re.search(r"\bvolume\s+em\s+(\d{1,3})\s*(?:%|por\s*cento)?(?!\S)", norm) if up != down else None
            if m_rel:
                delta = min(100, int(m_rel.group(1)))
                return [CommandAction("adjust_volume", {"delta": delta if up else -delta})]
            m_pct = re.search(
                r"\bvolume\s+(?:para|pra|pro|em|no|na|a|de)?\s*(\d{1,3})\s*(?:%|por\s*cento)?\b",
                norm,
            )
            if not m_pct:
                m_pct = re.search(
                    r"\b(?:coloca|poe|deixa|ajusta|aumenta|abaixa|diminui|bota)\s+(?:o\s+)?volume\s+(?:para|pra|em|no|a)?\s*(\d{1,3})\s*(?:%|por\s*cento)?\b",
                    norm,
                )
            if m_pct:
                pct = max(0, min(100, int(m_pct.group(1))))
                return [CommandAction("set_volume", {"percent": pct})]
            if re.search(r"\b(?:no\s+)?maximo\b|\btalo\b", norm):
                return [CommandAction("set_volume", {"percent": 100})]
            if re.search(r"\b(?:no\s+)?minimo\b", norm):
                return [CommandAction("set_volume", {"percent": 15})]
            if re.search(r"\bmedio\b|\bmetade\b", norm):
                return [CommandAction("set_volume", {"percent": 60})]
            # Com verbo de ajuste, "alto" e "baixo" descrevem o volume de agora: quem decide e o verbo, mais abaixo
            if not (up or down):
                complaint = re.search(
                    r"\b(?:ta|esta|tava|estava|ficou)\s+(?:muito\s+|bem\s+|meio\s+|um\s+pouco\s+)?(alto|baixo)\b"
                    r"|\bmuito\s+(alto|baixo)\b|\b(alto|baixo)\s+demais\b",
                    norm,
                )
                if complaint and not re.search(r"\b(?:coloca|colocar|poe|deixa|deixar|ajusta|ajustar|bota|botar|quero)\b", norm):
                    too_loud = "alto" in complaint.groups()
                    return [CommandAction("adjust_volume", {"delta": -_VOLUME_STEP if too_loud else _VOLUME_STEP})]
                if re.search(r"\bbaixo\b", norm):
                    return [CommandAction("set_volume", {"percent": 30})]
                if re.search(r"\balto\b", norm):
                    return [CommandAction("set_volume", {"percent": 90})]

        if any(w in norm for w in ("volume", "audio", "voz", "som")) and "velocidade" not in norm:
            if re.search(r"\b(aumenta|aumentar|sobe|subir|mais alto|eleva)\b", norm):
                return [CommandAction("adjust_volume", {"delta": 15})]
            if re.search(r"\b(abaixa|abaixar|baixa|baixar|diminui|diminuir|reduz|reduzir|mais baixo)\b", norm):
                return [CommandAction("adjust_volume", {"delta": -15})]
        return []

    @staticmethod
    def _parse_speech_speed_actions(norm: str) -> list[CommandAction]:
        has_voice_ctx = bool(
            re.search(r"\b(fala|falar|voz|velocidade|engenheiro|apex|audio|ritmo da fala)\b", norm)
        )
        m_num = re.search(
            r"\bvelocidade\s+(?:da\s+(?:fala|voz)|do\s+(?:engenheiro|apex))?\s*(?:para|pra|pro|em|no|a|de)?\s*(\d{2,3}\s*%|\d(?:[.,]\d{1,2})?\b)",
            norm,
        )
        if m_num and has_voice_ctx:
            raw_val = m_num.group(1).replace(" ", "").replace(",", ".")
            if raw_val.endswith("%"):
                spd = max(0.75, min(1.65, float(raw_val[:-1]) / 100.0))
            else:
                spd = max(0.75, min(1.65, float(raw_val)))
            return [CommandAction("set_speech_speed", {"speed": round(spd, 2)})]
        if has_voice_ctx and re.search(r"\bvelocidade\s+(?:normal|padrao)\b", norm):
            return [CommandAction("set_speech_speed", {"speed": 1.18})]
        if re.search(
            r"\b(?:fala|falar|responde|responder)\s+(?:um\s+pouco\s+|bem\s+)?mais\s+rapido\b"
            r"|\b(?:aumenta|aumentar|sobe|subir|acelera|acelerar)\s+(?:a\s+)?velocidade\s+(?:da\s+(?:fala|voz)|de\s+fala)\b"
            r"|\b(?:acelera|acelerar)\s+(?:a\s+)?(?:fala|voz)\b",
            norm,
        ):
            return [CommandAction("adjust_speech_speed", {"delta": 0.15})]
        if re.search(
            r"\b(?:fala|falar|responde|responder)\s+(?:um\s+pouco\s+|bem\s+)?mais\s+(?:devagar|lento|lenta|calmo|calma)\b"
            r"|\b(?:diminui|diminuir|abaixa|abaixar|reduz|reduzir|desacelera|desacelerar)\s+(?:a\s+)?velocidade\s+(?:da\s+(?:fala|voz)|de\s+fala)\b"
            r"|\b(?:desacelera|desacelerar)\s+(?:a\s+)?(?:fala|voz)\b",
            norm,
        ):
            return [CommandAction("adjust_speech_speed", {"delta": -0.15})]
        return []

    @staticmethod
    def _parse_voice_switch_actions(norm: str) -> list[CommandAction]:
        if any(q in norm for q in ("como trocar", "como mudar", "quais vozes", "que vozes", "quantas vozes", "lista de vozes", "outras vozes")):
            return []
        has_switch_verb = bool(
            re.search(
                r"\b(troca|trocar|muda|mudar|altera|alterar|coloca|colocar|bota|botar|usa|usar|ativa|ativar|volta|voltar|escolhe|escolher|poe|por|quero|queria)\b",
                norm,
            )
        )
        if not has_switch_verb:
            return []
        voice_names = ("faber", "cadu", "jeff", "edresson", "helena", "antonio", "francisca", "duarte", "raquel")
        has_voice_word = bool(re.search(r"\b(voz|vozes)\b", norm))
        for vname in voice_names:
            if re.search(rf"\b{vname}\b", norm) and has_voice_word:
                return [CommandAction("set_voice", {"voice": vname})]
        if re.search(r"\bvoz\s+(?:feminina|de\s+mulher)\b", norm):
            return [CommandAction("set_voice", {"voice": "feminina"})]
        if re.search(r"\bvoz\s+(?:masculina|de\s+homem)\b", norm):
            return [CommandAction("set_voice", {"voice": "masculina"})]
        return []

    @staticmethod
    def _parse_ui_navigation_actions(norm: str) -> list[CommandAction]:
        has_overlay_word = bool(re.search(r"\b(overlay|overlays|overland|overlands|uber|ubers)\b", norm))
        has_nav_verb = bool(
            re.search(
                r"\b(abre|abrir|mostra|mostrar|exibe|exibir|vai|va|ir|volta|voltar|muda|mudar|troca|trocar|carrega|carregar|coloca|colocar|poe|por|quero ver|queria ver|ver|ve|acessa|acessar)\b",
                norm,
            )
        )
        if not has_nav_verb:
            return []

        has_app_marker = bool(
            re.search(
                r"\b(no programa|no app|no painel|na tela|tela de|tela do|tela da|aba de|aba do|aba da|aba |ir para|vai para|vai pro|muda para|muda pro|mudar para|volta para|volta pro|voltar para|voltar pro|troca para|muda a tela|queria ver|quero ver)\b",
                norm,
            )
        )

        # Tela de Overlays/OBS dentro do app (evita confundir com ligar/desligar overlay no Monitor 1)
        if any(
            p in norm
            for p in (
                "tela de overlay",
                "tela dos overlay",
                "aba de overlay",
                "aba overlay",
                "overlays no programa",
                "tela do obs",
                "aba do obs",
                "configurar obs",
                "abre o obs",
                "abrir obs",
            )
        ):
            return [CommandAction("navigate_ui", {"tab": "overlays"})]

        # Evita interceptar comandos de ligar/ocultar overlay no Monitor 1
        if has_overlay_word:
            return []

        # Telas exclusivas do app
        if any(p in norm for p in ("pit wall", "tela principal", "tela inicial", "painel principal", "radio do engenheiro")):
            return [CommandAction("navigate_ui", {"tab": "pitwall"})]
        if re.search(r"\binicio\b", norm) and has_app_marker:
            return [CommandAction("navigate_ui", {"tab": "pitwall"})]
        if any(p in norm for p in ("telemetria", "minhas corridas", "historico de corridas", "debriefing", "tela de curvas")):
            return [CommandAction("navigate_ui", {"tab": "telemetry"})]
        if any(p in norm for p in ("discord", "paddock", "comunidade")):
            return [CommandAction("navigate_ui", {"tab": "discord"})]
        if any(p in norm for p in ("configuracoes", "configuracao", "configs", "ajustes")):
            return [CommandAction("navigate_ui", {"tab": "settings"})]
        if re.search(
            r"\b(?:abre|abrir|mostra|mostrar|exibe|exibir|vai|va|ir|volta|voltar|muda|mudar|ver|ve|acessa|acessar)\s+"
            r"(?:(?:a|o|as|os|para|pra|pro|na|no|tela|aba|pagina|de|da|do)\s+)*(?:ajuda|manual|tutorial)\b",
            norm,
        ) and not any(w in norm for w in ("como", "o que")):
            return [CommandAction("navigate_ui", {"tab": "help"})]
        if any(p in norm for p in ("creditos", "credito", "agradecimentos", "contribuidores")):
            return [CommandAction("navigate_ui", {"tab": "credits"})]
        if any(p in norm for p in ("all in one", "all-in-one", "allinone", "painel superior", "tela superior", "dashboard superior")):
            return [CommandAction("navigate_ui", {"tab": "allinone"})]

        # Telas compartilhadas com overlays (exigem marcador de app/programa para preservar testes de overlay)
        if has_app_marker:
            if "mapa" in norm and not re.search(r"\bmapa\s+(?:de|do)\s+(?:motor|combustivel|mistura|potencia|torque|freio)\b", norm):
                if "pit wall" in norm:
                    return [CommandAction("navigate_ui", {"tab": "pitwall", "sub_view": "map"})]
                return [CommandAction("navigate_ui", {"tab": "grid"})]
            if any(w in norm for w in ("relative", "relativo")):
                return [CommandAction("navigate_ui", {"tab": "grid", "sub_view": "relative"})]
            if any(w in norm for w in ("grid", "standing", "standings", "classificacao")):
                return [CommandAction("navigate_ui", {"tab": "grid", "sub_view": "standings"})]

        return []

    @staticmethod
    def _parse_chat_action(norm: str, raw_text: str) -> CommandAction | None:
        cleaned_raw = _CHAT_TYPO_RE.sub("chat", _strip_wake_prefix(raw_text))
        # Frase negada nao envia; a virgula de "nao, manda ..." e correcao e continua valendo
        chat_spoken = _normalize(cleaned_raw)
        first_verb = _CHAT_FIRST_VERB_RE.search(chat_spoken)
        if first_verb and _CHAT_NEGATION_BEFORE_RE.search(chat_spoken[: first_verb.start()]):
            return None
        # "chat 3" e macro; "manda no chat 2 voltas pro box" e texto
        m_chat = _CHAT_MACRO_RE.search(norm)
        if m_chat:
            macro_id = int(next(g for g in m_chat.groups() if g))
            if 1 <= macro_id <= 15:
                return CommandAction("send_chat_macro", {"macro_index": macro_id})

        if not any(p in norm for p in ("avisa", "avisar", "manda no chat", "mandar no chat", "fala no chat", "falar no chat", "escreve no chat", "escrever no chat", "digita no chat", "envia no chat", "enviar no chat", "no chat", "chat")):
            return None

        if any(p in norm for p in ("entrando no box", "entrando nos boxes", "entrar no box", "entrar nos boxes")):
            return CommandAction("send_chat_macro", {"macro_index": 1})
        if any(p in norm for p in ("saindo do box", "saindo dos boxes", "sair do box")):
            return CommandAction("send_chat_macro", {"macro_index": 2})

        # Extracao de mensagem livre: "<verbo> <msg> no chat" ou "<verbo> no chat <msg>"
        extracted = CommandRouter._chat_message_span(cleaned_raw)[2]

        if extracted:
            if re.search(
                r"\b(?:em\s+(?:ingles|espanhol|alemao|frances|italiano)|traduz\w*|em\s+english)\b",
                norm,
            ):
                return None
            candidate = _sanitize_chat_text(extracted)
            cand_norm = _normalize(candidate)
            if cand_norm in _MACRO_TEXT_ALIASES:
                return CommandAction("send_chat_macro", {"macro_index": _MACRO_TEXT_ALIASES[cand_norm]})
            if len(cand_norm) >= 2:
                return CommandAction("send_chat_text", {"text": candidate})
            return None

        # Macros diretas oficiais do iRacing (#3 Pass Left, #4 Pass Right, #5 Sorry!, #6 Thanks!).
        # So com "no chat" ou "macro": "me avisa quando tiver carro na direita" pede aviso ao piloto, nao ao chat.
        if not _CHAT_TARGET_RE.search(norm):
            return None
        if "esquerda" in norm or "pass left" in norm:
            return CommandAction("send_chat_macro", {"macro_index": 3})
        if "direita" in norm or "pass right" in norm:
            return CommandAction("send_chat_macro", {"macro_index": 4})
        if any(w in norm for w in ("desculp", "sorry", "sory", "foi mal", "perdao")):
            return CommandAction("send_chat_macro", {"macro_index": 5})
        if any(w in norm for w in ("obrigad", "thanks", "thank you", "valeu")):
            return CommandAction("send_chat_macro", {"macro_index": 6})
        return None

    @staticmethod
    def _without_chat_message(text: str) -> str:
        """A frase sem o recado do chat: "avisa no chat que vou colocar 30 litros" nao marca 30 litros."""
        text = _CHAT_TYPO_RE.sub("chat", text)
        start, end, _ = CommandRouter._chat_message_span(text)
        return text[:start] + " " + text[end:]

    @staticmethod
    def _chat_message_span(text: str) -> tuple[int, int, str]:
        """Onde esta o pedido de chat (do verbo que introduz o recado ate o fim dele) e o recado.

        O verbo e o ultimo antes de "no chat": em "pede pra trocar os pneus e manda desculpa no chat" o recado
        e "desculpa", e o que vem antes de "manda" continua sendo ordem de box.
        """
        target = _CHAT_TARGET_RAW_RE.search(text)
        verbs = list(re.finditer(r"\b" + _CHAT_VERB + r"\b", text[: target.start()], re.IGNORECASE)) if target else []
        if not verbs:
            return len(text), len(text), ""
        # Verbo no meio do recado ("manda fala comigo no chat") nao abre outro pedido: so o que comeca um trecho
        openers = [v for v in verbs if _CHAT_CLAUSE_START_RE.search(text[: v.start()])]
        verb = openers[-1] if openers else verbs[0]
        between = text[verb.end() : target.start()].strip()
        if between:
            return verb.start(), target.end(), between  # "manda desculpa no chat"
        after = re.sub(r"^\s*[:,-]", "", text[target.end() :]).strip()
        return verb.start(), len(text), after  # "avisa no chat que vou parar"

    @staticmethod
    def _clear_tires_action(phrase: BoxPhrase) -> CommandAction:
        """ "tira os pneus dianteiros" desmarca so esse eixo; sem eixo, desmarca os quatro."""
        only = wheels_of(phrase.unmarked_axles) if phrase.unmarked_axles else []
        return CommandAction("clear_tires", {"only": only} if 0 < len(only) < 4 else {})

    @staticmethod
    def _wants_clear_box(norm: str) -> bool:
        if "overlay" in norm or re.search(
            r"\bnao\s+(?:(?:quero|precisa|preciso|vai|vou|e|pra|para|pode)\s+)*(?:limp|desativ|desmar|cancel|zer)", norm
        ):
            return False
        return any(p in norm for p in _CLEAR_BOX_PHRASES)

    @staticmethod
    def _parse_box_actions(text: str) -> tuple[list[CommandAction], bool]:
        """Servicos de box da frase, sem as perguntas e com recusa e exclusividade resolvidas.

        O segundo valor diz se a frase mandou limpar tudo: nesse caso o resto dela e ignorado.
        """
        spoken = fix_spoken_numbers(_fix_stt_typos(_normalize(_strip_wake_prefix(text))))
        asked_orders = drop_questions(spoken)
        orders = drop_fuel_reports(asked_orders)
        phrase = read_box_phrase(orders)
        phrase.reported_fuel = orders != asked_orders
        orders_norm = _strip_inner_punct(orders)
        # A virgula de "nao, limpa tudo" separa a correcao da ordem
        clear_box = CommandRouter._wants_clear_box(_strip_inner_punct(re.sub(r"\bnao\s*[,.;:!?]+", " ", orders)))

        exclusive = CommandRouter._is_exclusive_box_phrase(phrase.asked_or_held, orders_norm)
        asked = CommandRouter._parse_asked_services(phrase.asked, phrase, exclusive or clear_box)
        if clear_box or (exclusive and asked):
            kept = (phrase.kept | phrase.held_services) - asked.keys()
            if not kept:
                clear = CommandAction("clear_all", {"requested": True} if clear_box else {})
                return [clear, *(a for acts in asked.values() for a in acts)], clear_box
            # Com ressalva, desmarca um a um: a SDK nao tem "limpa tudo menos"
            for service in _CLEAR_ACTION_BY_SERVICE:
                if service not in kept and service not in asked:
                    asked[service] = [CommandAction(_CLEAR_ACTION_BY_SERVICE[service])]
        else:
            asked = CommandRouter._parse_asked_services(phrase.asked_or_held, phrase, exclusive)
            if exclusive and asked:
                return [CommandAction("clear_all"), *(a for acts in asked.values() for a in acts)], False
            for service in phrase.refused - asked.keys():
                clear = CommandAction(_CLEAR_ACTION_BY_SERVICE[service])
                asked[service] = [CommandRouter._clear_tires_action(phrase) if service == "tires" else clear]
        return [a for service in _CLEAR_ACTION_BY_SERVICE for a in asked.get(service, [])], clear_box

    @staticmethod
    def _is_exclusive_box_phrase(asked: str, orders_norm: str) -> bool:
        if re.search(r"\b(?:apenas|somente|unicamente|nada mais|sem mais nada)\b", orders_norm):
            return True
        # Cuidado para nao confundir "troca so os dianteiros" (exclusividade de eixo) com limpar combustivel!
        if re.search(
            r"\bso\s+(?:[oa]s?\s+)?(?:dois\s+)?(?:pneus?\s+)?(?:dianteir|traseir|esquerd|direit|da frente|de tras)", asked
        ):
            return False
        return bool(
            re.search(
                r"\bso\s+(?:[oa]s?\s+)?(?:abastec|coloc|poe|por|bot|adicion|prepar|combustivel|gasolina|fuel|"
                r"\d+(?:[.,]\d+)?\s*(?:l|lt|litro|litros)?\b|troc|limp|(?:quatro\s+)?pneu|para-?\s?brisa|vidro|reparo|fast repair)",
                asked,
            )
        )

    @staticmethod
    def _parse_asked_services(asked: str, phrase: BoxPhrase, exclusive: bool) -> dict[str, list[CommandAction]]:
        """Acoes de marcar, por servico, no trecho que o piloto realmente pediu."""
        services: dict[str, list[CommandAction]] = {}
        liters = read_liters(asked, about_fuel="fuel" in phrase.refused or phrase.reported_fuel)
        if any(p in asked for p in _FUEL_TO_END_PHRASES):
            services["fuel"] = [CommandAction("set_fuel_auto")]
        elif liters is not None:
            services["fuel"] = [CommandAction("set_fuel", {"liters": liters})]
        elif exclusive and re.search(r"\b(?:abastec\w*|reabastec\w*|combustivel|gasolina|fuel)\b", asked):
            services["fuel"] = [CommandAction("set_fuel_only")]
        tires = CommandRouter._parse_tire_actions(asked, phrase)
        if tires:
            services["tires"] = tires
        if any(p in asked for p in ("para-brisa", "parabrisa", "para brisa", "vidro", "tearoff")):
            services["windshield"] = [CommandAction("tearoff_windshield")]
        if any(p in asked for p in ("fast repair", "reparo rapido", "conserto rapido", "conserta o carro")):
            services["repair"] = [CommandAction("fast_repair")]
        return services

    @staticmethod
    def _parse_tire_actions(asked: str, phrase: BoxPhrase) -> list[CommandAction]:
        actions: list[CommandAction] = []
        wants_tires = phrase.wants_tires
        # Selecao de composto de pneu (Dry/Slick vs Wet/Chuva) para o box
        wants_pit_tire_intent = wants_tires or any(
            w in asked
            for w in ("box", "pit", "coloca", "colocar", "troca", "trocar", "usar", "use", "bota", "botar", "poe", "por", "muda", "mudar", "seleciona", "selecionar", "marca", "marcar")
        )
        compound_selected: str | None = None
        # "nao coloca pneu de chuva, coloca de pista seca"
        m_compound = re.search(r"\b(?:coloc\w+|poe|bota|botar|usa|usar)\s+(?:[oa]s?\s+)?de\s+(chuva|molhado|pista\s+seca|seco)\b", asked)
        # "troca os slicks por pneu de chuva"
        m_compound = m_compound or re.search(
            r"\b(?:por|pelos?)\s+(?:pneus?\s+)?(?:de\s+)?(chuva|molhado|pista\s+seca|seco|slicks?)\b", asked
        )
        if m_compound:
            compound_selected = "wet" if m_compound.group(1) in ("chuva", "molhado") else "dry"
        elif wants_pit_tire_intent and any(
            p in asked
            for p in (
                "pneu de pista seca",
                "pneus de pista seca",
                "pneu pista seca",
                "pneus pista seca",
                "pneu seco",
                "pneus secos",
                "composto seco",
                "para seco",
                "pra seco",
                "para pista seca",
                "pra pista seca",
                "slick",
                "slicks",
                "composto dry",
                "pneu dry",
                "pneus dry",
            )
        ):
            compound_selected = "dry"
        elif wants_pit_tire_intent and any(
            p in asked
            for p in (
                "pneu de chuva",
                "pneus de chuva",
                "pneu chuva",
                "pneus chuva",
                "composto chuva",
                "composto de chuva",
                "composto wet",
                "pneu wet",
                "pneus wet",
                "composto molhado",
                "composto de molhado",
                "pneu molhado",
                "pneus molhados",
                "para molhado",
                "pra molhado",
                "pista molhada",
                "para molhada",
                "pra molhada",
            )
        ):
            compound_selected = "wet"

        has_front_kw = any(w in asked for w in ("dianteiro", "dianteira", "frente"))
        has_rear_kw = any(w in asked for w in ("traseiro", "traseira", "atras", "tras"))
        has_left_kw = "esquerd" in asked
        has_right_kw = "direit" in asked
        has_tire_word = bool(re.search(r"\b(?:pneu|pneus)\b", asked))
        # Eixo ou lado recusado: "troca os pneus, menos os dianteiros" troca so os traseiros
        names_all = any(p in asked for p in ("quatro pneus", "4 pneus", "todos os pneus"))
        refused_axles = phrase.excepted_axles or (set() if names_all else phrase.refused_axles)
        if has_tire_word and len(refused_axles) == 2 and not (has_front_kw or has_rear_kw or has_left_kw or has_right_kw):
            # "os quatro pneus menos o dianteiro esquerdo"
            wheels = {"lf": {"front", "left"}, "rf": {"front", "right"}, "lr": {"rear", "left"}, "rr": {"rear", "right"}}
            return [CommandAction("change_tires", {w: sides != refused_axles for w, sides in wheels.items()})]
        if len(refused_axles) == 1 and not (has_front_kw or has_rear_kw or has_left_kw or has_right_kw):
            refused = next(iter(refused_axles))
            has_front_kw, has_rear_kw = refused == "rear", refused == "front"
            has_left_kw, has_right_kw = refused == "right", refused == "left"

        stretched = wheels_by_stretch(asked) if (has_front_kw or has_rear_kw) and (has_left_kw or has_right_kw) else None
        if compound_selected is not None:
            actions.append(CommandAction("set_tire_compound", {"compound": compound_selected}))
            actions.append(CommandAction("change_tires", {"lf": True, "rf": True, "lr": True, "rr": True}))
        elif stretched and has_tire_word and wants_pit_tire_intent and not phrase.refused_axles and not phrase.excepted_axles:
            actions.append(CommandAction("change_tires", {w: w in stretched for w in ("lf", "rf", "lr", "rr")}))
        elif has_tire_word and (has_front_kw or has_rear_kw) and (has_left_kw or has_right_kw) and wants_pit_tire_intent:
            actions.append(
                CommandAction(
                    "change_tires",
                    {
                        "lf": bool(has_front_kw and has_left_kw),
                        "rf": bool(has_front_kw and has_right_kw),
                        "lr": bool(has_rear_kw and has_left_kw),
                        "rr": bool(has_rear_kw and has_right_kw),
                    },
                )
            )
        elif (wants_tires and has_tire_word) or any(p in asked for p in ("quatro pneus", "4 pneus", "todos os pneus", "pneus novos")):
            if has_front_kw and not has_rear_kw:
                actions.append(CommandAction("change_tires", {"lf": True, "rf": True, "lr": False, "rr": False}))
            elif has_rear_kw and not has_front_kw:
                actions.append(CommandAction("change_tires", {"lf": False, "rf": False, "lr": True, "rr": True}))
            elif has_left_kw and not has_right_kw:
                actions.append(CommandAction("change_tires", {"lf": True, "rf": False, "lr": True, "rr": False}))
            elif has_right_kw and not has_left_kw:
                actions.append(CommandAction("change_tires", {"lf": False, "rf": True, "lr": False, "rr": True}))
            else:
                actions.append(CommandAction("change_tires", {"lf": True, "rf": True, "lr": True, "rr": True}))
        elif any(p in asked for p in ("pneus dianteiros", "so dianteiros", "so os dianteiros", "pneus da frente")):
            actions.append(CommandAction("change_tires", {"lf": True, "rf": True, "lr": False, "rr": False}))
        elif any(p in asked for p in ("pneus traseiros", "so traseiros", "so os traseiros", "pneus de tras")):
            actions.append(CommandAction("change_tires", {"lf": False, "rf": False, "lr": True, "rr": True}))
        elif any(p in asked for p in ("lado esquerdo", "pneus esquerdos")):
            actions.append(CommandAction("change_tires", {"lf": True, "rf": False, "lr": True, "rr": False}))
        elif any(p in asked for p in ("lado direito", "pneus direitos")):
            actions.append(CommandAction("change_tires", {"lf": False, "rf": True, "lr": False, "rr": True}))
        return actions

    @staticmethod
    def parse_local_actions(text: str) -> list[CommandAction]:
        """Extrai acoes oficiais de pit/chat/tela/volume de uma frase em portugues sem usar IA."""
        if CommandRouter.is_corrupted_or_noise(text):
            return []
        spoken = _fix_stt_typos(_normalize(_strip_wake_prefix(text)))  # ainda com pontuacao
        norm = _strip_inner_punct(spoken)
        if CommandRouter._is_aborted_speech(norm):
            return []
        actions: list[CommandAction] = []

        if any(
            q in norm
            for q in (
                "o que vamos fazer",
                "o que iamos fazer",
                "o que esta programado",
                "o que ta programado",
                "o que esta marcado",
                "o que ta marcado",
                "o que tem marcado",
                "o que tem programado",
                "qual a programacao",
                "quais servicos",
                "o que vou fazer no box",
                "qual o plano de box",
                "plano de box",
                "qual a configuracao do box",
                "configuracao do box",
                "configuracao do pit",
            )
        ):
            return []

        revert_acts = CommandRouter._parse_revert_action(norm, spoken)
        if revert_acts:
            return revert_acts

        box_text = CommandRouter._without_chat_message(text)
        # Pedido relativo de combustivel: nada da frase e feito aqui, ela vai inteira para a IA
        if asks_relative_fuel(drop_questions(_fix_stt_typos(_normalize(_strip_wake_prefix(box_text))))):
            return []
        box_actions, cleared_box = CommandRouter._parse_box_actions(box_text)
        if cleared_box:
            return box_actions
        actions.extend(box_actions)

        chat_act = CommandRouter._parse_chat_action(norm, text)
        if chat_act is not None:
            actions.append(chat_act)

        has_pit_service_action = any(
            a.name
            not in (
                "send_chat_macro",
                "send_chat_text",
                "set_overlay",
                "set_overlays_locked",
                "navigate_ui",
                "set_volume",
                "adjust_volume",
                "set_speech_speed",
                "adjust_speech_speed",
                "set_voice",
            )
            for a in actions
        )
        # Volume, velocidade da fala e troca de voz da IA
        vol_actions = CommandRouter._parse_volume_actions(norm)
        actions.extend(vol_actions)
        speed_actions = CommandRouter._parse_speech_speed_actions(norm)
        actions.extend(speed_actions)
        voice_actions = CommandRouter._parse_voice_switch_actions(norm)
        actions.extend(voice_actions)

        # Navegacao de telas no programa Apex AI vs controle de overlays no Monitor 1
        has_overlay_word = bool(re.search(r"\b(overlay|overlays|overland|overlands|uber|ubers)\b", norm))
        nav_actions = CommandRouter._parse_ui_navigation_actions(norm)
        if nav_actions:
            actions.extend(nav_actions)
        elif not voice_actions and (not has_pit_service_action or has_overlay_word):
            # A virgula de "nao, tira o radar" e correcao: so o "nao" colado ao verbo nega
            corrected = _strip_inner_punct(re.sub(r"\bnao\s*[,.;:!?]+", " ", spoken))
            actions.extend(CommandRouter._parse_overlay_actions(corrected, question=ends_as_question(spoken)))
        elif not voice_actions:
            # "tira o radar e troca os pneus": o overlay sai so dos trechos que nao citam servico de box
            clauses = re.split(r"[,.;:!?]+(?!\d)|\s+e\s+", re.sub(r"\bnao\s*[,.;:!?]+", " ", spoken))
            rest = " ".join(c for c in clauses if not mentions_service(c))
            actions.extend(CommandRouter._parse_overlay_actions(_strip_inner_punct(rest), question=ends_as_question(spoken)))

        return actions

    @staticmethod
    def _parse_lmu_actions(text: str) -> list[CommandAction]:
        """box/lmu-altera-o-menu: o mesmo interpretador, mais a energia virtual e o nome do composto."""
        orders = drop_questions(fix_spoken_percent(fix_spoken_numbers(_fix_stt_typos(_normalize(_strip_wake_prefix(text))))))
        if lmu_box.is_report(orders):
            return [a for a in CommandRouter.parse_local_actions(text) if a.name not in _BOX_ACTIONS]
        order = lmu_box.read_order(orders)
        changed = order.energy is not None or order.keeps_energy
        source = order.rest if changed else text
        actions = CommandRouter.parse_local_actions(source) if source else []
        names = {a.name for a in actions}
        if order.energy is not None:
            only = CommandRouter._is_exclusive_box_phrase(orders, _strip_inner_punct(orders))
            if only and not names & {"change_tires", "clear_tires", "clear_all"}:
                actions.append(CommandAction("clear_tires"))  # box/apenas-limpa-antes
            actions.append(CommandAction("set_energy", {"percent": order.energy}))
        if order.keeps_energy and "clear_all" in names:
            kept = [a for a in actions if a.name != "clear_all"]
            actions = kept if names & {"change_tires", "clear_tires"} else [*kept, CommandAction("clear_tires")]
        actions = CommandRouter._with_lmu_compound(actions, order, source)
        if order.unclear and any(a.name in _BOX_ACTIONS for a in actions):
            actions.append(CommandAction("lmu_unclear", {"why": order.unclear}))
        return actions

    @staticmethod
    def _with_lmu_compound(actions: list[CommandAction], order: lmu_box.LmuOrder, source: str) -> list[CommandAction]:
        """Junta o nome do composto, e respeita as rodas ditas junto de "pneu de chuva", que no iRacing vale para as quatro."""
        names = {a.name for a in actions}
        if "change_tires" not in names:
            return actions
        if len(order.compounds) + ("set_tire_compound" in names) > 1:
            return [*actions, CommandAction("lmu_unclear", {"why": lmu_box.ONE_COMPOUND})]
        if order.compounds:
            return [*actions, CommandAction("set_tire_compound", {"compound": next(iter(order.compounds))})]
        plain = lmu_box.without_wet_or_dry(_normalize(source)) if "set_tire_compound" in names else None
        wheels = [a for a in CommandRouter.parse_local_actions(plain) if a.name == "change_tires"] if plain else []
        return [a for a in actions if a.name != "change_tires"] + wheels if wheels else actions

    @staticmethod
    def _parse_overlay_actions(norm: str, question: bool = False) -> list[CommandAction]:
        """Pergunta e frase negada nao agem; mostrar e ocultar na mesma frase valem cada um para o seu trecho."""
        asked = _OVERLAY_QUESTION_RE.match(norm) and not _OVERLAY_ORDER_AFTER_QUESTION_RE.match(norm)
        if question or asked or _OVERLAY_NEGATED_RE.search(norm):
            return []
        if _OVERLAY_HIDE_RE.search(norm) and _OVERLAY_SHOW_RE.search(norm):
            parts = _OVERLAY_SPLIT_RE.split(norm)
            if len(parts) > 1:
                return [a for part in parts for a in CommandRouter._parse_overlay_part(part)]
        return CommandRouter._parse_overlay_part(norm)

    @staticmethod
    def _parse_overlay_part(norm: str) -> list[CommandAction]:
        # Tolerancia a erros comuns do STT pt-BR para "overlay(s)" ("overland", "uber(s)")
        has_overlay_word = bool(
            re.search(r"\b(overlay|overlays|overland|overlands|uber|ubers)\b", norm)
        )
        if any(w in norm for w in ("destrava", "destravar", "libera", "liberar")) and has_overlay_word:
            return [CommandAction("set_overlays_locked", {"locked": False})]
        if any(w in norm for w in ("trava", "travar", "fixa", "fixar", "bloqueia", "bloquear")) and has_overlay_word:
            return [CommandAction("set_overlays_locked", {"locked": True})]

        want_hide = bool(_OVERLAY_HIDE_RE.search(norm))
        want_show = bool(_OVERLAY_SHOW_RE.search(norm))
        if not (want_hide or want_show):
            return []
        # Se ambos aparecerem (ex: "desativa"), prioriza ocultar
        enabled = not want_hide

        targets: list[str] = []
        if any(w in norm for w in ("grid", "standing", "standings", "classificacao", "tabela")) or (
            has_overlay_word and bool(re.search(r"\bgr\b", norm))
        ):
            targets.append("standings")
        if any(w in norm for w in ("relative", "relativo", "relativos")):
            targets.append("relative")
        if any(w in norm for w in ("spotter", "rejoin")):
            targets.append("spotter_rejoin")
        if any(w in norm for w in ("inputs", "input", "pedais", "pedal")):
            targets.append("inputs")
        if any(w in norm for w in ("radar", "proximidade")):
            targets.append("radar")
        # overlays/nomes-em-portugues: "barra do box" e o nome novo; os antigos seguem valendo
        if any(w in norm for w in ("pit lane", "pitlane", "barra de pit", "barra do pit", "barra do box", "barra de box", "limitador")):
            targets.append("pit_lane")
        has_gap_rivals = any(
            w in norm
            for w in ("frente e tras", "frente tras", "delta frente", "gap rivais", "rivais frente", "carros frente", "delta rivais")
        )
        if has_gap_rivals:
            targets.append("gap_rivals")
        if not has_gap_rivals and (
            any(w in norm for w in ("barra de delta", "delta bar"))
            or (has_overlay_word and "delta" in norm)
            or bool(re.search(r"\b(?:o\s+)?delta\b", norm))
        ):
            targets.append("delta_bar")
        if any(w in norm for w in ("mini combustivel", "overlay de combustivel", "combustivel flutuante", "mini fuel")):
            targets.append("mini_fuel")
        if (
            any(w in norm for w in ("mapa da pista", "track map", "trackmap"))
            or (has_overlay_word and re.search(r"\bmapa\b(?!\s+(?:de|do)\s+(?:motor|combustivel|mistura|potencia|torque|freio))", norm))
            or re.search(
                r"\b(?:oculta|ocultar|esconde|esconder|desativa|desativar|desliga|desligar|fecha|fechar|tira|tirar|remove|remover|some|sumir|desabilita|desabilitar|ativa|ativar|liga|ligar|mostra|mostrar|exibe|exibir|abre|abrir|coloca|colocar|habilita|habilitar|volta|voltar)\s+(?:o\s+)?mapa\b(?!\s+(?:de|do)\s+(?:motor|combustivel|mistura|potencia|torque|freio))",
                norm,
            )
        ):
            targets.append("track_map")
        if (
            re.search(r"\b(orbe|bolinha)\s+(?:do|da)\s+(?:apex|ia|engenheiro)\b", norm)
            or re.search(r"\b(?:overlay|overlays|overland|overlands|uber|ubers)\s+(?:do|da)\s+(?:apex|ia|engenheiro)\b", norm)
            or bool(re.search(r"\bapex\s+ai\b", norm))
            or (has_overlay_word and "ao vivo" in norm)
            or bool(re.search(r"\blegendas?\b", norm))  # overlays/legenda-nome: o nome novo; os antigos seguem valendo
        ):
            targets.append("apex_ai")

        if targets:
            # Evita falso positivo em perguntas sem mencao de overlay/tela quando fala de "volante" ou similar
            if has_overlay_word or any(
                w in norm
                for w in (
                    "grid",
                    "standing",
                    "standings",
                    "classificacao",
                    "relative",
                    "relativo",
                    "spotter",
                    "rejoin",
                    "inputs",
                    "pedais",
                    "radar",
                    "proximidade",
                    "pit lane",
                    "pitlane",
                    "barra de pit",
                    "barra do pit",
                    "barra do box",
                    "barra de box",
                    "barra de delta",
                    "delta bar",
                    "delta",
                    "frente e tras",
                    "frente tras",
                    "delta frente",
                    "gap rivais",
                    "rivais frente",
                    "carros frente",
                    "delta rivais",
                    "mini combustivel",
                    "mini fuel",
                    "mapa",
                    "track map",
                    "tela",
                    "orbe",
                    "bolinha",
                    "apex ai",
                    "ao vivo",
                    "legenda",
                )
            ):
                return [CommandAction("set_overlay", {"target": t, "enabled": enabled}) for t in targets]
            return []

        # NUNCA ativa/desativa "all" quando o piloto especificou um alvo desconhecido ("overlay de xyz").
        # So retorna "all" quando o pedido e explicitamente coletivo/plural ("todos", "tudo", "os overlays").
        has_unknown_specific_target = bool(
            re.search(r"\b(?:overlay|overlays|overland|overlands|uber|ubers)\s+(?:de|do|da)\s+\w+", norm)
        )
        wants_all_explicit = bool(
            re.search(r"\b(todos|todas|tudo|overlays|overlands|ubers)\b", norm)
        )
        if has_overlay_word and wants_all_explicit and not has_unknown_specific_target:
            return [CommandAction("set_overlay", {"target": "all", "enabled": enabled})]
        return []

    @staticmethod
    def validate_raw_actions(
        raw_actions: Any, out_refused: list[str] | None = None, game: str = IRACING
    ) -> list[CommandAction]:
        """Valida estritamente acoes vindas da IA (whitelist do jogo + limites seguros); `out_refused` recebe o que dizer das recusadas."""
        if not isinstance(raw_actions, list):
            return []
        validated: list[CommandAction] = []
        allowed = game_actions(game)
        for item in raw_actions:
            name = _raw_action_name(item)
            action = CommandRouter._validate_raw_action(name, item) if isinstance(item, dict) and name in allowed else None
            if action is not None:
                validated.append(action)
            elif out_refused is not None and asks_for_action(item):
                out_refused.append(_refused_action_reply(name, game))
        return validated

    @staticmethod
    def _validate_raw_action(name: str, item: dict[str, Any]) -> CommandAction | None:
        """Uma acao da IA pronta para executar, ou None se ela for desconhecida ou invalida."""
        params = item.get("params") if isinstance(item.get("params"), dict) else item

        if name == "set_fuel":
            try:
                liters = float(params["liters"])
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            if 0.0 <= liters <= 150.0:
                return CommandAction("set_fuel", {"liters": round(liters, 1)})
        elif name == "change_tires":
            wheels = ("lf", "rf", "lr", "rr")
            if any(w in params for w in wheels):
                return CommandAction("change_tires", {w: _as_bool(params.get(w), False) for w in wheels})
        elif name == "set_tire_compound":
            raw_comp = str(params.get("compound") or "").strip().lower()
            if raw_comp in ("dry", "wet", "seco", "chuva", "slick", "rain", "soft", "medium", "hard"):
                norm_comp = "wet" if raw_comp in ("wet", "chuva", "rain") else ("dry" if raw_comp in ("dry", "seco", "slick") else raw_comp)
                return CommandAction("set_tire_compound", {"compound": norm_comp})
        elif name == "send_chat_macro":
            try:
                idx = int(params.get("macro_index", 0))
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            if 1 <= idx <= 15:
                return CommandAction("send_chat_macro", {"macro_index": idx})
        elif name == "send_chat_text":
            raw_txt = str(params.get("text") or "")
            clean_txt = "".join(ch if ch.isprintable() and ch not in "\r\n\t" else " " for ch in raw_txt)
            full_txt = " ".join(clean_txt.split())
            clean_txt = full_txt[:80].strip()
            if clean_txt:
                return CommandAction("send_chat_text", {"text": clean_txt, **_limited(clean_txt != full_txt)})
        elif name == "navigate_ui":
            tab = str(params.get("tab") or "").strip().lower()
            sub = str(params.get("sub_view") or "").strip().lower() or None
            if tab in VALID_UI_TABS:
                if sub not in VALID_UI_SUBVIEWS:
                    sub = None
                return CommandAction("navigate_ui", {"tab": tab, "sub_view": sub})
        elif name == "set_volume":
            try:
                pct = int(round(float(params["percent"])))
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            if 0 <= pct <= 100:
                return CommandAction("set_volume", {"percent": pct})
        elif name == "adjust_volume":
            try:
                delta = int(round(float(params.get("delta", 0))))
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            clamped_d = max(-100, min(100, delta))
            if clamped_d != 0:
                return CommandAction("adjust_volume", {"delta": clamped_d})
        elif name == "set_speech_speed":
            try:
                spd = float(params["speed"])
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            if math.isnan(spd):
                return None
            clamped = max(0.75, min(1.65, spd))
            return CommandAction("set_speech_speed", {"speed": round(clamped, 2), **_limited(clamped != spd)})
        elif name == "adjust_speech_speed":
            try:
                delta = float(params.get("delta", 0.0))
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            clamped_s = round(max(-0.5, min(0.5, delta)), 2)
            if clamped_s != 0.0:
                return CommandAction("adjust_speech_speed", {"delta": clamped_s})
        elif name == "set_voice":
            v_name = " ".join(str(params.get("voice") or "").split())[:40].strip()
            if v_name:
                return CommandAction("set_voice", {"voice": v_name})
        elif name == "set_overlay":
            target = str(params.get("target") or "").strip().lower()
            if target in VALID_OVERLAY_IDS or target == "all":
                return CommandAction("set_overlay", {"target": target, "enabled": _as_bool(params.get("enabled", True), True)})
        elif name == "set_overlays_locked":
            return CommandAction("set_overlays_locked", {"locked": _as_bool(params.get("locked", True), True)})
        else:
            return CommandAction(name)
        return None

    @staticmethod
    def execute_actions(
        actions: list[CommandAction],
        state: RaceState,
        pit: PitController | None,
        overlay_handler: Callable[[dict[str, Any]], None] | None = None,
        ui_nav_handler: Callable[[str, str | None], None] | None = None,
        volume_handler: Callable[[str, int], int] | None = None,
        speech_speed_handler: Callable[[str, float], str] | None = None,
        voice_switch_handler: Callable[[str], tuple[bool, str]] | None = None,
        out_errors: list[str] | None = None,
        revert_handler: Callable[[], tuple[bool, str]] | None = None,
        action_batch_recorder: Callable[[list[CommandAction], RaceState], Callable[[list[str]], None] | None] | None = None,
        out_changed: list[str] | None = None,
        out_executed: list[str] | None = None,
        out_signals: set[str] | None = None,
        menu_editor: lmu_box.LmuBoxEditor | None = None,
    ) -> list[str]:
        """Executa apenas acoes ja validadas no PitController, OverlayManager, UI ou Audio.

        `out_changed` recebe o que saiu diferente do pedido ou nao tinha quem executasse. `out_executed` vai
        sendo preenchida durante a execucao, para quem chama saber o que ja foi feito se uma acao der erro.
        `out_signals` recebe o que o lote mudou de fato (`SIGNAL_FUEL`, `SIGNAL_BOX_CLEARED`): e por ele, e
        nunca pelo texto das descricoes, que alguem decide algo. `menu_editor` so vem no pedido direto do piloto.
        """
        signals: set[str] = out_signals if out_signals is not None else set()
        executed: list[str] = out_executed if out_executed is not None else []
        errors = out_errors if out_errors is not None else []
        changed = out_changed if out_changed is not None else []
        reversible_succeeded: list[str] = []
        actions, menu_change = _change_lmu_menu(actions, menu_editor, executed, errors, reversible_succeeded)
        actions = _drop_unsupported(actions, pit, executed, errors)
        reversible_actions = menu_change + [a for a in actions if a.name in REVERSIBLE_ACTION_DOMAINS]
        commit_snapshot = (
            action_batch_recorder(reversible_actions, state)
            if (reversible_actions and action_batch_recorder is not None)
            else None
        )
        prev_fuel_l = float(state.pit.pit_sv_fuel_l) if (state.pit.pit_sv_flags & 0x10) else 0.0
        names = {a.name for a in actions}
        clear_requested = any(a.name == "clear_all" and a.params.get("requested") for a in actions)
        # Sem media nao ha o que abastecer: "apenas abastece pro fim" nao pode esvaziar o box
        no_average = (
            "set_fuel_auto" in names and pit is not None and pit.calculate_fuel_to_finish(state) is None
        )
        if no_average and names & _BOX_ACTIONS == {"clear_all", "set_fuel_auto"} and not clear_requested:
            actions = [a for a in actions if a.name != "clear_all"]
        prev_announce = pit._announce_confirmations if pit is not None else False
        if pit is not None:
            pit._announce_confirmations = False
        try:
            for act in actions:
                if act.name == "revert_last_action":
                    if revert_handler is None:
                        ok, msg = False, spoken.nothing_to_undo(state.game)
                    else:
                        ok, msg = revert_handler()
                    executed.append(msg)
                    if not ok:
                        errors.append(msg)
                    continue
                if act.name == "navigate_ui":
                    if ui_nav_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    tab = str(act.params.get("tab") or "")
                    sub = act.params.get("sub_view")
                    if tab in VALID_UI_TABS:
                        ui_nav_handler(tab, str(sub) if sub else None)
                        lbl = UI_TAB_LABELS.get(tab, tab)
                        desc = f"tela {lbl} aberta"
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                    continue
                if act.name == "set_volume":
                    if volume_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    pct = int(act.params.get("percent", 100))
                    new_pct = volume_handler("set", pct)
                    desc = "áudio silenciado" if new_pct == 0 else f"volume em {spoken.percent(new_pct)}"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                    continue
                if act.name == "adjust_volume":
                    if volume_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    delta = int(act.params.get("delta", 0))
                    new_pct = volume_handler("adjust", delta)
                    desc = "áudio silenciado" if new_pct == 0 else f"volume em {spoken.percent(new_pct)}"
                    changed.append(desc)
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                    continue
                if act.name == "set_speech_speed":
                    if speech_speed_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    spd = float(act.params.get("speed", 1.18))
                    desc = speech_speed_handler("set", spd)
                    if act.params.get("limited"):
                        changed.append(desc)
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                    continue
                if act.name == "adjust_speech_speed":
                    if speech_speed_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    delta = float(act.params.get("delta", 0.0))
                    desc = speech_speed_handler("adjust", delta)
                    changed.append(desc)  # a IA nao sabe em que valor o ajuste relativo para
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                    continue
                if act.name == "set_voice":
                    if voice_switch_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    req_voice = str(act.params.get("voice") or "").strip()
                    if req_voice:
                        ok, msg = voice_switch_handler(req_voice)
                        executed.append(msg)
                        if ok:
                            reversible_succeeded.append(msg)
                        else:
                            errors.append(msg)
                    continue
                if act.name == "set_overlay":
                    if overlay_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    target = str(act.params.get("target", "all"))
                    enabled = bool(act.params.get("enabled", True))
                    if target == "all":
                        patch = {oid: {"enabled": enabled} for oid in VALID_OVERLAY_IDS}
                    else:
                        patch = {target: {"enabled": enabled}}
                    overlay_handler(patch)
                    lbl = OVERLAY_LABELS.get(target, target)
                    verb = "ativad" if enabled else "ocultad"
                    ending = "os" if target == "all" else ("a" if target in _FEMININE_OVERLAYS else "o")
                    desc = f"{lbl} {verb}{ending}"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                    continue
                if act.name == "set_overlays_locked":
                    if overlay_handler is None:
                        changed.append(_NO_HANDLER_REPLY)
                        continue
                    locked = bool(act.params.get("locked", True))
                    overlay_handler({"locked": locked})
                    desc = "overlays travados" if locked else "overlays destravados para arrastar"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                    continue
                if pit is None:
                    changed.append(_NO_HANDLER_REPLY)
                    continue
                if act.name == "clear_all":
                    pit.clear_all()
                    signals.add(SIGNAL_BOX_CLEARED)
                    desc = _BOX_CLEARED_DESC
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "clear_fuel":
                    pit.clear_fuel()
                    signals.add(SIGNAL_FUEL)
                    desc = "abastecimento desmarcado"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "set_fuel":
                    liters = float(act.params["liters"])
                    max_cap = min(150.0, float(state.fuel.max_capacity_l)) if state.fuel.max_capacity_l else 150.0
                    if not math.isfinite(liters) or liters < 0.0:
                        executed.append(_BAD_FUEL_REPLY)
                        errors.append(_BAD_FUEL_REPLY)
                    elif liters > max_cap:
                        liters = max_cap
                        pit.set_fuel(liters)
                        signals.add(SIGNAL_FUEL)
                        desc = f"{spoken.qty(math.ceil(liters), 'litro', 'litros')}, o máximo que cabe no tanque"
                        changed.append(desc)
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                    else:
                        pit.set_fuel(liters)
                        signals.add(SIGNAL_FUEL)
                        desc = spoken.qty(math.ceil(liters), "litro", "litros")
                        if liters != math.ceil(liters):
                            changed.append(desc)
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                elif act.name == "set_fuel_auto":
                    liters = pit.set_fuel_to_finish(state)
                    if liters is not None:
                        signals.add(SIGNAL_FUEL)
                        desc, differs = _fuel_to_finish_outcome(liters, state)
                        if differs:
                            changed.append(desc)
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                    else:
                        if prev_fuel_l > 0.5 and not clear_requested and "clear_all" in names and len(names & _BOX_ACTIONS) > 2:
                            pit.set_fuel(prev_fuel_l)
                            signals.add(SIGNAL_FUEL)
                            desc = _kept_liters(prev_fuel_l)
                            executed.append(desc)
                            reversible_succeeded.append(desc)
                        executed.append(spoken.NO_FUEL_AVERAGE)
                        errors.append(spoken.NO_FUEL_AVERAGE)
                elif act.name == "set_fuel_only":
                    liters = pit.set_fuel_to_finish(state)
                    if liters is not None:
                        signals.add(SIGNAL_FUEL)
                        desc, differs = _fuel_to_finish_outcome(liters, state)
                        if differs:
                            changed.append(desc)
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                    elif prev_fuel_l > 0.5:
                        pit.set_fuel(prev_fuel_l)
                        signals.add(SIGNAL_FUEL)
                        desc = _kept_liters(prev_fuel_l)
                        changed.append(desc)
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                    elif state.fuel.max_capacity_l and state.fuel.max_capacity_l > state.fuel.level_l + 0.5:
                        fill_l = min(150.0, max(1.0, state.fuel.max_capacity_l - state.fuel.level_l))
                        pit.set_fuel(fill_l)
                        signals.add(SIGNAL_FUEL)
                        desc = f"{spoken.qty(math.ceil(fill_l), 'litro', 'litros')} para completar o tanque"
                        changed.append(desc)
                        executed.append(desc)
                        reversible_succeeded.append(desc)
                    else:
                        executed.append(spoken.NO_FUEL_AVERAGE)
                        errors.append(spoken.NO_FUEL_AVERAGE)
                elif act.name == "set_tire_compound":
                    comp = str(act.params.get("compound", "dry")).lower()
                    pit.set_tire_compound(comp)
                    desc = spoken.compound(comp)
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "clear_tires":
                    # "tira os pneus dianteiros": os outros marcados continuam
                    only = set(act.params.get("only") or ())
                    marked = {w for w, bit in (("lf", 0x01), ("rf", 0x02), ("lr", 0x04), ("rr", 0x08)) if state.pit.pit_sv_flags & bit}
                    left = [w for w in ("lf", "rf", "lr", "rr") if w in marked - only]
                    if only and left:
                        pit.change_tires(**{w: True for w in left})
                        desc = "troca mantida só " + ("no " if len(left) == 1 else "nos ") + spoken.wheels(left)
                    else:
                        pit.clear_tires()
                        desc = "troca de pneus desmarcada"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "change_tires":
                    lf = bool(act.params.get("lf"))
                    rf = bool(act.params.get("rf"))
                    lr = bool(act.params.get("lr"))
                    rr = bool(act.params.get("rr"))
                    pit.change_tires(lf=lf, rf=rf, lr=lr, rr=rr)
                    wheels = [w for w, on in (("lf", lf), ("rf", rf), ("lr", lr), ("rr", rr)) if on]
                    desc = spoken.wheels(wheels) if wheels else "pneus desmarcados"
                    if not wheels:
                        changed.append(desc)
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "tearoff_windshield":
                    pit.tearoff_windshield()
                    desc = "limpeza de para-brisa"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "clear_windshield":
                    pit.clear_windshield()
                    desc = "limpeza de para-brisa desmarcada"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "fast_repair":
                    pit.fast_repair()
                    desc = "reparo rápido"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "clear_fast_repair":
                    pit.clear_fast_repair()
                    desc = "reparo rápido desmarcado"
                    executed.append(desc)
                    reversible_succeeded.append(desc)
                elif act.name == "send_chat_macro":
                    idx = int(act.params["macro_index"])
                    rec = pit.send_chat_macro(idx)
                    if rec is None:
                        executed.append(_CHAT_COOLDOWN_REPLY)
                        errors.append(_CHAT_COOLDOWN_REPLY)
                    else:
                        executed.append(f"macro de chat {idx} enviada")
                elif act.name == "send_chat_text":
                    txt = str(act.params.get("text") or "").strip()
                    if txt:
                        rec = pit.send_chat_text(txt)
                        if rec is None:
                            executed.append(_CHAT_COOLDOWN_REPLY)
                            errors.append(_CHAT_COOLDOWN_REPLY)
                        elif pit._get_live_sdk() is not None and not rec.sent_to_sim:
                            msg = f'Não enviei "{rec.action}" no chat: clique na janela do iRacing e peça de novo, como "escreve no chat boa corrida"'
                            executed.append(msg)
                            errors.append(msg)
                        else:
                            msg = f'mensagem "{rec.action}" enviada no chat'
                            executed.append(msg)
                            if act.params.get("limited"):
                                changed.append(msg)
        finally:
            if pit is not None:
                pit._announce_confirmations = prev_announce
            # No finally: o que foi feito antes de um erro tambem precisa poder ser desfeito
            if commit_snapshot is not None and reversible_succeeded:
                commit_snapshot(reversible_succeeded)
        return executed

    def try_handle_local(
        self,
        text: str,
        state: RaceState,
        pit: PitController | None,
        overlay_handler: Callable[[dict[str, Any]], None] | None = None,
        ui_nav_handler: Callable[[str, str | None], None] | None = None,
        volume_handler: Callable[[str, int], int] | None = None,
        speech_speed_handler: Callable[[str, float], str] | None = None,
        voice_switch_handler: Callable[[str], tuple[bool, str]] | None = None,
        revert_handler: Callable[[], tuple[bool, str]] | None = None,
        action_batch_recorder: Callable[[list[CommandAction], RaceState], Callable[[list[str]], None] | None] | None = None,
    ) -> RoutedExecution:
        """Tenta resolver comandos diretos de pit/chat/overlays/tela/voz localmente em < 2 ms."""
        if self.is_corrupted_or_noise(text):
            return RoutedExecution(
                handled=True,
                reply=_with_example(_NOISE_REPLY, state.game),
                executed_descriptions=[],
            )
        clean_norm = _strip_inner_punct(_fix_stt_typos(_normalize(_strip_wake_prefix(text))))
        if self._is_aborted_speech(clean_norm):
            return RoutedExecution(
                handled=True,
                reply="Beleza, ignorado.",
                executed_descriptions=[],
            )
        editor = pit.menu_editor if pit is not None else None
        actions = self.parse_local_actions(text) if editor is None else self._parse_lmu_actions(text)
        if not actions:
            norm_box = _fix_stt_typos(_normalize(_strip_wake_prefix(text)))
            if any(
                p in norm_box
                for p in (
                    "quero entrar no box",
                    "vou entrar no box",
                    "vou pro box",
                    "quero ir pro box",
                    "box nessa volta",
                    "box nesta volta",
                    "pit nessa volta",
                    "pit nesta volta",
                    "entrando no box",
                    "entrando nos boxes",
                )
            ):
                return RoutedExecution(
                    handled=True,
                    reply=f"Entendido, box nesta volta. {game_answers.box_plan_reply('', state)}",
                    executed_descriptions=[],
                )
            if (
                re.search(r"\b(?:overlay|overlays|overland|overlands|uber|ubers)\s+(?:de|do|da)\s+\w+", norm_box)
                and not self._parse_overlay_part(norm_box)  # negada ou pergunta com overlay conhecido vai para a IA
                and not self._parse_ui_navigation_actions(norm_box)
            ):
                return RoutedExecution(
                    handled=True,
                    reply=_UNKNOWN_OVERLAY_REPLY,
                    executed_descriptions=[],
                )
            return RoutedExecution(handled=False, reply="")

        exec_errors: list[str] = []
        signals: set[str] = set()
        executed = self.execute_actions(
            actions,
            state,
            pit,
            overlay_handler=overlay_handler,
            ui_nav_handler=ui_nav_handler,
            volume_handler=volume_handler,
            speech_speed_handler=speech_speed_handler,
            voice_switch_handler=voice_switch_handler,
            out_errors=exec_errors,
            revert_handler=revert_handler,
            action_batch_recorder=action_batch_recorder,
            out_signals=signals,
            menu_editor=editor,
        )
        if not executed:
            return RoutedExecution(handled=False, reply="")

        pauses = bool(signals & PAUSE_AUTO_FUEL_SIGNALS)
        done = [d for d in executed if d not in exec_errors]
        if not done:
            reply = spoken.one_sentence(exec_errors[:1])
        elif len(actions) == 1 and actions[0].name == "revert_last_action":
            reply = executed[0]
        elif len(actions) == 1 and actions[0].name == "send_chat_macro" and actions[0].params.get("macro_index") == 1:
            reply = f"Box nesta volta, avisei no chat. {spoken.pit_plan_reply(state)}"
        elif SIGNAL_BOX_CLEARED in signals and done[0] == _BOX_CLEARED_DESC and len(done) > 1:
            reply = spoken.reply(done[1:], exec_errors, rest_cleared=True)
        else:
            reply = spoken.reply(done, exec_errors)
        return RoutedExecution(handled=True, reply=reply, executed_descriptions=executed, pauses_auto_fuel=pauses)

    @staticmethod
    def _count_factual_domains(norm: str) -> int:
        domains = 0
        if any(
            p in norm
            for p in (
                "o que vamos fazer",
                "o que iamos fazer",
                "o que esta programado",
                "o que ta programado",
                "o que esta marcado",
                "o que ta marcado",
                "o que tem marcado",
                "o que tem programado",
                "o que ta no box",
                "o que esta no box",
                "o que tem no box",
                "o que temos no box",
                "o que ta no pit",
                "o que esta no pit",
                "o que tem no pit",
                "o que temos no pit",
                "temos no box",
                "qual a programacao",
                "quais servicos",
                "o que vou fazer no box",
                "qual o plano de box",
                "plano de box",
                "qual a configuracao do box",
                "configuracao do box",
                "configuracao do pit",
            )
        ):
            domains += 1
        if any(p in norm for p in ("qual o sof", "qual sof", "sof da sala", "sof do split", "quanto irating", "ganho de ir", "pontos de ir", "o que significa sof", "o que significa soft", "o que e sof")):
            domains += 1
        if any(
            p in norm
            for p in (
                "quantas pessoas tem na corrida",
                "quantas pessoas estao na corrida",
                "quantas pessoas estao na sala",
                "quantas pessoas estao correndo",
                "quantas pessoas na corrida",
                "quantas pessoas na sala",
                "quantos carros tem",
                "quantos carros na sala",
                "quantos carros na pista",
                "quantos carros no grid",
                "estamos esperando quantos carros",
                "quantos pilotos",
            )
        ):
            domains += 1
        if any(
            p in norm
            for p in (
                "quanto combustivel",
                "quanto de combustivel",
                "quantos litros",
                "como ta o combustivel",
                "como esta o combustivel",
                "qual a autonomia",
                "autonomia de combustivel",
                "quanto tenho no tanque",
                "combustivel restante",
                "gasolina restante",
                "quanto de gasolina",
            )
        ) or re.search(r"\bquantas voltas\s+(?:de\s+)?combustivel\b", norm):
            domains += 1
        if any(
            p in norm
            for p in (
                "qual minha posicao",
                "qual a minha posicao",
                "qual e a posicao",
                "em que posicao estou",
                "em que posicao eu to",
                "que posicao eu to",
                "quantas voltas faltam",
                "quanto tempo falta",
                "em que volta estamos",
                "qual volta estamos",
                "em que volta estou",
            )
        ):
            domains += 1
        if any(
            p in norm
            for p in (
                "qual o gap",
                "qual gap",
                "distancia pro carro da frente",
                "distancia para o carro da frente",
                "distancia pro carro de tras",
                "distancia para o carro de tras",
                "quanto ta o carro da frente",
                "quanto esta o carro da frente",
                "quanto ta o carro de tras",
                "quanto esta o carro de tras",
                "gap pra frente",
                "gap para frente",
                "gap pra tras",
                "gap para tras",
            )
        ):
            domains += 1
        if any(
            p in norm
            for p in (
                "como ta o clima",
                "como esta o clima",
                "qual a temperatura da pista",
                "temperatura da pista",
                "chance de chuva",
                "vai chover",
                "ta chovendo",
                "esta chovendo",
                "pista molhada ou seca",
                "pista seca ou molhada",
                "previsao do tempo",
            )
        ):
            domains += 1
        if any(
            p in norm
            for p in (
                "condicao do carro",
                "condicoes do carro",
                "estado do carro",
                "situacao do carro",
                "como ta o carro",
                "como esta o carro",
                "carro ta inteiro",
                "carro esta inteiro",
                "carro tem dano",
                "como esta a mecanica",
                "quantos incidentes",
                "limite de incidentes",
                "tenho dano",
                "tem dano",
                "algum dano",
                "qual dano no carro",
                "qual o dano no carro",
                "tem dano no carro",
                "tenho fast repair",
                "quantos fast repair",
                "tenho reparo rapido",
            )
        ):
            domains += 1
        if any(p in norm for p in ("pressao dos pneus", "pressao fria", "qual composto", "qual pneu estou", "que pneu estou", "desgaste dos pneus", "como ta os pneus", "como estao os pneus", "condicao dos pneus", "balanco de freio", "brake bias", "qual meu brake bias", "qual o balanco")):
            domains += 1
        if any(p in norm for p in ("quais vozes", "que vozes", "outras vozes", "quantas vozes", "lista de vozes", "trocar a voz", "trocar de voz", "mudar a voz")):
            domains += 1
        return domains

    @staticmethod
    def try_handle_factual_query(text: str, state: RaceState) -> RoutedExecution:
        """Responde perguntas factuais diretas em < 2 ms (0 tokens, 0% alucinacao).

        Retorna handled=False para qualquer pergunta estrategica, aberta, composta,
        de curva, historico ou opiniao — garantindo que essas continuem indo ao Gemini.
        """
        norm = _strip_inner_punct(_fix_stt_typos(_normalize(_strip_wake_prefix(text))))
        if not norm:
            return RoutedExecution(handled=False, reply="")

        # Bloqueio estrito anti-falso-positivo para perguntas abertas / estrategicas
        blockers = [marker for marker in _FACTUAL_BLOCK_MARKERS if marker in norm]
        if blockers == ["diferenca"] and _is_gap_difference_question(norm):
            blockers = []
        if blockers or re.search(r"\bdicas?\b", norm):
            return RoutedExecution(handled=False, reply="")

        domains = CommandRouter._count_factual_domains(norm) if " e " in norm else 0
        advice = game_answers.advice_answer(norm, state)  # "qual pneu colocar" e pergunta, apesar do verbo
        if advice is not None and (domains == 0 or (domains == 1 and game_answers.asks_fuel(norm))):
            return RoutedExecution(handled=True, reply=advice)

        # Perguntas factuais misturadas com pedido de acao (ex: "esta chovendo, prepara pneu de chuva") vao para a IA
        if _FACTUAL_ACTION_INTENT_RE.search(norm) and not any(vp in norm for vp in _VOICE_INFO_PHRASES):
            return RoutedExecution(handled=False, reply="")

        # Perguntas compostas com 2+ dominios ("quantas pessoas e qual o SOF?") vao para a IA
        if domains >= 2:
            return RoutedExecution(handled=False, reply="")

        by_game = game_answers.answer(norm, state)
        if by_game is not None:
            composed = domains >= 1 and game_answers.own_topic(norm) and not game_answers.asks_fuel(norm)
            return RoutedExecution(handled=not composed, reply="" if composed else by_game)

        if any(
            p in norm
            for p in (
                "o que vamos fazer",
                "o que iamos fazer",
                "o que esta programado",
                "o que ta programado",
                "o que esta marcado",
                "o que ta marcado",
                "o que tem marcado",
                "o que tem programado",
                "o que ta no box",
                "o que esta no box",
                "o que tem no box",
                "o que temos no box",
                "o que ta no pit",
                "o que esta no pit",
                "o que tem no pit",
                "o que temos no pit",
                "temos no box",
                "qual a programacao",
                "quais servicos",
                "o que vou fazer no box",
                "qual o plano de box",
                "plano de box",
                "qual a configuracao do box",
                "configuracao do box",
                "configuracao do pit",
            )
        ):
            return RoutedExecution(handled=True, reply=spoken.pit_plan_reply(state))

        if any(
            p in norm
            for p in (
                "quais vozes",
                "que vozes",
                "outras vozes",
                "quantas vozes",
                "lista de vozes",
                "trocar a voz",
                "trocar de voz",
                "mudar a voz",
            )
        ):
            from src.audio.tts_client import VOICE_CATALOG

            offline = [str(v["label"]).split("(")[0].strip() for v in VOICE_CATALOG if v.get("mode") == "offline"]
            online = len(VOICE_CATALOG) - len(offline)
            example = offline[0] if offline else str(VOICE_CATALOG[0]["label"]).split("(")[0].strip()
            return RoutedExecution(
                handled=True,
                reply=(
                    f"Temos {len(VOICE_CATALOG)} vozes: {len(offline)} funcionam sem internet e {online} são online. "
                    f"Peça pelo nome, como 'troca a voz para {example}', ou escolha em Configurações."
                ),
            )

        if any(
            p in norm
            for p in (
                "quantas pessoas tem na corrida",
                "quantas pessoas estao na corrida",
                "quantas pessoas estao na sala",
                "quantas pessoas estao correndo",
                "quantas pessoas na corrida",
                "quantas pessoas na sala",
                "quantos carros tem",
                "quantos carros na sala",
                "quantos carros na pista",
                "quantos carros no grid",
                "estamos esperando quantos carros",
                "quantos pilotos",
            )
        ):
            if state.total_cars > 0:
                sof_txt = f", com SOF estimado em {state.sof}." if state.sof >= 100 else "."
                return RoutedExecution(handled=True, reply=f"São {state.total_cars} carros na sessão{sof_txt}")
            return RoutedExecution(handled=True, reply="Quantidade de carros na sessão ainda não disponível.")

        if any(
            p in norm
            for p in (
                "condicao do carro",
                "condicoes do carro",
                "estado do carro",
                "situacao do carro",
                "como ta o carro",
                "como esta o carro",
                "carro ta inteiro",
                "carro esta inteiro",
                "carro tem dano",
                "como esta a mecanica",
            )
        ):
            return RoutedExecution(handled=True, reply=_car_condition_reply(state))

        if any(p in norm for p in ("o que significa sof", "o que significa soft", "o que e sof")):
            sof_extra = f" Nesta corrida o SOF está em {state.sof}." if state.sof >= 100 else ""
            return RoutedExecution(
                handled=True,
                reply=f"SOF é a força média de iRating da sala: quanto maior, mais pontos a corrida vale.{sof_extra}",
            )
        if any(
            p in norm
            for p in ("qual o sof", "qual sof", "sof da sala", "sof do split", "quanto irating", "ganho de ir", "pontos de ir")
        ) or re.search(r"\b(estou|to)\s+(?:ganhando|perdendo)\s+(?:quanto\s+)?(?:de\s+)?i-?rating\b", norm):
            parts: list[str] = []
            if state.sof >= 100:
                parts.append(f"SOF em {state.sof}")
            if state.player_irating_delta is not None:
                sign = "ganhando" if state.player_irating_delta >= 0 else "perdendo"
                parts.append(f"em P{state.player_position} você está {sign} cerca de {abs(state.player_irating_delta)} pontos de iRating")
            elif state.player_irating:
                parts.append(f"seu iRating atual é {state.player_irating}")
            if parts:
                return RoutedExecution(handled=True, reply=". ".join(parts) + ".")
            return RoutedExecution(handled=True, reply="Dados de iRating ainda não disponíveis nesta sessão.")

        if any(
            p in norm
            for p in (
                "o combustivel da ate o fim",
                "combustivel da ate o fim",
                "combustivel vai dar",
                "vai dar combustivel",
                "da pra terminar sem abastecer",
                "da para terminar sem abastecer",
                "preciso abastecer",
                "tenho combustivel pra terminar",
                "tenho combustivel para terminar",
                "combustivel suficiente",
            )
        ):
            strat_f = compute_fuel_strategy(state)
            can_fin = strat_f["can_finish_without_pit"]
            margin = strat_f["fuel_margin_laps"]
            to_add = strat_f["fuel_to_add_l"]
            if can_fin is True and margin is not None:
                return RoutedExecution(
                    handled=True,
                    reply=f"Sim, dá até o fim sem abastecer, com cerca de {spoken.qty(max(0.0, margin), 'volta', 'voltas')} de margem.",
                )
            if can_fin is False and to_add is not None:
                return RoutedExecution(
                    handled=True,
                    reply=f"Não dá até o fim sem parar. Você precisa abastecer cerca de {spoken.qty(math.ceil(to_add), 'litro', 'litros')}, já com margem.",
                )
            return RoutedExecution(
                handled=True,
                reply=f"Você tem {spoken.qty(state.fuel.level_l, 'litro', 'litros')} no tanque. Ainda estou juntando dados para dizer se dá até o fim.",
            )

        if (
            any(
                p in norm
                for p in (
                    "quanto combustivel",
                    "quanto de combustivel",
                    "quantos litros",
                    "como ta o combustivel",
                    "como esta o combustivel",
                    "qual a autonomia",
                    "autonomia de combustivel",
                    "quanto tenho no tanque",
                    "combustivel restante",
                    "gasolina restante",
                    "quanto de gasolina",
                )
            )
            or re.search(r"\bquantas voltas\s+(?:de\s+)?combustivel\b", norm)
        ):
            lvl = state.fuel.level_l
            laps = state.fuel.laps_remaining
            if laps is not None:
                return RoutedExecution(
                    handled=True,
                    reply=f"Você tem {spoken.qty(lvl, 'litro', 'litros')} no tanque, dá para {spoken.qty(laps, 'volta', 'voltas')}.",
                )
            return RoutedExecution(
                handled=True,
                reply=f"Você tem {spoken.qty(lvl, 'litro', 'litros')} no tanque. Ainda estou calculando a média por volta.",
            )

        if any(
            p in norm
            for p in (
                "qual minha posicao",
                "qual a minha posicao",
                "qual e a posicao",
                "posicao na classe",
                "posicao na minha classe",
                "posicao na categoria",
                "posicao na minha categoria",
                "em que posicao estou",
                "em que posicao eu to",
                "que posicao eu to",
                "quantas voltas faltam",
                "quantas voltas restam",
                "quantas voltas restam de corrida",
                "quantas voltas faltam de corrida",
                "quantas voltas faltam na corrida",
                "quanto tempo falta",
                "em que volta estamos",
                "qual volta estamos",
                "em que volta estou",
            )
        ):
            bits: list[str] = []
            p_row = next((e for e in state.standings if e.is_player), None)
            cls_ids = {e.car_class_id for e in state.standings if e.car_class_id}
            is_mc = len(cls_ids) > 1
            if is_mc and p_row is not None and (p_row.class_position or 0) > 0:
                cls_rows = [e for e in state.standings if e.car_class_id == p_row.car_class_id]
                cls_tot = len(cls_rows)
                cls_name = f" {p_row.car_class_name}" if p_row.car_class_name else ""
                overall_txt = f", P{state.player_position} no geral" if state.player_position > 0 else ""
                bits.append(f"Você está em P{p_row.class_position} de {cls_tot} na classe{cls_name}{overall_txt}")
            elif state.player_position > 0:
                tot = f" de {state.total_cars}" if state.total_cars > 0 else ""
                bits.append(f"Você está em P{state.player_position}{tot}")
            if state.timing.current_lap > 0:
                bits.append(f"volta {state.timing.current_lap}")
            if state.session_laps_remain is not None and 0 <= state.session_laps_remain < 500:
                left = int(state.session_laps_remain)
                bits.append("falta 1 volta" if left == 1 else f"faltam {left} voltas")
            elif state.session_time_remain_sec is not None and state.session_time_remain_sec > 0:
                mins = int(state.session_time_remain_sec // 60)
                secs = int(state.session_time_remain_sec % 60)
                clock = [spoken.qty(mins, "minuto", "minutos")] if mins > 0 else []
                if secs > 0 or not clock:
                    clock.append(spoken.qty(secs, "segundo", "segundos"))
                verb = "resta" if (mins, secs) in ((1, 0), (0, 1)) else "restam"
                bits.append(f"{verb} {' e '.join(clock)}")
            elif (
                state.session_time_remain_sec is not None
                and state.session_time_remain_sec <= 0
                and state.is_on_track
                and "race" in (state.session_type or "").lower()
            ):
                bits.append("o tempo acabou, estamos na volta final")
            if bits:
                said = ", ".join(bits)
                return RoutedExecution(handled=True, reply=f"{said[:1].upper()}{said[1:]}.")
            return RoutedExecution(handled=True, reply="Dados de posição e tempo de sessão ainda não disponíveis.")

        if any(
            p in norm
            for p in (
                "qual o gap",
                "qual gap",
                "gap do carro da frente",
                "gap do carro de tras",
                "qual o gap do carro da frente",
                "qual o gap do carro de tras",
                "distancia pro carro da frente",
                "distancia para o carro da frente",
                "distancia pro carro de tras",
                "distancia para o carro de tras",
                *_GAP_DIFFERENCE_PHRASES,
                "quanto ta o carro da frente",
                "quanto esta o carro da frente",
                "quanto ta o carro de tras",
                "quanto esta o carro de tras",
                "gap pra frente",
                "gap para frente",
                "gap pra tras",
                "gap para tras",
                "carro da frente",
                "carro a frente",
                "carro a minha frente",
                "quem ta na frente",
                "quem esta na frente",
                "quem ta atras",
                "quem esta atras",
                "carro de tras",
                "carro atras",
            )
        ):
            ask_ahead = any(w in norm for w in ("frente", "adiante"))
            ask_behind = any(w in norm for w in ("tras", "atras"))
            return RoutedExecution(handled=True, reply=spoken.gap_reply(state, ask_ahead, ask_behind))

        if any(
            p in norm
            for p in (
                "como ta o clima",
                "como esta o clima",
                "qual a temperatura da pista",
                "temperatura da pista",
                "chance de chuva",
                "vai chover",
                "ta chovendo",
                "esta chovendo",
                "pista molhada ou seca",
                "pista seca ou molhada",
                "previsao do tempo",
            )
        ):
            return RoutedExecution(
                handled=True,
                reply=(
                    f"Pista a {state.weather.track_temp_c:.0f} graus, "
                    f"superfície {state.weather.track_wetness.label_pt.lower()} "
                    f"com {state.weather.precipitation_pct:.0f} por cento de chuva.{spoken.forecast_sentence(state)}"
                ),
            )

        if any(
            p in norm
            for p in (
                "quantos incidentes",
                "limite de incidentes",
                "tenho dano",
                "tem dano",
                "algum dano",
                "qual dano no carro",
                "qual o dano no carro",
                "tem dano no carro",
                "tenho fast repair",
                "quantos fast repair",
                "tenho reparo rapido",
            )
        ):
            return RoutedExecution(handled=True, reply=spoken.incidents_reply(state))

        if any(
            p in norm
            for p in (
                "como esta o desgaste dos pneus",
                "como ta o desgaste dos pneus",
                "desgaste dos pneus",
                "como ta os pneus",
                "como estao os pneus",
                "como ta a condicao dos pneus",
                "condicao dos pneus",
            )
        ):
            from src.rules.engine import RulesEngine

            stint = RulesEngine.estimate_stint_status(state)
            drop_txt = (
                f", queda de ritmo estimada de {spoken.qty(stint.pace_drop_sec, 'segundo', 'segundos')}"
                if stint.pace_drop_sec is not None and stint.pace_drop_sec > 0.1
                else ""
            )
            return RoutedExecution(
                handled=True,
                reply=f"Desgaste {'medido' if stint.measured else 'estimado'} {stint.wear_level}, com {spoken.qty(stint.stint_laps, 'volta', 'voltas')} neste stint{drop_txt}.",
            )

        if any(p in norm for p in ("pressao dos pneus", "pressao fria", "qual composto", "qual pneu estou", "que pneu estou")):
            return RoutedExecution(handled=True, reply=spoken.pressure_reply(state))
        if any(p in norm for p in ("balanco de freio", "brake bias", "qual meu brake bias", "qual o balanco")):
            bias = state.diagnostics.brake_bias_pct
            if bias is not None:
                return RoutedExecution(handled=True, reply=f"Balanço de freio em {spoken.decimal(bias, 1)} por cento.")
            return RoutedExecution(handled=True, reply="Ainda não tenho o balanço de freio.")

        if any(
            p in norm
            for p in (
                "qual minha melhor volta",
                "qual a minha melhor volta",
                "minha melhor volta",
                "qual foi minha ultima volta",
                "qual minha ultima volta",
                "qual a minha ultima volta",
            )
        ):
            if "ultima" in norm and "melhor" not in norm:
                return RoutedExecution(
                    handled=True,
                    reply=f"Sua última volta foi {_spoken_lap_time(state.timing.last_lap_time_sec)}.",
                )
            return RoutedExecution(
                handled=True,
                reply=f"Sua melhor volta pessoal é {_spoken_lap_time(state.timing.best_lap_time_sec)}.",
            )

        return RoutedExecution(handled=False, reply="")
