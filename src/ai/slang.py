"""Dicionario de girias do engenheiro: as expressoes que a IA pode usar no texto da resposta.

A lista e do usuario (`audio.engineer_slang`, editada nas Configuracoes); o padrao de fabrica esta em
`config/settings.default.yaml`. O prompt le `SLANG_BOOK` a cada pedido (ia/dicionario-no-prompt).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import unicodedata

from src.audio.alerts import STYLE_BANTER, STYLE_PARTNER, STYLE_SERIOUS, normalize_style

SLANG_MAX_ENTRIES = 40
SLANG_MAX_TEXT = 40
SLANG_MAX_WHEN = 80
# Estilo a partir do qual a expressao vale. O "serio" nao usa nenhuma.
SLANG_STYLES: tuple[str, ...] = (STYLE_PARTNER, STYLE_BANTER)


_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})


@dataclass(frozen=True)
class SlangEntry:
    """Uma expressao: o texto, a situacao em que cabe, o estilo minimo e se esta ligada."""

    text: str
    when: str
    style: str = STYLE_PARTNER
    enabled: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "when": self.when, "style": self.style, "enabled": self.enabled}


def _clean(value: object, limit: int) -> str | None:
    """O texto sem espaco sobrando, ou None se nao for uma linha de 1 a `limit` caracteres sem barra vertical."""
    if not isinstance(value, str) or "|" in value:
        return None
    # Quebra de linha, tab e outros controles (Cc), separadores de linha (Zl, Zp) e caractere invisivel (Cf):
    # qualquer um abriria linha nova no prompt ou deixaria uma expressao que parece vazia.
    if any(unicodedata.category(ch) in _FORBIDDEN_CATEGORIES for ch in value):
        return None
    text = " ".join(value.split())
    return text if 1 <= len(text) <= limit else None


def _parse_entry(item: object) -> SlangEntry | str:
    """A expressao conferida, ou o motivo da recusa (sem o numero da linha)."""
    if not isinstance(item, dict):
        return "deve ser um objeto"
    text = _clean(item.get("text"), SLANG_MAX_TEXT)
    if text is None:
        return f"precisa de uma expressão de 1 a {SLANG_MAX_TEXT} caracteres, sem quebra de linha nem barra vertical"
    when = _clean(item.get("when"), SLANG_MAX_WHEN)
    if when is None:
        return (
            f"precisa dizer quando usar, em 1 a {SLANG_MAX_WHEN} caracteres, "
            "sem quebra de linha nem barra vertical"
        )
    style = item.get("style", STYLE_PARTNER)
    if not isinstance(style, str) or style not in SLANG_STYLES:
        return "deve ter o estilo " + " ou ".join(f"'{s}'" for s in SLANG_STYLES)
    enabled = item.get("enabled", True)
    if not isinstance(enabled, bool):
        return "deve ter 'enabled' verdadeiro ou falso"
    return SlangEntry(text=text, when=when, style=style, enabled=enabled)


def slang_problem(value: object) -> str | None:
    """interface/dicionario-validado: por que o dicionario do pedido e recusado, em texto para a tela."""
    if not isinstance(value, list):
        return "'audio.engineer_slang' deve ser uma lista"
    if len(value) > SLANG_MAX_ENTRIES:
        return f"o dicionário de gírias aceita até {SLANG_MAX_ENTRIES} expressões"
    seen: set[str] = set()
    for index, item in enumerate(value, start=1):
        parsed = _parse_entry(item)
        if isinstance(parsed, str):
            return f"a gíria {index} {parsed}"
        if parsed.text.casefold() in seen:
            return f'a expressão "{parsed.text}" está repetida no dicionário de gírias'
        seen.add(parsed.text.casefold())
    return None


def normalize_slang(value: object) -> tuple[SlangEntry, ...]:
    """As expressoes validas de `value`, na ordem; a invalida, a repetida e o que passa do limite saem.

    E a leitura tolerante, para o arquivo escrito a mao (ia/dicionario-de-fabrica). O pedido da tela
    passa antes por `slang_problem`, que recusa em vez de descartar.
    """
    entries: list[SlangEntry] = []
    seen: set[str] = set()
    for item in value if isinstance(value, list) else []:
        parsed = _parse_entry(item)
        if isinstance(parsed, str) or parsed.text.casefold() in seen:
            continue
        seen.add(parsed.text.casefold())
        entries.append(parsed)
    return tuple(entries[:SLANG_MAX_ENTRIES])


def slang_for_style(entries: tuple[SlangEntry, ...], style: object) -> tuple[SlangEntry, ...]:
    """ia/estilo-decide-o-dicionario: as expressoes ligadas que o estilo recebe no prompt."""
    chosen = normalize_style(style)
    if chosen == STYLE_SERIOUS:
        return ()
    allowed = SLANG_STYLES if chosen == STYLE_BANTER else (STYLE_PARTNER,)
    return tuple(entry for entry in entries if entry.enabled and entry.style in allowed)


class SlangBook:
    """O dicionario em uso agora. A tupla e trocada inteira, entao quem le nunca ve uma lista pela metade."""

    def __init__(self) -> None:
        self.entries: tuple[SlangEntry, ...] = ()

    def public(self) -> list[dict[str, Any]]:
        return [entry.as_dict() for entry in self.entries]


SLANG_BOOK = SlangBook()
