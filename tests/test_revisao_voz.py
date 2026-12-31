"""Revisao da voz: prazo do Google, saida que sumiu, voz desligada, audio que religa e leitura do PTT por HID."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import sys
import threading
import time
import types
from urllib.error import URLError

import numpy as np
import pytest

from src.audio import player as player_mod
from src.audio import voice_listener as vl_mod
from src.audio.player import AudioPlayer
from src.audio.tts_client import EdgeTTSClient
from src.audio.voice_listener import GOOGLE_STT_TIMEOUT_SEC, WakeWordVoiceListener
from src.input.ptt import _merge_hid_button_reads, _RawHidReader

RATE = 24000
UTTERANCE = b"\1\0" * 16000


def _wait_for(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


# ---------------------------------------------------------------- escuta


class _Mic:
    def __init__(self, **_kw) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...

    def read(self, n: int):
        time.sleep(0.01)
        return np.zeros((n, 1), dtype=np.int16), False


@pytest.fixture
def listen(monkeypatch: pytest.MonkeyPatch):
    """Escuta ligada com microfone falso; devolve a escuta e os comandos atendidos."""
    monkeypatch.setattr(vl_mod, "sd", types.SimpleNamespace(InputStream=_Mic))
    started: list[WakeWordVoiceListener] = []

    def make(mode: str = "ptt") -> tuple[WakeWordVoiceListener, list[str]]:
        commands: list[str] = []
        listener = WakeWordVoiceListener(mode=mode, stt_provider="google", mic_device=1, on_command=commands.append)
        started.append(listener)
        return listener, commands

    yield make
    for listener in started:
        listener.stop()


def _speak(listener: WakeWordVoiceListener, *, is_ptt: bool = True) -> None:
    listener._audio_queue.put_nowait((UTTERANCE, is_ptt, time.monotonic(), 0, False))


def test_google_recognizer_is_born_with_the_deadline() -> None:
    """voz/transcricao-google-com-prazo"""
    assert GOOGLE_STT_TIMEOUT_SEC == 8
    assert WakeWordVoiceListener()._recognizer.operation_timeout == 8


@pytest.mark.parametrize("failure", [TimeoutError("timed out"), URLError(TimeoutError("timed out"))])
def test_google_call_that_stalls_is_dropped_and_listening_goes_on(listen, monkeypatch, failure) -> None:
    """voz/transcricao-google-com-prazo: o prazo chega ao Google; estourou, a fala some e a proxima e atendida."""
    google_mod = sys.modules[vl_mod.sr.Recognizer.recognize_google.__module__]
    timeouts: list[object] = []

    def stalled_urlopen(_request, timeout=None):
        timeouts.append(timeout)
        raise failure

    monkeypatch.setattr(google_mod, "urlopen", stalled_urlopen)
    listener, commands = listen()
    assert listener.start()
    stt_thread = listener._stt_thread

    _speak(listener)
    assert _wait_for(lambda: timeouts == [8])
    assert _wait_for(lambda: listener.status == "ptt_idle")
    assert commands == []

    listener._recognizer = types.SimpleNamespace(recognize_google=lambda _audio, language: "box agora")
    _speak(listener)
    assert _wait_for(lambda: commands == ["box agora"])
    assert stt_thread.is_alive() and listener._stt_thread is stt_thread
    assert _wait_for(lambda: listener.status == "ptt_idle")


def _call_word_only(listener: WakeWordVoiceListener, session: threading.Event, *, during_speech: bool) -> bool:
    return listener._handle_transcript(
        "Apex", is_ptt=False, during_speech=during_speech, speech_end_ts=time.monotonic(), stop_event=session
    )


@pytest.mark.parametrize("during_speech", [False, True])
def test_call_word_heard_after_turning_off_does_not_arm(during_speech: bool) -> None:
    """voz/voz-desligada-fica-desligada: so a palavra de chamada, com a voz ja desligada."""
    listener = WakeWordVoiceListener(mode="wake_word", should_pause_wake=lambda: False)
    session = listener._stop_event
    session.set()
    listener._set_status("disabled", "Microfone desligado")

    assert _call_word_only(listener, session, during_speech=during_speech)
    assert listener.status == "disabled"
    assert listener._armed_until == 0.0


@pytest.mark.parametrize("during_speech", [False, True])
def test_call_word_with_voice_on_still_arms(during_speech: bool) -> None:
    """voz/voz-desligada-fica-desligada: o outro lado; ligada, ou religada depois de a fala ser gravada, arma."""
    listener = WakeWordVoiceListener(mode="wake_word")
    assert _call_word_only(listener, listener._stop_event, during_speech=during_speech)
    assert listener.status == "armed"

    old_session = listener._stop_event
    old_session.set()
    listener._stop_event = threading.Event()  # o que o start() faz ao religar
    listener._armed_until = 0.0
    listener._set_status("listening")
    assert _call_word_only(listener, old_session, during_speech=during_speech)
    assert listener.status == "armed"
    assert listener._armed_until > time.monotonic()


def test_call_word_transcribed_after_turning_off_keeps_it_off(listen) -> None:
    """voz/voz-desligada-fica-desligada: pela thread de transcricao, com o desligar no meio."""
    busy, release = threading.Event(), threading.Event()

    def slow(_audio, language: str) -> str:
        busy.set()
        assert release.wait(10.0)
        return "Apex"

    listener, commands = listen("wake_word")
    listener._recognizer = types.SimpleNamespace(recognize_google=slow)
    assert listener.start()
    stt_thread = listener._stt_thread
    _speak(listener, is_ptt=False)
    assert busy.wait(3.0)

    listener.stop()
    assert listener.status == "disabled"
    release.set()
    stt_thread.join(3.0)
    assert not stt_thread.is_alive()
    assert listener.status == "disabled"
    assert commands == []


# ---------------------------------------------------------------- saida que sumiu


class _PortAudioError(Exception):
    pass


def _fake_sd(*, missing: bool, stream_cls: type | None = None) -> types.SimpleNamespace:
    def check_output_settings(**_kw) -> None:
        if missing:
            raise _PortAudioError("Invalid device")

    def query_devices(device=None, kind=None):
        if missing:
            raise _PortAudioError(f"Error querying device {device}")
        return {"default_samplerate": RATE, "hostapi": 0, "max_output_channels": 2}

    return types.SimpleNamespace(
        PortAudioError=_PortAudioError,
        check_output_settings=check_output_settings,
        query_devices=query_devices,
        query_hostapis=lambda *_a: {"name": "MME"},
        OutputStream=stream_cls,
    )


@pytest.fixture
def default_out(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Cada reproducao entregue ao som padrao do Windows, em amostras."""
    log: list[int] = []
    monkeypatch.setattr(player_mod, "winsound", object())
    monkeypatch.setattr(AudioPlayer, "_play_winsound", lambda self, audio, **_kw: log.append(len(audio)))
    return log


def _tone(n: int = 480) -> np.ndarray:
    return np.full(n, 1000, dtype=np.int16)


def test_missing_output_device_falls_back_to_default_and_warns_once(monkeypatch, default_out, caplog) -> None:
    """voz/saida-que-sumiu-cai-no-padrao"""
    monkeypatch.setattr(player_mod, "sd", _fake_sd(missing=True))
    player = AudioPlayer(output_device=9999)
    with caplog.at_level(logging.WARNING, logger=player_mod.logger.name):
        player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
        player._play_audio_array(_tone(240), sample_rate=RATE, channels=1)
        assert default_out == [480, 240]
        assert sum("9999" in r.getMessage() for r in caplog.records) == 1

        player.output_device = "Fone que saiu"
        player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
        assert sum("Fone que saiu" in r.getMessage() for r in caplog.records) == 1
    assert len(default_out) == 3


def test_output_device_that_fails_to_open_falls_back(monkeypatch, default_out) -> None:
    """voz/saida-que-sumiu-cai-no-padrao: o dispositivo ainda aparece na lista, mas nao abre."""

    class _WontOpen:
        def __init__(self, **_kw) -> None:
            raise _PortAudioError("Error opening OutputStream")

    monkeypatch.setattr(player_mod, "sd", _fake_sd(missing=False, stream_cls=_WontOpen))
    AudioPlayer(output_device=7)._play_audio_array(_tone(), sample_rate=RATE, channels=1)
    assert default_out == [480]


def test_working_output_device_is_used_and_failure_mid_speech_does_not_replay(monkeypatch, default_out) -> None:
    """voz/saida-que-sumiu-cai-no-padrao: o outro lado; so a falha ao abrir troca de saida."""
    written: list[int] = []

    class _Stream:
        fail_write = False

        def __init__(self, **_kw) -> None: ...
        def start(self) -> None: ...
        def stop(self) -> None: ...
        def close(self) -> None: ...

        def write(self, blk) -> None:
            if self.fail_write:
                raise _PortAudioError("device unplugged")
            written.append(len(blk))

    monkeypatch.setattr(player_mod, "sd", _fake_sd(missing=False, stream_cls=_Stream))
    player = AudioPlayer(output_device=7)
    player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
    assert written == [480] and default_out == []

    _Stream.fail_write = True
    with pytest.raises(_PortAudioError):
        player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
    assert default_out == []


def test_missing_device_without_windows_default_still_raises(monkeypatch) -> None:
    """voz/saida-que-sumiu-cai-no-padrao: sem o som padrao do Windows nao ha para onde cair."""
    monkeypatch.setattr(player_mod, "sd", _fake_sd(missing=True))
    monkeypatch.setattr(player_mod, "winsound", None)
    with pytest.raises(player_mod._OutputDeviceUnavailable):
        AudioPlayer(output_device=9999)._play_audio_array(_tone(), sample_rate=RATE, channels=1)


# ---------------------------------------------------------------- audio religa limpo


def _item(key: str, *, one_shot: bool = False) -> player_mod._QueuedAudio:
    return player_mod._QueuedAudio(
        priority=1, seq=0, key=key, category="t", cooldown_sec=0.0, kind="pcm", pcm_bytes=b"\0\0", one_shot=one_shot
    )


def _audio_workers() -> int:
    return sum(t.name == "RaceEngineerAudio" and t.is_alive() for t in threading.enumerate())


def test_stop_during_speech_and_start_again_leaves_one_live_worker(tmp_path: Path, monkeypatch) -> None:
    """voz/audio-religa-limpo: a parada antiga nao derruba o worker novo, e o antigo nao fica de sobra."""
    played: list[str] = []
    talking, release = threading.Event(), threading.Event()

    def slow_play(self, item, cancel_ev=None) -> None:
        if item.key == "lenta":
            talking.set()
            assert release.wait(10.0)
        played.append(item.key)

    monkeypatch.setattr(AudioPlayer, "_play_item", slow_play)
    before = _audio_workers()
    player = AudioPlayer(cache_dir=tmp_path, dry_run=True)
    player.start()
    old_worker = player._worker
    player._queue.put(_item("lenta"))
    assert talking.wait(3.0)

    player.stop(timeout=0.05)  # o worker ainda esta na fala: a parada fica na fila
    player.start()
    new_worker = player._worker
    assert new_worker is not old_worker
    release.set()
    old_worker.join(3.0)
    assert not old_worker.is_alive()

    item = _item("nova")
    item.enqueued_gen = player._speech_gen
    player._queue.put(item)
    assert _wait_for(lambda: played == ["lenta", "nova"])
    assert new_worker.is_alive()
    assert _audio_workers() == before + 1
    player.stop()
    assert _wait_for(lambda: _audio_workers() == before)


def test_stop_and_start_when_idle_keeps_working(tmp_path: Path) -> None:
    """voz/audio-religa-limpo: religar varias vezes, sem fala em andamento."""
    played: list[str] = []
    player = AudioPlayer(cache_dir=tmp_path, dry_run=True, on_play_callback=lambda key, _text: played.append(key))
    for turn in range(3):
        player.start()
        item = _item(f"fala{turn}")
        item.enqueued_gen = player._speech_gen
        player._queue.put(item)
        assert _wait_for(lambda: len(played) == turn + 1)
        assert player._worker.is_alive()
        player.stop()
    assert played == ["fala0", "fala1", "fala2"]
    player.start()  # a parada que o worker nao chegou a ler sai da fila aqui
    assert player._queue.qsize() == 0
    time.sleep(0.1)
    assert player._worker.is_alive()
    player.stop()


def test_held_alerts_released_keep_key_until_played_and_dropped_free_it(tmp_path: Path) -> None:
    """voz/audio-religa-limpo: aviso retido que volta a fila segue pendente; o que e largado solta a chave."""
    player = AudioPlayer(cache_dir=tmp_path, dry_run=True)

    def hold(key: str) -> None:
        player._pending_keys.add(key)
        player._held_alerts.append(_item(key, one_shot=True))

    hold("pit_aberto")
    player._release_held_alerts()
    assert player._held_alerts == [] and player._queue.qsize() == 1
    assert "pit_aberto" in player._pending_keys
    player._queue.get_nowait()
    player._queue.task_done()
    player._pending_keys.clear()

    hold("bandeira")
    player._stop_event.set()
    player._release_held_alerts()  # o timer disparou com o player ja parado
    assert player._held_alerts == [] and player._queue.qsize() == 0
    assert player._pending_keys == set()

    player._stop_event.clear()
    hold("combustivel")
    player._pending_keys.add("outra_na_fila")
    player.stop()
    assert player._held_alerts == []
    assert player._pending_keys == {"outra_na_fila"}


def test_discarded_edge_client_ends_its_loop_and_thread() -> None:
    """voz/audio-religa-limpo: unload() encerra o laco; a fala seguinte cria outro."""
    client = EdgeTTSClient()
    assert client.unload() is False  # nada aberto ainda: nada a encerrar
    loop = client._ensure_loop()
    thread = client._loop_thread
    assert thread.is_alive() and loop.is_running()

    in_flight = asyncio.run_coroutine_threadsafe(asyncio.sleep(0.15, "pronto"), loop)
    assert client.unload() is True
    assert in_flight.result(timeout=2.0) == "pronto"  # a sintese em andamento termina, nao e cancelada
    thread.join(2.0)
    assert not thread.is_alive()
    assert loop.is_closed()
    assert client._loop is None and client._loop_thread is None
    assert client.close() is False

    loop2 = client._ensure_loop()
    thread2 = client._loop_thread
    assert loop2 is not loop and loop2.is_running()
    assert client.close() is True
    assert not thread2.is_alive() and loop2.is_closed()


@pytest.mark.parametrize(
    "cuts",
    [(5, 8), (1, 2), (3,), (4, 10), (1, 4, 9)],
    ids=["impar-impar", "um-byte", "primeiro-impar", "pares", "tres-cortes"],
)
@pytest.mark.parametrize("total_bytes", [24, 25])
def test_odd_sized_stream_block_keeps_the_spare_byte_for_the_next(tmp_path, monkeypatch, cuts, total_bytes) -> None:
    """voz/audio-religa-limpo: bloco PCM impar nao quebra a fala nem desalinha as amostras."""
    pcm = bytes(range(1, total_bytes + 1))
    edges = [0, *cuts, len(pcm)]
    blocks = [pcm[a:b] for a, b in zip(edges, edges[1:])]
    heard: list[np.ndarray] = []
    monkeypatch.setattr(AudioPlayer, "_play_audio_array", lambda self, audio, **_kw: heard.append(np.array(audio)))

    player = AudioPlayer(cache_dir=tmp_path)
    player._play_stream_overlapped(blocks[0], iter(blocks[1:]), RATE)

    whole = len(pcm) - len(pcm) % 2
    assert np.concatenate(heard).tobytes() == pcm[:whole]


# ---------------------------------------------------------------- PTT por HID


@pytest.mark.parametrize(
    ("reads", "expected"),
    [
        ([], None),
        ([None], None),
        ([None, None], None),
        ([frozenset()], frozenset()),
        ([frozenset({3})], frozenset({3})),
        ([None, frozenset({3})], frozenset({3})),
        ([frozenset({3}), None], frozenset({3})),
        ([frozenset(), None], frozenset()),
        ([frozenset({1}), frozenset({2, 5})], frozenset({1, 2, 5})),
    ],
)
def test_hid_batch_only_counts_reports_that_could_be_read(reads, expected) -> None:
    """voz/ptt-hid-leitura-que-falha"""
    assert _merge_hid_button_reads(reads) == expected


def test_hid_report_that_fails_to_read_neither_presses_nor_releases() -> None:
    """voz/ptt-hid-leitura-que-falha: o botao segue apertado ate uma leitura boa dizer que soltou."""
    changes: list[tuple[str, frozenset[int]]] = []
    reader = _RawHidReader(on_change=lambda dev, btns: changes.append((dev, btns)))
    dev = "0eb7:0001"

    assert reader._set_buttons(dev, _merge_hid_button_reads([None])) is False  # falha antes de qualquer leitura
    assert reader.get_all_pressed() == {} and changes == []

    assert reader._set_buttons(dev, _merge_hid_button_reads([frozenset({3})])) is True
    assert reader._set_buttons(dev, _merge_hid_button_reads([None])) is False  # relatorio de outro report ID
    assert reader._set_buttons(dev, _merge_hid_button_reads([None, None])) is False
    assert reader.get_pressed(dev) == frozenset({3})
    assert changes == [(dev, frozenset({3}))]

    assert reader._set_buttons(dev, _merge_hid_button_reads([frozenset({3})])) is False  # repetida: sem aviso
    assert reader._set_buttons(dev, _merge_hid_button_reads([frozenset()])) is True
    assert reader.get_pressed(dev) == frozenset()
    assert changes == [(dev, frozenset({3})), (dev, frozenset())]

    reader._set_buttons("046d:c24f", frozenset({1}))
    reader._set_buttons(dev, None)
    assert reader.get_all_pressed() == {dev: frozenset(), "046d:c24f": frozenset({1})}
