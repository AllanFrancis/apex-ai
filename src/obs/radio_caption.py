"""Legenda do radio: o que o overlay `apex_ai` mostra, por quanto tempo e com que letra.

So memoria e funcoes puras, sem importar `src.ui`. O overlay nativo (`extra_overlays.py`) e a pagina do OBS
(`overlay_server.py`) leem os numeros daqui e desenham o `caption` que `CaptionTracker` decide.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from src.audio.voice_state import VOICE_PHASE_LABELS

OVERLAY_TITLE = "Legenda do Rádio"
OVERLAY_DESC = "Legenda do rádio: o que você pediu e o que o engenheiro respondeu, com o estado da voz"

# overlays/legenda-some-depois-da-fala: o unico numero do tempo de tela, para o nativo e para o OBS
CAPTION_HOLD_SEC = 6.0

# overlays/legenda-legivel: tamanhos na escala 1,0; o piso vale em qualquer escala
CAPTION_REPLY_PX = 16.0
CAPTION_PILOT_PX = 13.0
CAPTION_REPLY_MIN_PX = 12
CAPTION_PILOT_MIN_PX = 10
CAPTION_REPLY_MAX_LINES = 4
CAPTION_PILOT_MAX_LINES = 1
CAPTION_LINE_HEIGHT = 1.25
ELLIPSIS = "…"

# overlays/legenda-estado-da-voz: a cor de cada fase, uma tabela para o nativo e para o OBS
_GREY = (148, 163, 184)
_GREEN = (47, 214, 117)
_AMBER = (245, 184, 46)
_RED = (239, 68, 68)
PHASE_RGB: dict[str, tuple[int, int, int]] = {
    "unavailable": _RED,
    "speaking": (56, 189, 248),
    "thinking": _AMBER,
    "off": _GREY,
    "mic_error": _RED,
    "reconnecting": (245, 158, 11),
    "loading": (245, 158, 11),
    "standby": _GREY,
    "hearing": (16, 185, 129),
    "transcribing": _AMBER,
    "armed": _GREEN,
    "muted": _GREY,
    "ptt_ready": _GREEN,
    "listening": _GREEN,
}
_FALLBACK_PHASE = "off"

# Os tipos de `src/ui/radio_feed.py`, repetidos: a pagina do OBS importa este modulo e nao pode
# puxar `src.ui` (que abre a janela antiga e volta a `src.obs`). Um teste confere que sao iguais.
TYPE_PILOT = "pilot"
TYPE_ENGINEER = "engineer"
TYPE_ALERT = "alert"
TYPE_SYSTEM = "system"
_CAPTION_TYPES = (TYPE_PILOT, TYPE_ENGINEER, TYPE_ALERT)
_ACTION_KIND = "pit"
# So o que foi feito no box, no chat ou nos overlays; "CONFIG", "STANDBY" e o estado da IA usam o
# mesmo kind e nao sao acao
ACTION_TAG_PREFIXES: tuple[str, ...] = ("PIT", "AUTO-FUEL", "CHAT")
# Fala ja tocando quando se comeca a olhar so vale para mensagem recente: acima disto e outra fala
# (teste de voz, exemplo de alerta) por cima de mensagem antiga
_LATE_SPEECH_SEC = 30.0
_UNSET: Any = object()


def known_phase(phase: Any) -> str:
    """A fase recebida, ou `off` quando ela falta ou nao existe (voz/fases-da-voz)."""
    return phase if isinstance(phase, str) and phase in VOICE_PHASE_LABELS else _FALLBACK_PHASE


def phase_label(phase: Any) -> str:
    return VOICE_PHASE_LABELS[known_phase(phase)]


def phase_rgb(phase: Any) -> tuple[int, int, int]:
    return PHASE_RGB[known_phase(phase)]


def caption_font_px(base_px: float, floor_px: int, scale: float) -> int:
    """Tamanho da letra na escala do overlay, nunca abaixo do piso (overlays/legenda-legivel)."""
    return max(int(floor_px), int(round(float(base_px) * float(scale))))


def _fit_prefix(word: str, measure: Callable[[str], float], max_width: float) -> int:
    """Quantas letras de `word` cabem em `max_width`; pelo menos uma."""
    n = len(word)
    while n > 1 and measure(word[:n]) > max_width:
        n -= 1
    return n


def wrap_caption(text: str, measure: Callable[[str], float], max_width: float, max_lines: int) -> list[str]:
    """Quebra `text` em ate `max_lines` linhas de `max_width`; o que sobra vira reticencias.

    `measure` devolve a largura de um trecho (no Qt, `fontMetrics().horizontalAdvance`).
    Palavra maior que a linha e partida.
    """
    words = " ".join(str(text or "").split()).split(" ")
    if not words[0] or max_lines < 1:
        return []
    lines: list[str] = []
    cur = ""
    for word in words:
        cand = f"{cur} {word}" if cur else word
        if measure(cand) <= max_width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        while measure(word) > max_width and len(word) > 1:
            cut = _fit_prefix(word, measure, max_width)
            lines.append(word[:cut])
            word = word[cut:]
        cur = word
    if cur:
        lines.append(cur)
    if len(lines) <= max_lines:
        return lines
    last = lines[max_lines - 1]
    while last and measure(last + ELLIPSIS) > max_width:
        last = last[:-1]
    return [*lines[: max_lines - 1], last.rstrip(" ,;:.") + ELLIPSIS]


def _clean(item: dict[str, Any] | None) -> str:
    return " ".join(str(item.get("text") or "").split()) if item else ""


def _type_of(item: dict[str, Any]) -> str:
    """O `type` da mensagem; sem ele, o que `radio_feed.feed_type(kind, None)` daria."""
    kind = str(item.get("kind") or "")
    return str(item.get("type") or {"pilot": TYPE_PILOT, "radio": TYPE_ALERT}.get(kind, TYPE_SYSTEM))


def _ident(item: dict[str, Any]) -> Any:
    ident = item.get("id")
    return ident if ident is not None else (item.get("time"), item.get("text"))


def _order(item: dict[str, Any]) -> float:
    ident = item.get("id")
    return float(ident) if isinstance(ident, (int, float)) and not isinstance(ident, bool) else -1.0


def _born_at(item: dict[str, Any], now: float) -> float:
    """Quando a mensagem entrou no feed; sem `ts` valido, agora (vista pela primeira vez)."""
    ts = item.get("ts")
    if isinstance(ts, (int, float)) and not isinstance(ts, bool) and 0.0 < float(ts) <= now:
        return float(ts)
    return now


def pick_subject(items: list[Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """A ultima mensagem da conversa e, se ela responde a um pedido, a pergunta do mesmo turno.

    overlays/legenda-por-turno: alerta, retorno e repeticao (sem `turn`) voltam sem pergunta.
    """
    talk = [it for it in items if isinstance(it, dict) and _type_of(it) in _CAPTION_TYPES and _clean(it)]
    if not talk:
        return None, None
    subject = max(talk, key=_order) if all(_order(it) >= 0 for it in talk) else talk[-1]
    if _type_of(subject) == TYPE_PILOT:
        return subject, subject
    turn = subject.get("turn")
    if turn is None or _type_of(subject) != TYPE_ENGINEER:
        return subject, None
    for it in reversed(talk):
        if _type_of(it) == TYPE_PILOT and it.get("turn") == turn:
            return subject, it
    return subject, None


def pick_action(items: list[Any]) -> dict[str, Any] | None:
    """A ultima acao do box ou do piloto (kind "pit" com etiqueta de acao); aviso de sistema nao conta."""
    acts = [
        it
        for it in items
        if isinstance(it, dict)
        and it.get("kind") == _ACTION_KIND
        and str(it.get("tag") or "").startswith(ACTION_TAG_PREFIXES)
        and _clean(it)
    ]
    if not acts:
        return None
    return max(acts, key=_order) if all(_order(it) >= 0 for it in acts) else acts[-1]


class CaptionTracker:
    """Decide a legenda do momento a partir do feed, da fala e da fase da voz.

    Guarda so a mensagem em tela e a ultima hora em que ela esteve "viva". Um por produtor do
    `apex_live`: o app (OBS e interface antiga) e o processo dos overlays.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subject_id: Any = _UNSET
        self._subject_at = 0.0
        self._action_id: Any = _UNSET
        self._action_at = 0.0

    def _subject_alive(self, subject: dict[str, Any], *, speaking: bool, thinking: bool, now: float) -> bool:
        is_pilot = _type_of(subject) == TYPE_PILOT
        ident = _ident(subject)
        if ident != self._subject_id:
            self._subject_id = ident
            born = _born_at(subject, now)
            # fala ja tocando quando se comeca a olhar: vale a partir de agora, nao da hora em que entrou
            late_speech = speaking and not is_pilot and (now - born) <= _LATE_SPEECH_SEC
            self._subject_at = now if late_speech else born
        self._subject_at = min(self._subject_at, now)  # relogio do Windows atrasado nao prende a legenda
        alive = (now - self._subject_at) <= CAPTION_HOLD_SEC
        # so quem ainda esta na tela e renovado: legenda que sumiu nao volta com frase de teste
        if alive and (speaking or (thinking and is_pilot)):
            self._subject_at = now
        return alive

    def _action_alive(self, action: dict[str, Any], now: float) -> bool:
        ident = _ident(action)
        if ident != self._action_id:
            self._action_id = ident
            self._action_at = _born_at(action, now)
        self._action_at = min(self._action_at, now)
        return (now - self._action_at) <= CAPTION_HOLD_SEC

    def update(
        self, items: list[Any], *, speaking: bool, thinking: bool, now: float | None = None
    ) -> dict[str, Any] | None:
        """A legenda a desenhar, ou `None` quando nao ha o que mostrar.

        `kind` e "turn" (pergunta e resposta do mesmo turno), "pilot", "engineer", "alert" ou "action".
        """
        now = time.time() if now is None else float(now)
        with self._lock:
            subject, pilot = pick_subject(items)
            action = pick_action(items)
            alive = subject is not None and self._subject_alive(
                subject, speaking=bool(speaking), thinking=bool(thinking), now=now
            )
            act_alive = action is not None and self._action_alive(action, now)
        stype = _type_of(subject) if subject is not None else ""
        is_turn = alive and pilot is not None and stype == TYPE_ENGINEER
        if alive and action is not None:
            # com conversa na tela, so a acao do proprio pedido aparece (mais nova que a pergunta);
            # ela fica enquanto a resposta estiver la. Alerta e fala sem pedido ficam sozinhos
            of_turn = pilot is not None and _order(action) > _order(pilot)
            act_alive = of_turn and (act_alive or is_turn)
        if not alive and not act_alive:
            return None
        return {
            "kind": ("turn" if is_turn else stype) if alive else "action",
            "pilot": _clean(pilot) if alive else "",
            "reply": _clean(subject) if alive and stype != TYPE_PILOT else "",
            "action": _clean(action) if act_alive else "",
            "id": subject.get("id") if alive and subject is not None else None,
        }


def caption_example(card: str | None = None) -> dict[str, Any]:
    """Legenda de exemplo para posicionar o overlay sem o jogo (overlays/destravado-mostra-tudo-ligado)."""
    if card == "grid":
        pilot, reply = "como está o grid?", "Você está em P4, 0.5s atrás do P3 e 0.8s à frente do P5."
    else:
        pilot, reply = "como está o combustível?", "Você tem 22 litros no tanque, autonomia para cerca de 7 voltas."
    return {"kind": "turn", "pilot": pilot, "reply": reply, "action": "barra de delta ativado", "id": None}
