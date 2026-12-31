from __future__ import annotations

from pathlib import Path
import sys
import time

import pytest

from src.audio.player import AudioPlayer

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="reproducao WinMM so existe no Windows")

RATE = 24000


def _silence(seconds: float) -> bytes:
    return b"\0\0" * int(RATE * seconds)


def _player(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, log: list[tuple[float, float]]) -> AudioPlayer:
    """Player real (sem dry_run) que registra a duracao pedida e a tocada de cada audio."""
    player = AudioPlayer(cache_dir=tmp_path)
    original = player._play_winmm_cancellable

    def spy(wav_bytes, duration_sec, cancel_ev=None) -> None:
        t0 = time.monotonic()
        try:
            original(wav_bytes, duration_sec, cancel_ev)
        except RuntimeError:
            log.append((duration_sec, -1.0))
            raise
        log.append((duration_sec, time.monotonic() - t0))

    monkeypatch.setattr(player, "_play_winmm_cancellable", spy)
    return player


def test_interrupted_speech_stops_at_once_and_next_one_plays_in_full(tmp_path: Path, monkeypatch) -> None:
    log: list[tuple[float, float]] = []
    with _player(tmp_path, monkeypatch, log) as player:
        player.enqueue_pcm(_silence(3.0), key="longa", sample_rate=RATE)
        time.sleep(0.4)
        assert player.interrupt_speech() is True
        player.enqueue_pcm(_silence(0.5), key="proxima", sample_rate=RATE)
        assert player.wait_until_idle(4.0)
    if any(played < 0 for _d, played in log):
        pytest.skip("maquina sem dispositivo de audio")
    (_long, cut), (_short, full) = log
    assert cut < 1.0
    assert full >= 0.5


def test_closing_the_app_does_not_wait_for_the_sentence(tmp_path: Path, monkeypatch) -> None:
    player = _player(tmp_path, monkeypatch, [])
    player.start()
    player.enqueue_pcm(_silence(3.0), key="longa", sample_rate=RATE)
    time.sleep(0.3)
    t0 = time.monotonic()
    player.stop()
    assert time.monotonic() - t0 < 1.0
