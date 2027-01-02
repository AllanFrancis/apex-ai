"""Leitura de frases de box: o que e pergunta, o que foi pedido, o que foi negado e o que fica como esta.

Recebe o texto normalizado (minusculas, sem acento) AINDA com pontuacao: a virgula muda o sentido
de "nao, troca os pneus".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

LITERS_PER_GALLON = 3.785411784

_PUNCT = r"(?:[,.;:!?]+(?!\d)|(?<!\d)[,.;:!?]+)"
_NUMBER = r"(?<![\d.,])\d+(?:[.,]\d+)?"
_INFINITIVE = r"(?:trocar|colocar|abastecer|reabastecer|botar|marcar|desmarcar|mudar|usar|limpar|tirar)"
_IMPERATIVE = (
    r"(?:troca(?!\s+d[eo]s?\b)|troque|coloca|coloque|poe|ponha|bota|bote|abastece|abasteca|reabastece|marca|marque|"
    r"desmarca|desmarque|tira|tire|remove|remova|limpa|limpe|ativa|ative|desativa|desative|cancela|cancele|"
    r"deixa|deixe|mantem|mantenha|prepara|prepare|adiciona|adicione|seleciona|usa|use|muda|mude|liga|desliga|"
    r"conserta|programa|programe|faz(?!\s+sentido)|faca)\b"
)

# --- Perguntas -----------------------------------------------------------------------------------

_LEAD_IN = r"^(?:(?:e|mas|entao|ai|agora|ja|depois|so|apenas|somente|nao|por\s+favor|box|chefe)\s+)*"
_ORDER_RE = re.compile(_LEAD_IN + _IMPERATIVE)
_STRONG_QUESTION_RE = re.compile(
    r"\b(?:devo|deveria|deveriamos|sera\s+que|quant[oa]s?|qual|quais|vale\s+a\s+pena|compensa|por\s+que|"
    r"voce\s+acha|o\s+que|nao\s+sei|da\s+tempo|acabei\s+de|recomend\w+|aconselha|sugere|falta\s+muito|"
    r"que\s+(?:volta|hora|momento))\b"
    r"|(?<!\btem\s)\b(?:se|como|quando|onde)\s+(?:(?:eu|e|a\s+gente|que|pra|para|vou|vamos|posso|preciso|nao|for|faco|faz|bom|melhor)\s+)*" + _INFINITIVE + r"\b"
    r"|(?<!\btem\s)\b(?:como|quando)\s+(?:(?:eu|se|que|a\s+gente)\s+)*(?:troc[ao]|coloc[ao]|abastec[eo]|marc[ao])\b"
    r"|\bme\s+(?:avisa|lembra)\b"
    r"|\b(?:da\s+(?:pra|para)|consigo|conseguimos)\s+(?:ir|terminar|chegar|correr|ficar|completar|acabar|aguentar|ganhar|fazer|segurar|parar|economizar)\b"
    r"|^(?:e\s+)?quem\b"
    r"|^(?:(?:e|mas|entao)\s+)*da\s+(?:pra|para)\s+" + _INFINITIVE + r"\b"
    r"|^(?:eu\s+)?(?:tem|temos|tenho)\s+(?:combustivel|gasolina)\b"
    r"|\d\s*(?:l|litros?)\s+(?:da|dao|chegam?|bastam?|aguentam?|duram?)\b"
)
# So valem com interrogacao: sem ela, "preciso trocar os pneus" e pedido.
_WEAK_QUESTION_RE = re.compile(
    r"^(?:(?:e|mas|entao|ai|agora|eu|ja)\s+)*(?:preciso|precisa|precisamos|posso|podemos|vou|vamos|vai|tenho|temos|"
    r"tem(?!\s+como)|melhor|seria|quando|como|onde|faz\s+sentido|adianta|"
    r"troco|coloco|abasteco|boto|marco)\b"
    r"|^e\b|\b(?:chegam?|bastam?|aguentam?|duram?|suficientes?|hora\s+de|termino|chego|completo|consigo)\b"
    # "o combustivel pro final ta ok?", "combustivel pra terminar a corrida da?"
    r"|\b(?:ta|esta|tao|estao)\s+(?:ok|bom|boa|bons|certo|certa|suficiente)$|\b(?:da|deu|vai\s+dar)$"
)
_CLAUSE_SPLIT_RE = re.compile(
    r"(" + _PUNCT + r"|\s+(?:e|mas)\s+(?=(?:(?:ja|entao|agora|depois|so)\s+)*" + _IMPERATIVE
    + r"|(?:quant[oa]s?|qual|quais|devo|sera\s+que|o\s+que)\b))"
)


# "vou trocar os pneus, ta?" e pedido com confirmacao no fim, nao pergunta
_TAG_QUESTION_RE = re.compile(
    r"(?<!\bta)(?<!\besta)(?<!\btao)(?<!\bestao)[,\s]+(?:ta(?:\s+bom)?|ok|okay|beleza|certo|pode\s+ser|combinado|por\s+favor|fechou|valeu|ne)\s*\?"
)
_QUESTION_THEN_ORDER_RE = re.compile(
    r"\b(?:quant[oa]s?|qual|quais)\s+(?P<middle>\w+(?:\s+\w+)+?)\s+"
    r"(?=(?:troca(?!\s+d[eo]s?\b)|coloca|bota|poe|abastece|marca|desmarca|limpa|tira|cancela)\b)"
)
_SUBORDINATE_RE = re.compile(r"\b(?:se|que|quem|quando|com|devo|como)\b|\b(?:eu|voce|ele|gente|a|o|da|de|nao|e)$")


def _split_run_on_question(m: re.Match[str]) -> str:
    """ "qual a minha posicao coloca 30 litros": a fala transcrita chega sem a virgula."""
    return m.group(0) if _SUBORDINATE_RE.search(m.group("middle")) else m.group(0).rstrip() + ", "


def drop_questions(text: str) -> str:
    """Devolve so os trechos que nao sao pergunta, com a pontuacao original."""
    text = _QUESTION_THEN_ORDER_RE.sub(_split_run_on_question, _TAG_QUESTION_RE.sub(".", text))
    parts = _CLAUSE_SPLIT_RE.split(text)
    clauses = [c.strip() for c in parts[0::2]]
    delims = parts[1::2] + [""]
    is_question = [False] * len(clauses)
    start = 0
    while start < len(clauses):
        end = start
        while end < len(clauses) - 1 and not re.search(r"[.?!;]", delims[end]):
            end += 1
        asked = "?" in delims[end]
        inside = False
        for i in range(start, end + 1):
            if _ORDER_RE.search(clauses[i]):
                inside = False
            elif _STRONG_QUESTION_RE.search(clauses[i]) or (asked and _WEAK_QUESTION_RE.search(clauses[i])):
                inside = True
                # "com 20 litros, quantas voltas da?": a condicao faz parte da pergunta
                if i > start and re.match(r"(?:com|se|sem|\w+ndo)\b", clauses[i - 1]):
                    is_question[i - 1] = True
            is_question[i] = inside
        start = end + 1
    return "".join(f"{c}{d} " for c, d, q in zip(clauses, delims, is_question) if not q).strip()


# --- Pedido, recusa e ressalva -------------------------------------------------------------------

_WIPE = r"(?:limpa|limpar|limpe|limpando)\b"
_OFF = (
    r"(?:desmar(?:c|qu)\w*|tira|tirar|tire|retira|retirar|retire|remove|remover|remova|cancela|cancelar|cancele|"
    r"desativ\w+|desabilit\w+|dispens\w+|desliga|desligar|desligue|zera|zerar)\b"
)
_HOLD = r"(?:deixa|deixar|deixe|mantem|manter|mantenha)\b"
_UNTOUCHED = r"(?:mexe|mexer|mexa|altera|alterar|toca|tocar)\b"
_TIRE_VERB = (
    r"(?:faz\s+a\s+troca|fazer\s+a\s+troca|trocar|troco|troque|coloca|colocar|coloco|coloque|poe|ponha|"
    r"bota|botar|bote|muda|mudar|mude|marca|marcar|marque|seleciona|selecionar|prepara|preparar|prepare|"
    r"adiciona|adicionar|adicione|programa|programar|programe)\b"
)
_VERB = r"(?:usa|usar|use|ativa|ativar|ative|ativando|liga|ligar|ligue|faz|fazer|faca)\b"
_AXLE = r"(?:dianteir[oa]s?|traseir[oa]s?|esquerd[oa]s?|direit[oa]s?|d[ae]\s+frente|de\s+tras)\b"
_WINDSHIELD = r"(?:para-?\s?brisas?|vidro|tearoff)\b"
_REPAIR = r"(?:fast\s+repair|reparo\s+rapido|conserto\s+rapido|conserta\s+o\s+carro)\b"
_TIRES = r"(?:pneus?|slicks?)\b(?:\s+(?:do\s+lado\s+)?" + _AXLE + r")*"
_FUEL = r"(?:combustivel|gasolina|fuel|abastecimento|reabastecimento)\b"
_REFUEL = r"(?:re)?abastec\w+"
_INFO = (
    r"(?:como|desgaste|pressao|calibragem|psi|kpa|libras|temperatura|estado|condicao|vida|estrategia|sobre|saber|ver|"
    r"mostra|mostrar|abre|abrir|exibe|exibir|oculta|ocultar|esconde|esconder|overlays?|overlands?|ubers?|mapa|"
    r"painel|tela|aba|mini|combustivel\s+flutuante|poupa\w*|economiz\w+|cuid\w+|aquec\w+|esquent\w+|preserv\w+|acab\w+)\b"
)
# "Nao" e "sem" so recusam diante de verbo ou servico de box; "nao deu tempo", "nao tenho combustivel"
# e "sem dano" sao relato e nao valem para o que vem depois.
_REFUSAL_AHEAD = (
    r"(?=\s+(?:(?:quero|queria|querer|vou|vai|vamos|precisa|preciso|precisar|precisamos|e|era|mais|pra|para|pode|"
    r"mesmo|agora|nenhum|nenhuma|so|apenas|a|o|os|as|um|uma|esse|essa|esses|essas|meu|meus|no|na|nos|"
    r"quatro|dois|d[eoa]s?(?=\s+(?:pneu|reparo|para|vidro|combust|gasolin|abastec|limpeza))|d[ea](?=\s+troca))\s+)*"
    r"(?:" + "|".join((_WIPE, _OFF, _HOLD, _UNTOUCHED, _TIRE_VERB, _VERB, r"troca\b", r"limpeza\b", _WINDSHIELD, _REPAIR,
                       _TIRES, _FUEL, _REFUEL, _INFO, _AXLE, r"\d", r"[,.;:!?]")) + r"))"
)
_TOKEN_RE = re.compile(
    r"(?P<relative>\b(?:tira|tirar|tire|retira|diminui|diminuir|reduz|reduzir)\s+(?:mais\s+|uns\s+)?\d+(?:[.,]\d+)?\s*(?:l|litros?)\b"
    # "coloca mais 5 litros", "20 litros a mais", "aumenta o combustivel em 5 litros": soma ao que ja esta marcado
    r")|(?P<more>\bmais\s+(?:uns\s+)?" + _NUMBER + r"\s*(?:l|litros?)\b|" + _NUMBER + r"\s*(?:l|litros?)\s+a\s+mais\b"
    # so com "em": "aumenta para 50 litros" diz o total
    r"|\b(?:aument\w+|acrescent\w+|sobe|subir|suba|diminu\w+|reduz\w*)\s+(?:(?!e\b|" + _IMPERATIVE + r")\w+\s+){0,3}?em\s+"
    + _NUMBER + r"\s*(?:l|litros?)\b)"
    # "desliga o auto fuel": a funcao, nao o servico
    r"|(?P<feature>\b(?:auto\s*-?\s*fuel|(?:re)?abastecimento\s+automatico|combustivel\s+automatico)\b)"
    # "to sem combustivel", "vou ficar sem pneu": relato de falta
    r"|(?P<lack>\b(?:to|tou|estou|tava|estava|fiquei|vou\s+ficar)\s+(?:quase\s+)?sem\b)"
    r"|(?P<limit>\bnao\s+(?:\w+\s+){0,2}(?:mais\s+(?:do\s+)?(?:que|de)|passa\s+de)\s+(?=\d))"
    r"|(?P<affirm>\bnao\s+(?:deixa|deixe)\s+de\b)"
    r"|(?P<worry>\bnao\s+(?:\w+\s+){0,3}?(?:parar|paro|ficar|fico|sair|saio|sai|ir|correr|terminar|chegar|chego)\s+sem\b)"
    r"|(?P<stop>\b(?:deixa|deixe|para|pare)\s+de\s+(?=" + _INFINITIVE + r"))"
    r"|(?P<not_only>\bnao\s+so\b)"
    r"|(?P<late_no>\bnao\b(?=\s*(?:[,.;:!?]|$)|\s+(?:quatro\s+pneus|\d)))"
    r"|(?P<not_needed>\bnao\s+(?:precisa|quero|vai|e\s+necessario)(?:\s+(?:limpar|trocar|mexer|marcar|usar))?(?=\s*(?:[,.;:!?]|$)))"
    r"|(?P<nor>\bnem\b)"
    r"|(?P<neg>\b(?:(?:nao|nunca|sem)\b" + _REFUSAL_AHEAD + r"|(?:nenhum|nenhuma|nada\s+de|em\s+vez\s+d[eoa]s?)\b))"
    r"|(?P<report>\b(?:nao|nunca|sem)\b)"
    r"|(?P<flip>\b(?:tudo\s+(?:menos|fora)|exceto|(?<!\bou\s)menos(?=\s+(?:o|os|a)\s))\b)"
    r"|(?P<only>\b(?:apenas|somente|unicamente|so|mas|porem)\b)"
    r"|(?P<untouched>\b" + _UNTOUCHED + r")"
    r"|(?P<wipe>\b" + _WIPE + r")"
    r"|(?P<off>\b" + _OFF + r")"
    r"|(?P<hold>\b" + _HOLD + r")"
    r"|(?P<tire_verb>(?<!\ba\s)(?<!\bda\s)(?<!\bde\s)(?<!\buma\s)\btroca\b|\b" + _TIRE_VERB + r")"
    r"|(?P<verb>\b" + _VERB + r")"
    r"|(?P<want>\b(?:quero|queria|preciso)\b(?!\s+que\b))"
    r"|(?P<may>\b(?:vou|vamos|pode|poderia|consegue)\b)"
    r"|(?P<info>\b" + _INFO + r")"
    r"|(?P<liters>" + _NUMBER + r"\s*(?:l|lt|litros?|gal|galao|galoes)\b)"
    r"|(?P<fresh>\bcom\b|(?<!\bos\s)\b(?:quatro|4)(?=\s+pneus\b)|"
    r"\b(?=(?:combustivel|gasolina)\s+(?:ate|pro|pra|para)\s+(?:o\s+)?(?:fim|final|terminar|acabar)\b))"
    r"|(?P<windshield>\b" + _WINDSHIELD + r")"
    r"|(?P<repair>\b" + _REPAIR + r")"
    r"|(?P<tires>\b" + _TIRES + r")"
    r"|(?P<axle>\b" + _AXLE + r")"
    r"|(?P<fuel>\b" + _FUEL + r")"
    r"|(?P<refuel>\b" + _REFUEL + r")"
    r"|(?P<whole>\b(?:tudo|box|pit|servicos?|selecoes)\b)"
    r"|(?P<punct>" + _PUNCT + r")"
)
# "coloca 30 litros, os pneus estao bons": citar o estado nao e pedir
_STATEMENT_RE = re.compile(
    r"\s+(?:ja\s+|ainda\s+)?(?:ta|tao|esta|estao|sao|vao|foram|ficaram|aguentam?|duram?|acab\w+|gast\w+|bons|bom|ok|otimos)\b"
)
_SERVICE_OF = {
    "windshield": "windshield",
    "repair": "repair",
    "tires": "tires",
    "fuel": "fuel",
    "refuel": "fuel",
    "liters": "fuel",
}
_NAMED = {*_SERVICE_OF, "axle"}
_NEG_HELPERS_RE = re.compile(r"\b(?:quero|vou|vai|precisa|preciso|mais|e|pra|para)\b")

_ASKED, _KEPT, _REFUSED, _IGNORED = 1, 0, -1, None


def _axles_in(text: str) -> set[str]:
    sides = {"front": r"dianteir|frente", "rear": r"traseir|tras\b", "left": r"esquerd", "right": r"direit"}
    return {side for side, pattern in sides.items() if re.search(pattern, text)}


@dataclass(slots=True)
class BoxPhrase:
    asked: str = ""  # trechos pedidos, sem pontuacao
    asked_or_held: str = ""  # idem, mais o que veio sob "deixa"/"mantem"
    refused: set[str] = field(default_factory=set)
    kept: set[str] = field(default_factory=set)
    held_services: set[str] = field(default_factory=set)
    refused_axles: set[str] = field(default_factory=set)  # "nao troca os dianteiros"
    excepted_axles: set[str] = field(default_factory=set)  # "os quatro pneus, menos os dianteiros"
    unmarked_axles: set[str] = field(default_factory=set)  # "tira os pneus dianteiros": so esse eixo sai
    wants_tires: bool = False
    reported_fuel: bool = False  # a frase trazia um relato de litros, ja retirado


@dataclass(slots=True)
class _Piece:
    text: str
    polarity: int | None
    held: bool
    service: str | None
    tire_intent: bool
    axles: set[str] = field(default_factory=set)
    excepted: bool = False
    tire_axles: set[str] = field(default_factory=set)  # eixo dito junto de "pneus"


class _Scanner:
    """Quem governa cada servico: o ultimo verbo, negacao ou ressalva dito antes dele."""

    def __init__(self) -> None:
        self.polarity = _ASKED
        self.negation_open = False  # "nao" ainda sem verbo
        self.lasting = False  # "desmarca A, B e C" segue pela lista; "sem A, B" acaba na virgula
        self.object_open = False  # recusa ainda sem o servico
        self.verb_open = False  # verbo de pedido ainda sem o servico
        self.excepting = False  # depois de "menos"
        self.held = False
        self.ignoring = False
        self.wiping = 0  # "limpa": 1; "nao limpa": -1
        self.tire_intent = False

    def _govern(self, polarity: int | None, *, tire_intent: bool = False, held: bool = False) -> None:
        self.polarity = polarity
        self.negation_open = False
        self.lasting = False
        self.excepting = False
        self.object_open = polarity != _ASKED
        self.verb_open = polarity == _ASKED and tire_intent
        self.ignoring = False
        self.wiping = 0
        self.tire_intent = tire_intent
        self.held = held

    def _ends_at_pause(self, previous_kind: str | None, gap: str) -> bool:
        if previous_kind == "report":
            return True  # "sem dano, quatro pneus"
        if self.negation_open:
            return bool(_NEG_HELPERS_RE.sub("", gap).strip())
        return self.polarity == _REFUSED and not self.object_open and not self.lasting

    def step(self, kind: str, previous_kind: str | None, gap: str) -> None:
        if kind in ("neg", "stop", "not_needed"):
            self._govern(_REFUSED)
            self.negation_open = True
        elif kind == "nor":
            # "nao mexe nos pneus nem no combustivel": continua a recusa ou a ressalva anterior
            self._govern(_KEPT if self.polarity == _KEPT else _REFUSED)
            self.negation_open = True
        elif kind in ("report", "worry", "lack", "feature"):
            self._govern(_IGNORED)
            self.negation_open = kind == "worry"
        elif kind in ("limit", "affirm", "not_only"):
            self._govern(_ASKED, tire_intent=True)
        elif kind == "hold" and self.negation_open:
            pass  # "nao deixa trocar": quem fecha a negacao e o verbo seguinte
        elif kind in ("tire_verb", "verb", "refuel", "hold"):
            if self.negation_open:
                self.negation_open = False
                if self.polarity == _KEPT:
                    self.polarity = _REFUSED  # "nao tira o vidro nem troca os pneus"
            else:
                self._govern(_ASKED, tire_intent=kind == "tire_verb", held=kind == "hold")
        elif kind in ("off", "wipe"):
            negated = self.negation_open
            self._govern(_KEPT if negated else _REFUSED)
            self.lasting = True
            if kind == "wipe":
                self.wiping = -1 if negated else 1
        elif kind == "untouched" and self.negation_open:
            self._govern(_KEPT)
        elif kind == "only" and not self.object_open:
            self._govern(_ASKED, tire_intent=True)
        elif kind == "flip":
            self._govern(_REFUSED if self.polarity == _ASKED else _KEPT)
            self.excepting = True
        elif kind == "want" and not self.negation_open:
            self._govern(_ASKED, tire_intent=True)
        elif kind == "may" and not self.negation_open and not self.ignoring:
            self._govern(_ASKED)
        elif kind == "info":
            self.ignoring = True
        elif kind in ("relative", "more"):
            self._govern(_ASKED)
            self.ignoring = True
        elif kind == "whole":
            self.object_open = False
            self.wiping = 0
        elif kind == "punct" and self._ends_at_pause(previous_kind, gap):
            self._govern(_ASKED)
        elif kind == "windshield" and self.wiping:
            self._govern(_ASKED if self.wiping > 0 else _REFUSED)
        elif kind in ("liters", "fresh"):
            if self.polarity != _ASKED and not self.object_open and (kind == "fresh" or previous_kind != "refuel"):
                self._govern(_ASKED, tire_intent=kind == "fresh")  # "sem pneu, 30 litros"
            if kind == "liters":
                self.ignoring = False
                self.held = False
        if kind in _SERVICE_OF:
            self.object_open = False
            self.verb_open = False
            self.negation_open = False


def read_box_phrase(text: str) -> BoxPhrase:
    """Separa a frase (ja sem perguntas) em pedido, recusa e o que deve ficar como esta."""
    tokens = list(_TOKEN_RE.finditer(text))
    pieces = [_Piece(text[: tokens[0].start()] if tokens else text, _ASKED, False, None, False)]
    scan = _Scanner()
    previous: str | None = None
    last_named = False
    for i, tok in enumerate(tokens):
        kind = str(tok.lastgroup)
        body = text[tok.start() : tokens[i + 1].start() if i + 1 < len(tokens) else len(text)]
        if kind == "late_no":
            # "os pneus nao, so combustivel" nega o que veio antes; "nao, troca os pneus" e so correcao
            if previous not in _NAMED:
                pieces.append(_Piece("", _IGNORED, False, None, False))
                previous = kind
                continue
            _refuse_last(pieces)
            pieces.append(_Piece("", _IGNORED, False, None, False))
            previous = kind
            continue
        if kind == "not_needed" and (previous in _NAMED or (last_named and not tok.group(0).endswith("ar"))):
            _refuse_last(pieces)  # "reparo rapido nao precisa"
            pieces.append(_Piece("", _IGNORED, False, None, False))
            previous = kind
            continue
        gap = text[tokens[i - 1].end() : tok.start()] if i else ""
        stated = (
            kind in ("tires", "axle") and not scan.verb_open and not scan.object_open
            and _STATEMENT_RE.match(text, tok.end()) is not None
        )
        scan.step(kind, previous, gap)
        if kind == "not_only":
            body = body[len(tok.group(0)) :]  # o "so" daqui nao e exclusividade
        # "nao so os dianteiros, troca os quatro pneus"
        ignored = scan.ignoring or stated or (kind == "axle" and previous == "not_only")
        pieces.append(
            _Piece(
                body,
                _IGNORED if ignored else scan.polarity,
                scan.held,
                None if ignored else _SERVICE_OF.get(kind),
                scan.tire_intent or re.match(r"\s+sim\b", text[tok.end() :]) is not None,
                _axles_in(tok.group(0)) if kind == "axle" and not ignored else set(),
                excepted=scan.excepting,
                tire_axles=_axles_in(tok.group(0)) if kind == "tires" and not ignored else set(),
            )
        )
        last_named = kind in _NAMED or (kind == "punct" and previous in _NAMED)
        previous = kind

    phrase = BoxPhrase()
    phrase.asked = _join(p.text for p in pieces if p.polarity == _ASKED and not p.held)
    phrase.asked_or_held = _join(p.text for p in pieces if p.polarity == _ASKED)
    refused_tires = [p for p in pieces if p.polarity == _REFUSED and p.service == "tires"]
    if refused_tires and all(p.tire_axles for p in refused_tires):
        phrase.unmarked_axles = set().union(*(p.tire_axles for p in refused_tires))
    for p in pieces:
        if p.polarity == _REFUSED:
            (phrase.excepted_axles if p.excepted else phrase.refused_axles).update(p.axles)
            if phrase.unmarked_axles:
                phrase.unmarked_axles.update(p.axles)
        if p.service is None:
            continue
        if p.polarity == _REFUSED:
            phrase.refused.add(p.service)
        elif p.polarity == _KEPT:
            phrase.kept.add(p.service)
        elif p.polarity == _ASKED and p.held:
            phrase.held_services.add(p.service)
        elif p.service == "tires" and p.tire_intent:
            phrase.wants_tires = True
    return phrase


def _refuse_last(pieces: list[_Piece]) -> None:
    named = next((p for p in reversed(pieces) if p.service or p.axles), None)
    if named is not None:
        named.polarity = _REFUSED
        named.excepted = True


def _join(texts) -> str:
    return re.sub(r"\s+", " ", re.sub(_PUNCT, " ", " ".join(texts))).strip()


def ends_as_question(text: str) -> bool:
    """ "tira o radar?" e pergunta; "tira o radar, ta?" e pedido com confirmacao no fim."""
    return _TAG_QUESTION_RE.sub(".", text).rstrip().endswith("?")


def wheels_of(axles: set[str]) -> list[str]:
    """Rodas de um eixo, de um lado ou do cruzamento dos dois: {"front", "left"} e so a dianteira esquerda."""
    axis, side = axles & {"front", "rear"}, axles & {"left", "right"}
    wheels = {"lf": ("front", "left"), "rf": ("front", "right"), "lr": ("rear", "left"), "rr": ("rear", "right")}
    return [w for w, (a, s) in wheels.items() if (not axis or a in axis) and (not side or s in side)]


def wheels_by_stretch(asked: str) -> list[str] | None:
    """ "os traseiros e o dianteiro esquerdo": cada trecho e lido sozinho e as rodas se somam.

    Devolve None quando a frase nao junta trechos assim ("dianteiro e traseiro esquerdos" divide o lado).
    """
    stretches = [s for s in re.split(r"\s+e\s+", asked) if _axles_in(s)]
    if len(stretches) < 2:
        return None
    found: set[str] = set()
    for stretch in stretches:
        axles = _axles_in(stretch)
        axis, side = axles & {"front", "rear"}, axles & {"left", "right"}
        if len(axis) > 1 or len(side) > 1:
            return None
        whole_axle = re.search(r"\b(?:(?:dianteir|traseir|esquerd|direit)[oa]s|frente|tras)\b", stretch)
        if not (axis and side) and not whole_axle:
            return None
        found.update(wheels_of(axles))
    return [w for w in ("lf", "rf", "lr", "rr") if w in found]


def mentions_service(text: str) -> bool:
    return any(m.lastgroup in _NAMED for m in _TOKEN_RE.finditer(text))


# --- Litros --------------------------------------------------------------------------------------

_OTHER_UNIT = r"(?![.,]?\d)(?!\s*(?:voltas?|minutos?|segundos?|pneus?|psi|kpa|%|por\s+cento))"
_FUEL_UNIT_RE = re.compile(r"(" + _NUMBER + r")\s*(l|lt|litros?|gal|galao|galoes)\b")
_FUEL_BARE_RE = re.compile(
    r"\b(?:(?:re)?abastec\w+|combustivel|gasolina)\s+(?:de\s+|com\s+|so\s+|apenas\s+)?(" + _NUMBER + r")\b" + _OTHER_UNIT
)
_FUEL_BARE_VERB_RE = re.compile(r"\b(?:coloca|colocar|poe|bota|botar|marca|marcar)\s+(" + _NUMBER + r")\b" + _OTHER_UNIT)


# Relato nao e pedido: "tenho 12 litros", "gastando 3 litros por volta", "o lider colocou 40 litros"
_REPORT_VERB = (
    r"(?:tenho|temos|tem|(?:to|tou|estou|ta|esta|tava|estava|estamos)\s+com|sobr(?:a|am|ou|aram|ando)|"
    r"rest(?:a|am|ou|aram|ando)|gast\w+|consum\w+(?:\s+(?:medio|atual))?(?:\s+(?:e|ta|esta|foi|era))?|"
    r"falt(?:a|am|ou|aram|ando)|colocou|colocaram|botou|botaram|"
    r"abasteceu|abasteceram|usou|usei|usaram)"
)
_FUEL_REPORT_RE = re.compile(
    # O numero e o objeto do verbo: entre os dois so cabe "so", "uns", "de"...; virgula ou outro substantivo abre pedido
    r"\b" + _REPORT_VERB + r"\s+(?:(?:so|apenas|ainda|ja|uns|quase|de|cerca\s+de|mais\s+de|menos\s+de)\s+){0,2}"
    + _NUMBER + r"\s*(?:l|lt|litros?|gal|galao|galoes)\b(?:\s+de\s+(?:combustivel|gasolina)\b)?"
    r"|" + _NUMBER + r"\s*(?:l|lt|litros?)\s+(?:por|a\s+cada|pra\s+cada|para\s+cada)\s+volta\b"
)


def drop_fuel_reports(orders: str) -> str:
    """Tira da frase, ainda com pontuacao, os litros que so relatam o tanque, o consumo ou a parada de outro."""
    return re.sub(r"\s+", " ", _FUEL_REPORT_RE.sub(" ", orders)).strip()


def asks_relative_fuel(orders: str) -> bool:
    """ "coloca mais 5 litros": a conta depende do que ja esta marcado, e a frase inteira fica para a IA."""
    return any(m.lastgroup == "more" for m in _TOKEN_RE.finditer(orders))


def read_liters(asked: str, *, about_fuel: bool = False) -> float | None:
    """Quantidade pedida, em litros. `about_fuel` aceita "coloca 40" quando a frase ja falou de litros."""
    m = _FUEL_UNIT_RE.search(asked)
    if m:
        amount = float(m.group(1).replace(",", "."))
        return round(amount * LITERS_PER_GALLON, 1) if m.group(2).startswith("gal") else amount
    m = _FUEL_BARE_RE.search(asked) or (_FUEL_BARE_VERB_RE.search(asked) if about_fuel else None)
    return float(m.group(1).replace(",", ".")) if m else None


_UNITS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9}
_TEENS = {
    "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16,
    "dezasseis": 16, "dezessete": 17, "dezassete": 17, "dezoito": 18, "dezenove": 19, "dezanove": 19,
}  # fmt: skip
_TENS = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90}
_SPOKEN_NUMBER = (
    r"\b(?:(?P<round>cem)|(?:(?P<hundred>cento)\s+e\s+)?(?:(?P<tens>" + "|".join(_TENS) + r")(?:\s+e\s+(?P<tens_unit>"
    + "|".join(_UNITS) + r"))?|(?P<teens>" + "|".join(_TEENS) + r")|(?P<unit>" + "|".join(_UNITS) + r")))"
)
_SPOKEN_LITERS_RE = re.compile(_SPOKEN_NUMBER + r"(?=\s+litros?\b)")
_SPOKEN_PERCENT_RE = re.compile(_SPOKEN_NUMBER + r"(?=\s+por\s+cento\b)")
_MAX_SPOKEN_LITERS = 150
# "trinta virgula cinco litros", "quinhentos e vinte e cinco litros": so o fim de um numero maior nao e o numero
_NUMBER_BEFORE_RE = re.compile(
    r"(?:\b(?:virgula|ponto|mil|cem|cento|\w+entos|" + "|".join([*_TENS, *_TEENS, *(u for u in _UNITS if u not in ("um", "uma"))])
    + r")|\d)(?:\s+e)?\s+$"
)


def _spoken_liters(m: re.Match[str]) -> str:
    if _NUMBER_BEFORE_RE.search(m.string[: m.start()]):
        return m.group(0)
    if m.group("round"):
        return "100"
    value = (
        (100 if m.group("hundred") else 0) + _TENS.get(m.group("tens") or "", 0) + _UNITS.get(m.group("tens_unit") or "", 0)
        + _TEENS.get(m.group("teens") or "", 0) + _UNITS.get(m.group("unit") or "", 0)
    )
    return str(value) if value <= _MAX_SPOKEN_LITERS else m.group(0)


def fix_spoken_percent(text: str) -> str:
    """ "sessenta e cinco por cento" vira "65 por cento"."""
    return _SPOKEN_PERCENT_RE.sub(_spoken_liters, text)


def fix_spoken_numbers(text: str) -> str:
    """ "trinta litros" vira "30 litros", "30 virgula 5" vira "30,5" e "30 nao 40 litros" vira "40 litros"."""
    text = _SPOKEN_LITERS_RE.sub(_spoken_liters, text)
    text = re.sub(r"(\d)\s+(?:virgula|ponto)\s+(\d)", r"\1,\2", text)
    text = re.sub(r"\b(\d{1,3})\.(\d{3})\b", r"\1\2", text)  # "1.000 litros"
    # "30 litros nao 40": a correcao herda a unidade
    text = re.sub(
        _NUMBER + r"\s*(?:l|litros?)\s*,?\s+nao,?\s+(" + _NUMBER + r")\b(?!\s*(?:l|litros?|gal\w*|pneus?)\b)", r"\1 litros", text
    )
    return re.sub(_NUMBER + r"\s*,?\s+nao,?\s+(?=\d)", "", text)
