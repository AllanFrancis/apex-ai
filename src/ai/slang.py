"""Dicionario de girias do engenheiro: as expressoes que ele pode usar na resposta e nos avisos.

A lista e do usuario (`audio.engineer_slang`, editada nas Configuracoes); o padrao de fabrica esta em
`config/settings.default.yaml`. O prompt le `SLANG_BOOK` a cada pedido (ia/dicionario-no-prompt), e as
expressoes ligadas a um aviso sao empurradas para `PHRASE_BOOK.closers` (alertas/giria-ligada-ao-aviso).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import unicodedata

from src.audio.alerts import PHRASE_BOOK, STYLE_BANTER, STYLE_PARTNER, STYLE_SERIOUS, normalize_style
from src.rules.alert_catalog import ALERT_CATALOG, SLANG_ALERT_KEYS

SLANG_MAX_ENTRIES = 40
SLANG_MAX_TEXT = 40
SLANG_MAX_WHEN = 80
SLANG_MAX_MEANING = 80
SLANG_MAX_EXAMPLE = 120

# Valor gravado -> rotulo das telas, na ordem de exibicao (as copias do TypeScript sao conferidas por teste).
# Estilo a partir do qual a expressao vale; o "serio" nao usa nenhuma.
SLANG_STYLE_LABELS: dict[str, str] = {STYLE_PARTNER: "Parceiro e Resenha", STYLE_BANTER: "Só no Resenha"}
SLANG_INTENSITY_LABELS: dict[str, str] = {"baixa": "Baixa", "media": "Média", "alta": "Alta"}
SLANG_EMOTION_LABELS: dict[str, str] = {
    "": "Sem emoção marcada",
    "empolgacao": "Empolgação",
    "tensao": "Tensão",
    "incentivo": "Incentivo",
    "calma": "Calma",
    "frustracao": "Frustração",
    "comemoracao": "Comemoração",
}
SLANG_LANGUAGE_LABELS: dict[str, str] = {"pt": "Português", "en": "Inglês"}
SLANG_STYLES: tuple[str, ...] = tuple(SLANG_STYLE_LABELS)
DEFAULT_INTENSITY = "media"
DEFAULT_LANGUAGE = "pt"

# Quebra de linha, tab e outros controles (Cc), separadores de linha (Zl, Zp) e caractere invisivel (Cf):
# qualquer um abriria linha nova no prompt ou deixaria uma expressao que parece vazia. Meio par de emoji
# (Cs, surrogate solto) impediria o prompt de ser codificado em UTF-8 e derrubaria todo pedido a IA.
_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_ONE_LINE = "sem quebra de linha nem barra vertical"


@dataclass(frozen=True)
class SlangEntry:
    """Uma expressao: o texto, a situacao em que cabe, quem a usa e o que a tela guarda sobre ela."""

    text: str
    when: str
    style: str = STYLE_PARTNER
    enabled: bool = True
    intensity: str = DEFAULT_INTENSITY
    emotion: str = ""
    language: str = DEFAULT_LANGUAGE
    meaning: str = ""
    example: str = ""
    alert: str = ""  # chave do aviso fixo que ela pode fechar; vazio = nenhum

    def as_dict(self) -> dict[str, Any]:
        return {
            "text": self.text, "when": self.when, "style": self.style, "enabled": self.enabled,
            "intensity": self.intensity, "emotion": self.emotion, "language": self.language,
            "meaning": self.meaning, "example": self.example, "alert": self.alert,
        }


def slang_alert_options() -> list[tuple[str, str]]:
    """(chave, rotulo) dos avisos que aceitam giria, na ordem do catalogo."""
    return [(key, ALERT_CATALOG[key].label) for key in SLANG_ALERT_KEYS]


def _clean(value: object, limit: int, *, optional: bool = False) -> str | None:
    """O texto sem espaco sobrando, ou None se nao for uma linha de ate `limit` caracteres sem barra vertical.

    Com `optional`, texto vazio vale; sem ele, precisa ter ao menos 1 caractere.
    """
    if not isinstance(value, str) or "|" in value:
        return None
    if any(unicodedata.category(ch) in _FORBIDDEN_CATEGORIES for ch in value):
        return None
    text = " ".join(value.split())
    return text if (0 if optional else 1) <= len(text) <= limit else None


def _choice(item: dict[str, Any], field: str, allowed: tuple[str, ...] | dict[str, str], default: str) -> str | None:
    """O valor de `field` se estiver na lista (ausente vale o padrao); None se nao estiver."""
    value = item.get(field, default)
    return value if isinstance(value, str) and value in allowed else None


def _one_of(allowed: tuple[str, ...] | dict[str, str]) -> str:
    return " ou ".join(f"'{value}'" for value in allowed if value)


def _parse_texts(item: dict[str, Any]) -> dict[str, str] | str:
    """Os quatro textos conferidos, ou o motivo da recusa."""
    text = _clean(item.get("text"), SLANG_MAX_TEXT)
    if text is None:
        return f"precisa de uma expressão de 1 a {SLANG_MAX_TEXT} caracteres, {_ONE_LINE}"
    when = _clean(item.get("when"), SLANG_MAX_WHEN)
    if when is None:
        return f"precisa dizer quando usar, em 1 a {SLANG_MAX_WHEN} caracteres, {_ONE_LINE}"
    meaning = _clean(item.get("meaning", ""), SLANG_MAX_MEANING, optional=True)
    if meaning is None:
        return f"deve ter o significado em até {SLANG_MAX_MEANING} caracteres, {_ONE_LINE}"
    example = _clean(item.get("example", ""), SLANG_MAX_EXAMPLE, optional=True)
    if example is None:
        return f"deve ter o exemplo em até {SLANG_MAX_EXAMPLE} caracteres, {_ONE_LINE}"
    return {"text": text, "when": when, "meaning": meaning, "example": example}


def _parse_choices(item: dict[str, Any]) -> dict[str, str] | str:
    """Estilo, intensidade, emocao, idioma e aviso conferidos, ou o motivo da recusa."""
    style = _choice(item, "style", SLANG_STYLES, STYLE_PARTNER)
    if style is None:
        return f"deve ter o estilo {_one_of(SLANG_STYLES)}"
    intensity = _choice(item, "intensity", SLANG_INTENSITY_LABELS, DEFAULT_INTENSITY)
    if intensity is None:
        return f"deve ter a intensidade {_one_of(SLANG_INTENSITY_LABELS)}"
    emotion = _choice(item, "emotion", SLANG_EMOTION_LABELS, "")
    if emotion is None:
        return f"deve ter a emoção vazia ou {_one_of(SLANG_EMOTION_LABELS)}"
    language = _choice(item, "language", SLANG_LANGUAGE_LABELS, DEFAULT_LANGUAGE)
    if language is None:
        return f"deve ter o idioma {_one_of(SLANG_LANGUAGE_LABELS)}"
    alert = _choice(item, "alert", ("", *SLANG_ALERT_KEYS), "")
    if alert is None:
        return "deve ter o aviso ligado vazio ou um aviso fixo que não é crítico"
    return {"style": style, "intensity": intensity, "emotion": emotion, "language": language, "alert": alert}


def _parse_entry(item: object) -> SlangEntry | str:
    """A expressao conferida, ou o motivo da recusa (sem o numero da linha)."""
    if not isinstance(item, dict):
        return "deve ser um objeto"
    texts = _parse_texts(item)
    if isinstance(texts, str):
        return texts
    choices = _parse_choices(item)
    if isinstance(choices, str):
        return choices
    enabled = item.get("enabled", True)
    if not isinstance(enabled, bool):
        return "deve ter 'enabled' verdadeiro ou falso"
    return SlangEntry(enabled=enabled, **texts, **choices)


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


def slang_example_text(value: object) -> str:
    """interface/giria-ouvir: o texto que o botao "Ouvir" pode falar; ValueError se nao for uma linha valida."""
    text = _clean(value, SLANG_MAX_EXAMPLE)
    if text is None:
        raise ValueError(
            f"O texto para ouvir deve ter de 1 a {SLANG_MAX_EXAMPLE} caracteres, numa linha só e sem barra vertical."
        )
    return text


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
        self._entries: tuple[SlangEntry, ...] = ()

    @property
    def entries(self) -> tuple[SlangEntry, ...]:
        return self._entries

    @entries.setter
    def entries(self, entries: tuple[SlangEntry, ...]) -> None:
        self._entries = tuple(entries)
        # alertas/giria-ligada-ao-aviso: os avisos leem daqui, sem importar este modulo
        closers: dict[str, list[tuple[str, str]]] = {}
        for entry in self._entries:
            if entry.enabled and entry.alert:
                closers.setdefault(entry.alert, []).append((entry.text, entry.style))
        PHRASE_BOOK.closers = {key: tuple(linked) for key, linked in closers.items()}

    def public(self) -> list[dict[str, Any]]:
        return [entry.as_dict() for entry in self._entries]


SLANG_BOOK = SlangBook()
