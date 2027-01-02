"""Pedido do piloto -> linhas do menu de box do Le Mans Ultimate (box/lmu-altera-o-menu e box/lmu-desfazer-menu).

So escolhe entre as opcoes que o menu lido na hora oferece. Um item do pedido que nao da derruba o pedido de box inteiro:
melhor nada mudar do que o piloto entrar no box com metade do que pediu.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import math
import re
from typing import TYPE_CHECKING, Any
import unicodedata

from src.actions import spoken
from src.telemetry.lmu_local_api import MENU_UNREAD, NOT_DRIVING, LMULocalApi, MenuError, MenuOptions

if TYPE_CHECKING:
    from src.actions.command_router import CommandAction

ENERGY, FUEL = "VIRTUAL ENERGY:", "FUEL:"
WHEEL_ROWS = {"lf": "FL TIRE:", "rf": "FR TIRE:", "lr": "RL TIRE:", "rr": "RR TIRE:"}
# Nome falado -> como ele aparece no menu, em portugues e em ingles
_COMPOUNDS = {"medio": ("medio", "medium"), "macio": ("macio", "soft"), "duro": ("duro", "hard"),
              "wet": ("molhado", "chuva", "wet", "rain")}
_COMPOUND_LABELS = {"medio": "médio", "macio": "macio", "duro": "duro", "wet": "de chuva"}
_COMPOUND_NAMES = {"med": "medio", "mac": "macio", "dur": "duro"}
_NEW_RE = re.compile(r"^(?:novos?|new)\b")

NEEDS_PERCENT = "Este carro abastece por energia virtual: peça em por cento, como 'coloca 60 por cento de energia'."
NO_ENERGY = "Este carro não tem energia virtual: peça em litros, como 'coloca 40 litros'."
NO_FINISH = "Até o fim da corrida eu faço a conta, mas não marco sozinho: peça o número, como 'coloca 60 por cento de energia'."
NO_SERVICE = "O Le Mans Ultimate não tem esse serviço no menu de box, então não mudei nada."
NO_ROW = "O menu de box deste carro não tem essa opção, então não mudei nada."
WHICH_COMPOUND = "Diga o composto, como 'troca os quatro pneus por médios': o menu tem mais de um."
NO_COMPOUND = "O menu de box não oferece esse pneu agora, então não mudei nada."
NO_GALLONS = "O menu de box está em galões e eu só marco em litros: marque no próprio jogo."
UNCLEAR_ENERGY = "Não entendi a parte da energia, então não mudei nada no box: peça como 'coloca 60 por cento de energia'."
NOT_MARKED = "No Le Mans Ultimate eu só marco energia, litros e pneus, então não mudei nada no box: o resto é no menu do jogo."
ONE_COMPOUND = "Eu marco um composto por vez, então não mudei nada no box: peça um, como 'coloca pneus médios na frente'."
CHANGED_BY_HAND = "Não desfiz o box: ele já não está como eu deixei."
RESTORED = "box como estava"
RESTORE_UNSEEN = "Não consegui confirmar que o box voltou: confira no menu do jogo."
CAN_RETRY = (MENU_UNREAD, NOT_DRIVING, RESTORE_UNSEEN)

# O trecho inteiro tem de ser a ordem: "ele colocou 60 por cento de energia" e relato, e nao pode mexer no box
_LEAD = r"(?:(?:por favor|entao|agora|ai|e|ok|beleza|certo|apenas|so|somente|pode)\s+)*"
_SET_VERB = r"(?:coloca(?:r)?|coloque|poe|ponha|bota(?:r)?|bote|marca(?:r)?|marque|deixa(?:r)?|deixe|muda(?:r)?|mude|ajusta(?:r)?|ajuste|abastece(?:r)?|abasteca)"
_TAIL = r"(?:\s+(?:no|do|pro|para o|na|pra)\s+(?:proxim[oa]\s+)?(?:box|pit|menu|parada))?(?:\s+por favor)?"
_NUMBER = r"(\d+(?:[.,]\d+)?)"
_ENERGY_ORDER_RES = (
    re.compile(_LEAD + r"(?P<verb>" + _SET_VERB + r"\s+(?:so\s+)?)?" + _NUMBER + r"\s*(?:%|por cento)\s*(?:de |da |na )?energia(?: virtual)?" + _TAIL),
    re.compile(
        _LEAD + r"(?P<verb>" + _SET_VERB + r"\s+(?:so\s+)?)?(?:a\s+)?energia(?: virtual)?\s+(?:(?:em|pra|para|a|de|com)\s+)?"
        + _NUMBER + r"\s*(?:%|por cento)?" + _TAIL
    ),
)
_ENERGY_ZERO_RE = re.compile(
    _LEAD + r"(?:zera(?:r)?|zere|tira(?:r)?|tire|limpa(?:r)?|limpe|desmarca(?:r)?|desmarque|remove(?:r)?|remova)\s+(?:toda\s+)?(?:a\s+)?energia(?: virtual)?" + _TAIL
)
_ANY_ORDER_RE = re.compile(_LEAD + r"(?:" + _SET_VERB + r"|troca(?:r)?|troque)\b")
_TIRES_TOO_RE = re.compile(r"(?:(?:os|quatro|4)\s+)*pneus?(?:\s+(?:nov\w+|medi\w+|maci\w+|dur\w+|de\s+chuva|de\s+pista\s+seca|dianteir\w+|traseir\w+)\b.*)?")
_CORRECTION_RE = re.compile(r"nao|(?:nao\s+)?\d+\s*(?:%|por cento)?")
# O que outro carro fez ou vai fazer nao e pedido
_REPORT_RE = re.compile(
    r"\b(?:troc|coloc|bot|marc|limp|tir|zer)ou\b|\babasteceu\b|\bpos\b"
    r"|^\W*(?:el[ea]s?|o\s+lider|o\s+cara|o\s+(?:carro|piloto)|meu\s+companheiro)\b"
)
_KEEPS_ENERGY_RE = re.compile(
    r"\b(?:(?:menos|exceto|salvo|mantem|mantenha|mantendo|manter|preserva|preserve|deixa|deixe|sem\s+(?:mexer|tirar|zerar|mudar)"
    r"|nao\s+(?:mex\w+|tir\w+|zer\w+|limp\w+|mud\w+))\s+)(?:n?a\s+|em\s+)?energia(?:\s+virtual)?(?:\s+como\s+(?:esta|ta))?(?!\s+(?:em|pra|para|de|com|a)?\s*\d)"
)
# O que o menu tem e o engenheiro nao marca: calar deixaria o piloto achando que foi
_NOT_MARKED_RE = re.compile(
    r"\b(?:troc\w+|repar\w+|consert\w+|arrum\w+|mud\w+|aument\w+|abaix\w+|baix\w+|diminu\w+|coloc\w+)\s+(?:[oa]s?\s+)?"
    r"(?:pastilhas?|freios?|discos?|asas?|aerofolio|pressao|pressoes|grade|dutos?|danos?|carro|piloto|taxa)\b"
)
_COMPOUND = r"(medi[oa]s?|maci[oa]s?|dur[oa]s?)"
_AXLE_RE = re.compile(r"\b(?:dianteir|traseir|esquerd|direit)\w*|\b(?:na|da)\s+frente\b|\batras\b|\bde\s+tras\b")
_COMPOUND_RES = (
    re.compile(r"\bpneus?\s+(?:nov[oa]s?\s+|dianteir\w+\s+|traseir\w+\s+|(?:de\s+)?composto\s+)*" + _COMPOUND + r"\b"),
    re.compile(r"\bcomposto\s+" + _COMPOUND + r"\b"),
    re.compile(r"\b(?:por|pel[oa]s?|com)\s+(?:pneus?\s+|(?:o\s+)?composto\s+)?" + _COMPOUND + r"\b(?!\s+(?:de|para|pra)\b)"),
    re.compile(r"\b" + _SET_VERB + r"\s+(?:[oa]s?\s+)?" + _COMPOUND + r"\b(?!\s+(?:de|para|pra)\b)"),
    re.compile(r"\b" + _COMPOUND + r"\s+(?:n[oa]s?\s+|(?:n?a|da)\s+)?(?:frente|atras|dianteir\w+|traseir\w+|lado)\b"),
)
_WET_OR_DRY_RE = re.compile(r"\b(?:de\s+|pra\s+|para\s+)?(?:chuva|molhad[oa]s?|pista\s+seca|sec[oa]s?|slicks?)\b")


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", folded).strip().lower()


@dataclass(frozen=True, slots=True)
class LmuOrder:
    """O que a frase pede alem do que o interpretador comum entende."""

    rest: str  # a frase sem a parte da energia
    energy: float | None = None
    keeps_energy: bool = False  # "limpa tudo menos a energia"
    compounds: frozenset[str] = frozenset()
    unclear: str = ""  # por que nada do box pode ser feito


def read_order(orders: str) -> LmuOrder:
    """`orders` ja vem normalizada e sem as perguntas."""
    orders = re.sub(r"\bporcento\b", "por cento", orders)
    kept = _KEEPS_ENERGY_RE.search(orders)
    if kept:
        orders = orders[: kept.start()] + " " + orders[kept.end():]
    clauses = [c.strip() for c in re.split(r"[,;.!?]+(?!\d)|\s+e\s+", orders) if c.strip()]
    energies: list[float] = []
    rest: list[str] = []
    ordered = False
    for clause in clauses:
        energy = None if re.match(r"nao\b", clause) else _clause_energy(clause, ordered)
        if energy is None:
            # "coloca 60 por cento de energia e pneus medios": o verbo vale para os dois
            rest.append(f"coloca {clause}" if ordered and _TIRES_TOO_RE.fullmatch(clause) else clause)
        else:
            energies.append(energy)
        ordered = ordered or bool(_ANY_ORDER_RE.match(clause))
    unclear = ""
    corrected = energies and any(_CORRECTION_RE.fullmatch(clause) for clause in rest)
    if len(energies) > 1 or corrected or (energies and kept):
        unclear = UNCLEAR_ENERGY
    elif any("energia" in clause for clause in rest):
        unclear = UNCLEAR_ENERGY
    elif _NOT_MARKED_RE.search(orders):
        unclear = NOT_MARKED
    found = frozenset(_COMPOUND_NAMES[m[1][:3]] for pattern in _COMPOUND_RES for m in pattern.finditer(orders))
    text = " e ".join(rest) if energies else orders.strip()
    return LmuOrder(text, energies[0] if energies else None, bool(kept), found, unclear)


def _clause_energy(clause: str, ordered: bool) -> float | None:
    for pattern in _ENERGY_ORDER_RES:
        match = pattern.fullmatch(clause)
        # "60 por cento de energia" sozinho nao e ordem; depois de "troca os pneus e", e
        if match and (match["verb"] is not None or ordered):
            return float(match[2].replace(",", "."))
    return 0.0 if _ENERGY_ZERO_RE.fullmatch(clause) else None


def is_report(orders: str) -> bool:
    """ "o lider trocou os pneus" nao mexe no box do piloto."""
    return bool(_REPORT_RE.search(orders))


def without_wet_or_dry(orders: str) -> str | None:
    """A frase sem "de chuva"/"de pista seca", quando ela diz em quais rodas: o interpretador comum ignoraria as rodas."""
    return _WET_OR_DRY_RE.sub(" ", orders) if _AXLE_RE.search(orders) else None


class _Refused(Exception):
    """Pedido que este menu nao atende; o texto e a fala."""


class LmuBoxEditor:
    def __init__(self, api: LMULocalApi) -> None:
        self._api = api

    def apply(self, actions: list[CommandAction]) -> tuple[list[str], list[str], dict[str, tuple[int, int]]]:
        """(o que ficou marcado, o que nao deu, linha -> (antes, depois) para o desfazer)."""
        wanted: list[tuple[str, dict[str, int]]] = []

        def pick(menu: MenuOptions) -> dict[str, int]:
            wanted.extend(_plan(actions, menu))
            return {row: at for _, rows in wanted for row, at in rows.items()}

        try:
            before, after = self._api.change(pick)
        except (_Refused, MenuError) as exc:
            return [], [str(exc)], {}
        done = [text for text, rows in wanted if all(after.get(row) == at for row, at in rows.items())]
        missed = [text for text, _ in wanted if text not in done]
        errors = [f"Não consegui confirmar no menu {spoken.join_and(missed)}: confira no jogo."] if missed else []
        # O que a releitura nao trouxe pode ter mudado: entra no desfazer, que confere antes de mexer
        targets = {row: at for _, rows in wanted for row, at in rows.items()}
        undo = {row: (before[row], at) for row, at in targets.items() if before[row] != at and after.get(row, at) == at}
        return done, errors, undo

    def restore(self, rows: dict[str, tuple[int, int]]) -> tuple[bool, str]:
        targets: dict[str, int] = {}

        def pick(menu: MenuOptions) -> dict[str, int]:
            targets.update({
                row: old for row, (old, new) in rows.items() if row in menu and menu[row][0] == new and old < len(menu[row][1])
            })
            if not targets:
                raise _Refused(CHANGED_BY_HAND)
            return targets

        try:
            _, after = self._api.change(pick)
        except (_Refused, MenuError) as exc:
            return False, str(exc)
        if any(after.get(row) != old for row, old in targets.items()):
            return False, RESTORE_UNSEEN
        return True, RESTORED


# --- O pedido contra o menu


def _plan(actions: list[CommandAction], menu: MenuOptions) -> list[tuple[str, dict[str, int]]]:
    """(o que dizer, linha -> posicao) de cada item. Linha repetida: vale a do ultimo item, e so ele e dito."""
    names = {a.name for a in actions}
    unclear = next((str(a.params["why"]) for a in actions if a.name == "lmu_unclear"), "")
    if unclear:
        raise _Refused(unclear)
    if names & {"tearoff_windshield", "fast_repair"}:
        raise _Refused(NO_SERVICE)
    if names & {"set_fuel_auto", "set_fuel_only"}:
        raise _Refused(NO_FINISH)
    compound = next((str(a.params["compound"]) for a in actions if a.name == "set_tire_compound"), None)
    items: list[tuple[str, dict[str, int]]] = []
    sets_amount = bool(names & {"set_energy", "set_fuel"})
    sets_tires = bool(names & {"change_tires", "set_tire_compound"})
    if names & {"clear_all", "clear_fuel"} and not sets_amount:
        items.append(_clear_amount(menu))
    for action in actions:
        if action.name == "set_energy":
            items.append(_energy(float(action.params["percent"]), menu))
        elif action.name == "set_fuel":
            items.append(_liters(float(action.params["liters"]), menu))
    if sets_tires:
        wheels = next((a.params for a in actions if a.name == "change_tires"), dict.fromkeys(WHEEL_ROWS, True))
        items.append(_tires([w for w in WHEEL_ROWS if wheels.get(w)], compound, menu))
    elif names & {"clear_all", "clear_tires"}:
        only = next((a.params.get("only") for a in actions if a.name == "clear_tires"), None)
        items.append(_clear_tires(set(only or WHEEL_ROWS), menu))
    if not items:
        raise _Refused(NO_SERVICE)
    return items


def _number(text: str) -> float | None:
    match = re.match(r"\s*(\d+(?:[.,]\d+)?)", text)
    return float(match[1].replace(",", ".")) if match else None


def _first(options: list[str], fits: Callable[[float], bool]) -> int | None:
    for at, text in enumerate(options):
        number = _number(text)
        if number is not None and fits(number):
            return at
    return None


def _clear_amount(menu: MenuOptions) -> tuple[str, dict[str, int]]:
    rows: dict[str, int] = {}
    for row in (ENERGY, FUEL):
        at = _first(menu[row][1], lambda n: n == 0.0) if row in menu else None
        if at is not None:
            rows[row] = at
    if not rows:
        raise _Refused(NO_ROW)
    return ("energia virtual zerada" if ENERGY in rows else "abastecimento zerado"), rows


def _energy(percent: float, menu: MenuOptions) -> tuple[str, dict[str, int]]:
    if ENERGY not in menu:
        raise _Refused(NO_ENERGY)
    whole = math.ceil(percent) if math.isfinite(percent) else -1
    at = _first(menu[ENERGY][1], lambda n: n == whole)
    if at is None:
        raise _Refused("A energia virtual vai de 0 a 100 por cento: peça como 'coloca 60 por cento de energia'.")
    return f"energia virtual em {spoken.percent(whole)}", {ENERGY: at}


def _liters(liters: float, menu: MenuOptions) -> tuple[str, dict[str, int]]:
    if FUEL not in menu:
        raise _Refused(NEEDS_PERCENT if ENERGY in menu else NO_ROW)
    options = menu[FUEL][1]
    if any("gal" in text.lower() for text in options):
        raise _Refused(NO_GALLONS)
    amounts = [(_number(text), at) for at, text in enumerate(options)]
    known = [(number, at) for number, at in amounts if number is not None]
    if not known or not math.isfinite(liters) or liters < 0.0:
        raise _Refused(NO_ROW)
    top = max(known)
    number, at = min((item for item in known if item[0] >= liters), default=top)
    capped = ", o máximo do menu" if liters > top[0] else ""
    return f"combustível em {spoken.qty(number, 'litro', 'litros')}{capped}", {FUEL: at}


def _tires(wheels: list[str], compound: str | None, menu: MenuOptions) -> tuple[str, dict[str, int]]:
    if any(row not in menu for row in WHEEL_ROWS.values()):
        raise _Refused(NO_ROW)
    if not wheels:
        return _clear_tires(set(WHEEL_ROWS), menu)
    # Como no iRacing, "troca os dianteiros" quer dizer so eles
    rows = {row: 0 for wheel, row in WHEEL_ROWS.items() if wheel not in wheels}
    kinds = set()
    for wheel in wheels:
        rows[WHEEL_ROWS[wheel]] = at = _tire_option(*menu[WHEEL_ROWS[wheel]], compound)
        kinds.add(_compound_of(menu[WHEEL_ROWS[wheel]][1][at]))
    kind = next(iter(kinds)) if len(kinds) == 1 else None
    return spoken.wheels(wheels) + (f" com composto {_COMPOUND_LABELS.get(kind, kind)}" if kind else ""), rows


def _tire_option(at: int, options: list[str], compound: str | None) -> int:
    """A primeira opcao de pneu e "sem alteracao"; "INVALID" e pneu usado nunca sao escolhidos."""
    new = {i: _compound_of(text) for i, text in enumerate(options) if i > 0 and _NEW_RE.match(_plain(text))}
    if compound in _COMPOUNDS:
        found = [i for i, kind in new.items() if kind == compound]
    else:
        if compound is None and at in new:
            return at  # ja ha um composto marcado nesta roda
        found = [i for i, kind in new.items() if kind != "wet"]
        if len(found) > 1:
            raise _Refused(WHICH_COMPOUND)
    if not found:
        raise _Refused(NO_COMPOUND)
    return found[0]


def _compound_of(text: str) -> str:
    plain = _plain(text)
    words = set(plain.split())
    return next((kind for kind, known in _COMPOUNDS.items() if words & set(known)), _NEW_RE.sub("", plain).strip())


def _clear_tires(wheels: set[str], menu: MenuOptions) -> tuple[str, dict[str, int]]:
    rows = {row: 0 for wheel, row in WHEEL_ROWS.items() if wheel in wheels and row in menu}
    if not rows:
        raise _Refused(NO_ROW)
    which = "" if len(wheels) == 4 else f" em {spoken.wheels([w for w in WHEEL_ROWS if w in wheels])}"
    return f"troca de pneus desmarcada{which}", rows
