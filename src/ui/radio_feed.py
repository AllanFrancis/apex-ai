"""Modelo da mensagem do feed de radio: tipo, etiqueta, turno e o descarte da escuta.

So memoria e funcoes puras: a ponte chama isto a cada `state` (interface/disco-fora-do-laco).
"""

from __future__ import annotations

import time
from typing import Any

FEED_TYPE_ENGINEER = "engineer"
FEED_TYPE_PILOT = "pilot"
FEED_TYPE_ALERT = "alert"
FEED_TYPE_SYSTEM = "system"

# interface/feed-etiqueta-por-tipo: o que a tela mostra no lugar da chave interna da fila
FEED_LABELS: dict[str, str] = {
    FEED_TYPE_ENGINEER: "Engenheiro",
    FEED_TYPE_PILOT: "Piloto",
    FEED_TYPE_ALERT: "Alerta",
    FEED_TYPE_SYSTEM: "Sistema",
}

REPLAY_KEY = "replay_last"
AI_REPLY_KEY_PREFIX = "ai_reply_"
# Chaves da fila do player que sao fala do engenheiro ao piloto; o resto que toca e alerta automatico
ENGINEER_KEY_PREFIXES: tuple[str, ...] = (AI_REPLY_KEY_PREFIX, "feedback_", "voice_sample_", REPLAY_KEY)

# Aviso de sistema que nao e acao de box nem do piloto (simulador conectado): os overlays nao o mostram
QUIET_SYSTEM_KIND = "system"

SYSTEM_NOTICES_MAX = 12
CONVERSATION_MAX = 40

# interface/descarte-discreto-com-motivo
DISCARD_VISIBLE_SEC = 30.0
DISCARD_REASON_LABELS: dict[str, str] = {
    "sem_palavra_de_chamada": "sem a palavra de chamada",
    "audio_curto": "áudio curto demais",
    "transcricao_vazia": "não deu para entender",
    "eco": "eco da fala do engenheiro",
}

# interface/direcao-de-prova-so-bandeira-e-penalidade
RACE_CONTROL_ALERT_IDS: frozenset[str] = frozenset(
    {
        "yellow_flag", "blue_flag", "white_flag", "black_flag", "incident_warning", "incident_near_limit",
        "full_course_yellow", "fcy_pits_closed", "fcy_pits_open", "fcy_last_lap", "fcy_resume",
        "track_limits", "penalty_pending",
    }
)


def feed_type(kind: str, key: str | None = None) -> str:
    """Tipo da mensagem a partir do `kind` gravado e da chave da fila do player."""
    if kind == "pilot":
        return FEED_TYPE_PILOT
    if kind == "radio":
        return FEED_TYPE_ENGINEER if str(key or "").startswith(ENGINEER_KEY_PREFIXES) else FEED_TYPE_ALERT
    return FEED_TYPE_SYSTEM


def radio_tag(key: str | None) -> str:
    """Etiqueta em maiusculas da fala tocada, sem a chave interna."""
    return FEED_LABELS[feed_type("radio", key)].upper()


def feed_prefix(item: dict[str, Any]) -> str:
    """Etiqueta em maiusculas de um item do feed, para a interface antiga."""
    return FEED_LABELS.get(_type_of(item), FEED_LABELS[FEED_TYPE_SYSTEM]).upper()


def is_race_control_alert(alert_id: str) -> bool:
    return alert_id in RACE_CONTROL_ALERT_IDS


def _type_of(item: dict[str, Any]) -> str:
    return str(item.get("type") or feed_type(str(item.get("kind") or ""), None))


def conversation(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """So a conversa: Piloto, Engenheiro e Alerta (interface/aviso-de-sistema-fora-da-conversa)."""
    return [it for it in items if _type_of(it) != FEED_TYPE_SYSTEM][-CONVERSATION_MAX:]


def system_notices(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [it for it in items if _type_of(it) == FEED_TYPE_SYSTEM][-SYSTEM_NOTICES_MAX:]


def last_engineer(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A ultima fala do engenheiro, a que o botao "Ouvir de novo" repete."""
    for it in reversed(items):
        if _type_of(it) == FEED_TYPE_ENGINEER and str(it.get("text") or "").strip():
            return it
    return None


def discard_view(voice: Any, now: float | None = None, *, share_heard: bool = True) -> dict[str, Any] | None:
    """O ultimo descarte da escuta enquanto tem ate `DISCARD_VISIBLE_SEC`; `None` fora disso.

    Some tambem quando uma frase foi aceita depois dele. `share_heard=False` manda so o motivo.
    """
    raw = getattr(voice, "last_discard", None)
    if not isinstance(raw, dict):
        return None
    reason = str(raw.get("reason") or "")
    label = DISCARD_REASON_LABELS.get(reason)
    at = raw.get("at")
    if label is None or not isinstance(at, (int, float)) or isinstance(at, bool):
        return None
    age = (time.time() if now is None else now) - float(at)
    if age < 0.0 or age > DISCARD_VISIBLE_SEC:
        return None
    heard_age = getattr(voice, "last_heard_age_sec", None)
    if isinstance(heard_age, (int, float)) and not isinstance(heard_age, bool) and 0.0 <= heard_age < age:
        return None  # o piloto repetiu com a chamada e foi aceito: o descarte ja nao interessa
    return {
        "reason": reason,
        "reason_label": label,
        "heard": str(raw.get("heard") or "").strip() if share_heard else "",
        "age_sec": round(age, 1),
    }
