"""Fala da voz online: sem pausas entre blocos e com reserva local quando a rede falha."""
from __future__ import annotations

from pathlib import Path
import threading
import types

import numpy as np
import pytest

from src.audio import player as player_mod
from src.audio import tts_client as tts_mod
from src.audio.player import AudioPlayer
from src.audio.tts_client import EdgeTTSClient, GeminiTTSClient, PiperTTSClient, create_offline_backup_tts
import src.main as main_mod

RATE = 24000


def _pcm(seconds: float, value: int = 1000) -> bytes:
    return np.full(int(RATE * seconds), value, dtype=np.int16).tobytes()


class FakeVoice:
    is_configured = True

    def __init__(self, chunks: list[bytes] | Exception, sample_rate: int = RATE) -> None:
        self.chunks = chunks
        self.sample_rate = sample_rate
        self.calls: list[str] = []
        self.unloaded = 0

    def stream_pcm(self, text: str):
        self.calls.append(text)
        if isinstance(self.chunks, Exception):
            raise self.chunks
        yield from self.chunks

    def unload(self) -> bool:
        self.unloaded += 1
        return True


@pytest.fixture
def played(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int]]:
    """Cada reproducao entregue ao Windows, como (amostras, taxa)."""
    log: list[tuple[int, int]] = []
    monkeypatch.setattr(player_mod, "winsound", object())

    def spy(self, audio, sample_rate, channels, cancel_ev=None):
        log.append((len(audio), sample_rate))

    monkeypatch.setattr(AudioPlayer, "_play_winsound", spy)
    return log


def _speak(player: AudioPlayer, text: str = "Box agora.", cancel_ev: threading.Event | None = None) -> None:
    item = player_mod._QueuedAudio(
        priority=1, seq=0, key="k", category="t", cooldown_sec=0.0, kind="tts_stream", text=text, sample_rate=RATE
    )
    player._play_item(item, cancel_ev)


def test_edge_speech_plays_in_one_piece(tmp_path: Path, monkeypatch, played) -> None:
    """voz/fala-sem-picote: 2 s de fala da Edge sao uma reproducao so, nao dez de 200 ms."""
    edge = EdgeTTSClient(sample_rate=RATE)
    monkeypatch.setattr(EdgeTTSClient, "is_configured", property(lambda self: True))
    monkeypatch.setattr(edge, "synthesize_pcm", lambda text: _pcm(2.0))
    _speak(AudioPlayer(cache_dir=tmp_path, tts_client=edge))
    assert played == [(2 * RATE, RATE)]


def test_blocks_already_received_play_together(tmp_path: Path, monkeypatch, played) -> None:
    """voz/fala-sem-picote: o que chegou enquanto o 1o bloco tocava sai numa reproducao so."""
    drained = threading.Event()

    class Streaming(FakeVoice):
        def stream_pcm(self, text: str):
            yield from super().stream_pcm(text)
            drained.set()

    player = AudioPlayer(cache_dir=tmp_path, tts_client=Streaming([_pcm(0.2)] * 6))
    original = player._play_audio_array

    def play_after_all_arrived(*args, **kwargs):
        assert drained.wait(2.0)
        threading.Event().wait(0.05)  # o None do fim entra logo depois do ultimo bloco
        original(*args, **kwargs)

    monkeypatch.setattr(player, "_play_audio_array", play_after_all_arrived)
    _speak(player)
    assert played == [(int(0.2 * RATE), RATE), (RATE, RATE)]


def test_block_that_arrives_late_still_plays(tmp_path: Path, played) -> None:
    """voz/fala-sem-picote: juntar blocos nao perde o que chega depois."""

    class Late(FakeVoice):
        def stream_pcm(self, text: str):
            yield _pcm(0.1)
            threading.Event().wait(0.15)
            yield _pcm(0.3)
            threading.Event().wait(0.15)
            yield _pcm(0.5)

    _speak(AudioPlayer(cache_dir=tmp_path, tts_client=Late([])))
    assert [n for n, _ in played] == [int(0.1 * RATE), int(0.3 * RATE), int(0.5 * RATE)]


@pytest.mark.parametrize("failure", [ConnectionError("sem rede"), []])
def test_online_voice_failure_speaks_with_local_backup(tmp_path: Path, played, failure) -> None:
    """voz/reserva-sem-internet: erro ou audio vazio saem na Piper, na taxa dela."""
    backup = FakeVoice([_pcm(0.5)], sample_rate=22050)
    online = FakeVoice(failure)
    _speak(AudioPlayer(cache_dir=tmp_path, tts_client=online, backup_tts_factory=lambda: backup))
    assert online.calls == backup.calls == ["Box agora."]
    assert played == [(int(0.5 * RATE), 22050)]


def test_failure_without_installed_backup_is_raised(tmp_path: Path, played) -> None:
    """voz/reserva-sem-internet: sem Piper instalada, o erro original sobe para o log."""
    player = AudioPlayer(
        cache_dir=tmp_path, tts_client=FakeVoice(ConnectionError("sem rede")), backup_tts_factory=lambda: None
    )
    with pytest.raises(ConnectionError):
        _speak(player)
    assert played == []


def test_local_voice_failure_does_not_call_backup(tmp_path: Path, monkeypatch, played) -> None:
    """voz/reserva-sem-internet: a reserva e so para a voz online."""
    piper = PiperTTSClient()
    monkeypatch.setattr(PiperTTSClient, "is_configured", property(lambda self: True))
    monkeypatch.setattr(piper, "stream_pcm", FakeVoice(RuntimeError("modelo")).stream_pcm)
    made: list[int] = []
    player = AudioPlayer(cache_dir=tmp_path, tts_client=piper, backup_tts_factory=lambda: made.append(1))
    with pytest.raises(RuntimeError, match="modelo"):
        _speak(player)
    assert made == []


def test_interrupted_speech_does_not_restart_on_backup(tmp_path: Path, played) -> None:
    """voz/reserva-sem-internet + voz/interrupcao-da-fala: cortada enquanto a rede falhava, continua cortada."""
    cancel = threading.Event()

    class Cut(FakeVoice):
        def stream_pcm(self, text: str):
            cancel.set()
            return super().stream_pcm(text)

    backup = FakeVoice([_pcm(0.5)])
    player = AudioPlayer(cache_dir=tmp_path, tts_client=Cut(ConnectionError()), backup_tts_factory=lambda: backup)
    _speak(player, cancel_ev=cancel)
    assert backup.calls == []
    assert played == []


def test_online_voice_rests_after_failure_and_is_tried_again(tmp_path: Path, monkeypatch, played) -> None:
    """voz/pausa-da-voz-online: 30 s direto na reserva; depois, a rede de novo."""
    clock = [100.0]
    monkeypatch.setattr(player_mod.time, "monotonic", lambda: clock[0])
    online, backup = FakeVoice(ConnectionError("sem rede")), FakeVoice([_pcm(0.1)])
    player = AudioPlayer(cache_dir=tmp_path, tts_client=online, backup_tts_factory=lambda: backup)
    _speak(player, "um")
    clock[0] += 29.9
    _speak(player, "dois")
    assert online.calls == ["um"]
    assert backup.calls == ["um", "dois"]

    clock[0] += 0.2
    online.chunks = [_pcm(0.1)]
    _speak(player, "tres")
    assert online.calls == ["um", "tres"]
    assert backup.calls == ["um", "dois"]


def test_backup_voice_is_the_chosen_one_or_the_first_installed(monkeypatch) -> None:
    """voz/reserva-sem-internet: a escolhida, senao a primeira do catalogo, senao nenhuma."""
    installed: set[str] = {"pt_BR-cadu-medium", "pt_BR-jeff-medium"}
    monkeypatch.setattr(PiperTTSClient, "is_configured", property(lambda self: self.voice_name in installed))
    assert create_offline_backup_tts({"audio": {"piper_voice": "pt_BR-jeff-medium"}}).voice_name == "pt_BR-jeff-medium"
    assert create_offline_backup_tts({"audio": {"piper_voice": "pt_BR-faber-medium"}}).voice_name == "pt_BR-cadu-medium"
    installed.clear()
    assert create_offline_backup_tts({}) is None


def test_idle_app_unloads_the_backup_voice(tmp_path: Path) -> None:
    """voz/modelos-em-espera: a Piper de reserva sai da memoria junto com os outros modelos."""
    backup = FakeVoice([_pcm(0.1)])
    player = AudioPlayer(cache_dir=tmp_path, tts_client=FakeVoice(ConnectionError()), backup_tts_factory=lambda: backup)
    assert player.unload_backup_tts() is False
    player._get_backup_tts()
    app = types.SimpleNamespace(
        tts=player.tts_client, audio=player, voice=None, _run_cache_trim_callbacks=lambda: None
    )
    assert main_mod.RaceEngineerApp._unload_idle_voice_models(app) is True
    assert backup.unloaded == 1
    assert player._backup_tts is None


def test_gemini_voice_has_a_time_limit(monkeypatch) -> None:
    """voz/limite-da-voz-gemini: o cliente nasce com limite de 10,5 s."""
    created: list[dict] = []
    genai = types.SimpleNamespace(Client=lambda **kw: created.append(kw) or object())
    sdk_types = types.SimpleNamespace(HttpOptions=lambda timeout: {"timeout": timeout})
    monkeypatch.setattr(tts_mod, "_import_genai", lambda: (genai, sdk_types))
    monkeypatch.setattr(tts_mod, "_is_genai_available", lambda: True)
    GeminiTTSClient(api_key="chave-de-teste")._get_client()
    assert created[0]["http_options"] == {"timeout": 10500}
