"""Fases da voz: o vocabulario unico que telas, OBS e overlays mostram (voz/fases-da-voz).

A ordem de `VOICE_PHASES` e a prioridade: quando mais de uma vale, ganha a que vem antes.
"""
from __future__ import annotations

from typing import Any

VOICE_PHASE_LABELS: dict[str, str] = {
    "unavailable": "VOZ INDISPONÍVEL",
    "speaking": "FALANDO",
    "thinking": "PENSANDO",
    "off": "MICROFONE DESLIGADO",
    "mic_error": "ERRO NO MICROFONE",
    "reconnecting": "RECONECTANDO MICROFONE",
    "loading": "CARREGANDO VOZ",
    "standby": "EM ESPERA",
    "hearing": "OUVINDO VOCÊ",
    "transcribing": "TRANSCREVENDO",
    "armed": "PODE FALAR",
    "muted": "ENGENHEIRO MUDO",
    "ptt_ready": "PTT PRONTO",
    "listening": "ESCUTANDO",
}
VOICE_PHASES: tuple[str, ...] = tuple(VOICE_PHASE_LABELS)

# Status da escuta (`WakeWordVoiceListener.status`) que viram fase sem olhar mais nada.
_MIC_TROUBLE = {"error": "mic_error", "reconnecting": "reconnecting", "loading": "loading"}
_ACTIVE = {"ptt_recording": "hearing", "hearing": "hearing", "transcribing": "transcribing"}

MIC_ERROR_ACTION = (
    "Confira o cabo e o microfone escolhido em Configurações > Voz; o app continua tentando reconectar."
)
MIC_MISSING_ACTION = "Reconecte o microfone e desligue e ligue o MIC, ou escolha outro em Configurações > Voz."
UNAVAILABLE_TEXT = "Reconhecimento de voz indisponível neste computador."
UNAVAILABLE_ACTION = "Reinstale o Apex AI; enquanto isso, digite os pedidos no Pit Wall."


def voice_phase(
    *,
    status: str,
    running: bool,
    sim_connected: bool,
    speaking: bool,
    thinking: bool,
    volume_pct: int,
) -> str:
    """Uma fase de `VOICE_PHASES` para o momento descrito pelos argumentos."""
    if status == "unavailable":
        return "unavailable"
    if speaking:
        return "speaking"
    if thinking or (running and status == "processing"):
        return "thinking"
    if not running or status == "disabled":
        return "off"
    if status in _MIC_TROUBLE:
        return _MIC_TROUBLE[status]
    if not sim_connected:
        return "standby"
    if status in _ACTIVE:
        return _ACTIVE[status]
    if status == "armed":
        return "armed"
    if volume_pct <= 0:
        return "muted"
    return "ptt_ready" if status == "ptt_idle" else "listening"


def voice_problem(*, status: str, detail: str, running: bool, missing_mic: str | None) -> dict[str, str] | None:
    """O problema do microfone e o que fazer (interface/microfone-com-erro-diz-o-que-fazer); `None` sem problema."""
    if status == "unavailable":
        return {"code": "unavailable", "text": UNAVAILABLE_TEXT, "action": UNAVAILABLE_ACTION}
    if not running:
        return None
    if status == "error":
        text = detail.replace("(tentando reconectar...)", "").strip() or "Erro no microfone."
        return {"code": "mic_error", "text": text, "action": MIC_ERROR_ACTION}
    if missing_mic:
        return {
            "code": "mic_missing",
            "text": f"Microfone “{missing_mic}” não encontrado: ouvindo pelo padrão do Windows.",
            "action": MIC_MISSING_ACTION,
        }
    return None


def voice_view(voice: Any, *, sim_connected: bool, speaking: bool, thinking: bool, volume_pct: int) -> dict[str, Any]:
    """Fase e problema a partir da escuta (ou `None`, sem escuta); so le atributos, sem disco nem PortAudio."""
    status = str(getattr(voice, "status", "disabled") or "disabled")
    detail = str(getattr(voice, "status_detail", "") or "")
    running = bool(getattr(voice, "is_running", False))
    mic_error = str(getattr(voice, "mic_error", "") or "")
    # O erro de abertura vale ate o microfone abrir, mesmo que o Push-to-Talk ou um ajuste troque o status no meio.
    if mic_error and running and status not in ("unavailable", "disabled"):
        status, detail = "error", mic_error
    return {
        "phase": voice_phase(
            status=status,
            running=running,
            sim_connected=sim_connected,
            speaking=speaking,
            thinking=thinking,
            volume_pct=volume_pct,
        ),
        "problem": voice_problem(
            status=status,
            detail=detail,
            running=running,
            missing_mic=getattr(voice, "missing_mic", None),
        ),
    }
