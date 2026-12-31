"""Escuta que sobrevive a trocas durante a transcricao, chamada no Push-to-Talk e tecla '+'."""
from __future__ import annotations

import threading
import time
import types

import numpy as np
import pytest

from src.audio import voice_listener as vl_mod
from src.audio.voice_listener import WakeWordVoiceListener
from src.input import ptt as ptt_mod
from src.input.ptt import PttInput, PushToTalkMonitor, format_ptt_binding, parse_ptt_binding, parse_ptt_combo

UTTERANCE = b"\1\0" * 16000


def _wait_for(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class _Stream:
    def __init__(self, opened: list, device) -> None:
        opened.append(device)

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...

    def read(self, n: int):
        time.sleep(0.01)
        return np.zeros((n, 1), dtype=np.int16), False


class _SlowRecognizer:
    """A primeira transcricao so termina quando o teste deixa; as outras sao imediatas."""

    def __init__(self) -> None:
        self.busy, self.release, self.count = threading.Event(), threading.Event(), 0

    def recognize_google(self, _audio, language: str) -> str:
        self.count += 1
        turn = self.count
        if turn == 1:
            self.busy.set()
            assert self.release.wait(10.0)
        return f"comando {turn}"


@pytest.fixture
def rig(monkeypatch: pytest.MonkeyPatch):
    opened: list = []
    monkeypatch.setattr(vl_mod, "sd", types.SimpleNamespace(InputStream=lambda **kw: _Stream(opened, kw["device"])))
    commands: list[str] = []
    listener = WakeWordVoiceListener(mode="ptt", stt_provider="google", mic_device=1, on_command=commands.append)
    rec = _SlowRecognizer()
    listener._recognizer = rec
    assert listener.start()
    listener._audio_queue.put_nowait((UTTERANCE, True, time.monotonic(), 0, False))
    assert rec.busy.wait(3.0)
    yield types.SimpleNamespace(listener=listener, rec=rec, commands=commands, opened=opened)
    rec.release.set()
    listener.stop()


def _speak(listener: WakeWordVoiceListener) -> None:
    listener._audio_queue.put_nowait((UTTERANCE, True, time.monotonic(), 0, False))


def test_changing_microphone_while_transcribing_keeps_listening(rig) -> None:
    """voz/escuta-reinicia-inteira: a fala nova e atendida antes mesmo de a antiga terminar."""
    _speak(rig.listener)  # espera na fila da escuta antiga: e descartada
    rig.listener.update_config(mic_device=2)
    assert _wait_for(lambda: 2 in rig.opened)
    _speak(rig.listener)
    assert _wait_for(lambda: rig.commands == ["comando 2"])

    rig.rec.release.set()
    assert _wait_for(lambda: rig.commands == ["comando 2", "comando 1"])
    _speak(rig.listener)
    assert _wait_for(lambda: rig.commands[-1] == "comando 3")
    assert len(rig.commands) == 3
    assert sum(t.name == "VoiceSTT" for t in threading.enumerate()) == 1


def test_voice_turned_off_and_on_while_transcribing_keeps_listening(rig) -> None:
    """voz/escuta-reinicia-inteira: vale tambem para desligar e religar a voz."""
    rig.listener.stop()
    assert rig.listener.start()
    rig.rec.release.set()
    assert _wait_for(lambda: rig.commands == ["comando 1"])
    _speak(rig.listener)
    assert _wait_for(lambda: rig.commands == ["comando 1", "comando 2"])
    assert _wait_for(lambda: rig.listener.status == "ptt_idle")


def test_transcription_that_ends_after_turning_off_keeps_it_off(rig) -> None:
    """voz/voz-desligada-fica-desligada"""
    rig.listener.stop()
    assert rig.listener.status == "disabled"
    rig.rec.release.set()
    assert _wait_for(lambda: rig.commands == ["comando 1"])
    assert _wait_for(lambda: not any(t.name == "VoiceSTT" for t in threading.enumerate()))
    assert rig.listener.status == "disabled"
    assert not rig.listener.is_running


@pytest.mark.parametrize(
    ("spoken", "command"),
    [
        ("Qual o ápice da curva 3?", "Qual o ápice da curva 3?"),
        ("Qual o apex da curva 3?", "Qual o apex da curva 3?"),
        ("Ápice da curva 3?", "Ápice da curva 3?"),
        ("Avisa o Alex que vou parar", "Avisa o Alex que vou parar"),
        ("Apex, qual o ápice da curva 3?", "qual o apice da curva 3"),
        ("Ápice, troca os pneus", "troca os pneus"),
        ("Ei apex, troca os pneus", "troca os pneus"),
        ("Engenheiro, da pra chegar no fim?", "da pra chegar no fim"),
        ("Apex", "Apex"),
        ("Troca os pneus", "Troca os pneus"),
    ],
)
def test_ptt_call_word_only_counts_when_it_opens_the_sentence(spoken: str, command: str) -> None:
    """voz/ptt-dispensa-chamada"""
    got: list[str] = []
    listener = WakeWordVoiceListener(mode="ptt", on_command=got.append)
    listener._handle_transcript(spoken, is_ptt=True, during_speech=False, speech_end_ts=0.0)
    assert got == [command]


@pytest.mark.parametrize(
    ("spoken", "after"),
    [
        ("Engenheiro, qual o ápice da curva 3?", "qual o apice da curva 3"),
        ("Engenheiro, qual o apex da curva 3?", "qual o apex da curva 3"),
        ("bom dia apex, chama o engenheiro", "chama o engenheiro"),
        ("bom dia ápice troca os pneus", "troca os pneus"),
    ],
)
def test_first_exact_call_word_wins_without_ptt(spoken: str, after: str) -> None:
    """voz/palavra-de-chamada"""
    assert WakeWordVoiceListener()._extract_after_wake_word(spoken) == (True, after)


def test_plus_key_is_a_valid_binding() -> None:
    """voz/tecla-mais-no-atalho: sozinha, no comeco, no meio e no fim do combinado."""
    plus, btn = PttInput("key", 0, "+"), PttInput("joy_btn", 0, 5)
    assert parse_ptt_combo("key:+") == (plus,)
    assert parse_ptt_combo("key:++joy:0:btn:5") == (plus, btn)
    assert parse_ptt_combo("joy:0:btn:5+key:+") == (btn, plus)
    assert parse_ptt_combo("key:a+key:++key:b") == (PttInput("key", 0, "a"), plus, PttInput("key", 0, "b"))
    assert parse_ptt_binding("key:+") == ("key", "+", 0)
    assert format_ptt_binding("key:+") == "Tecla +"
    for combo in ((plus,), (plus, btn), (btn, plus)):
        assert parse_ptt_combo("+".join(i.to_token() for i in combo)) == combo


def test_plus_key_records_until_released_even_if_shift_goes_first(monkeypatch) -> None:
    """voz/tecla-mais-no-atalho: solto o Shift, a mesma tecla chega como '='."""
    hooks: dict = {}

    class Listener:
        def __init__(self, on_press, on_release) -> None:
            hooks.update(press=on_press, release=on_release)

        def start(self) -> None: ...
        def stop(self) -> None: ...

    monkeypatch.setattr(ptt_mod, "pynput_kb", types.SimpleNamespace(Listener=Listener))
    events: list[str] = []
    monitor = PushToTalkMonitor(
        binding="key:+", on_press=lambda: events.append("press"), on_release=lambda: events.append("release")
    )
    assert monitor.start()

    def key(char: str) -> types.SimpleNamespace:
        return types.SimpleNamespace(name=None, vk=187, char=char)

    hooks["press"](key("="))
    assert events == []
    hooks["press"](key("+"))
    hooks["release"](key("="))
    assert events == ["press", "release"]
    hooks["press"](key("+"))
    hooks["release"](key("+"))
    assert events == ["press", "release"] * 2
    monitor.stop()
