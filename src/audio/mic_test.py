"""Teste de microfone pedido pela janela do PC (voz/teste-de-microfone).

E a unica excecao a voz/surdo-sem-simulador: com a janela aberta o nivel e medido mesmo sem
sessao, e o "fale algo" grava alguns segundos que vao so para o teste, nunca para a fila de comandos.
Com a escuta ligada quem alimenta o teste e o laco de captura dela (um stream so); com a escuta
desligada, um stream proprio, aberto e fechado sob `PORTAUDIO_LOCK`, que cede quando a escuta liga.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import numpy as np

from src.audio.devices import PORTAUDIO_LOCK

logger = logging.getLogger(__name__)

METER_WINDOW_SEC = 5.0  # cada pedido do medidor abre (ou renova) a janela por este tempo
LISTEN_SEC = 4.0  # duracao da gravacao do "fale algo"
BLOCK_SEC = 0.08


def rms_of(pcm: Any) -> float:
    """Nivel (0 a 1) de um bloco PCM de 16 bits."""
    arr = np.asarray(pcm, dtype=np.int16).reshape(-1)
    if arr.size == 0:
        return 0.0
    return float(np.sqrt(np.mean((arr.astype(np.float32) / 32768.0) ** 2)))


def peak_rms(audio: bytes, sample_rate: int) -> float:
    """O bloco mais alto de uma gravacao PCM de 16 bits: diz se houve som acima da sensibilidade."""
    block = max(2, int(sample_rate * BLOCK_SEC) * 2)
    usable = len(audio) - (len(audio) % 2)
    return max((rms_of(np.frombuffer(audio[i : min(i + block, usable)], dtype=np.int16)) for i in range(0, usable, block)), default=0.0)


class MicTest:
    """Janela de teste do microfone: nivel ao vivo e gravacao curta, sem comando, IA nem feed."""

    def __init__(
        self,
        get_listener: Callable[[], Any],
        get_sd: Callable[[], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._get_listener = get_listener
        self._get_sd = get_sd  # lido a cada abertura: os testes trocam o `sounddevice` da escuta
        self._clock = clock
        self._sleep = sleep
        self._until = 0.0
        self._lock = threading.Lock()
        self._chunks: list[bytes] | None = None
        self._probe: threading.Thread | None = None
        self._probe_rms = 0.0
        self._probe_closing = False
        self._listen_lock = threading.Lock()
        # Por que o stream proprio nao abriu ou parou de ler; vazio quando ele esta lendo.
        self.error = ""

    @property
    def active(self) -> bool:
        return self._clock() < self._until

    @property
    def recording(self) -> bool:
        return self._chunks is not None and self.active

    def open_meter(self, seconds: float = METER_WINDOW_SEC, *, wait: bool = False) -> None:
        """Abre ou renova a janela; nunca a encurta. Sem escuta ligada, sobe o stream proprio.

        `wait` espera um stream que esta fechando para abrir outro ja (quem grava nao pode perder o comeco).
        """
        self._until = max(self._until, self._clock() + max(0.0, float(seconds)))
        self._ensure_probe(wait=wait)

    def close(self) -> None:
        self._until = 0.0
        with self._lock:
            self._chunks = None

    def capture(self, raw: bytes) -> bool:
        """Entrega um bloco do microfone ao teste. True: o bloco e so do teste (gravando o "fale algo")."""
        if not self.active:
            return False
        with self._lock:
            if self._chunks is None:
                return False
            self._chunks.append(raw)
            return True

    def level(self) -> float:
        """Nivel do stream proprio; 0 fora da janela. Com a escuta ligada o nivel e o `last_rms` dela."""
        return self._probe_rms if self.active else 0.0

    def record(self, seconds: float = LISTEN_SEC) -> bytes | None:
        """Grava `seconds` do microfone, bloqueando quem chama. None: ja ha uma gravacao em curso."""
        if not self._listen_lock.acquire(blocking=False):
            return None
        try:
            with self._lock:
                self._chunks = []
            self.open_meter(seconds + 1.0, wait=True)
            self._sleep(seconds)
            with self._lock:
                chunks, self._chunks = self._chunks or [], None
            return b"".join(chunks)
        finally:
            with self._lock:
                self._chunks = None
            self._listen_lock.release()

    def _ensure_probe(self, *, wait: bool = False) -> None:
        listener = self._get_listener()
        sd = self._get_sd() if self._get_sd is not None else None
        if sd is None or listener is None or bool(getattr(listener, "is_running", False)):
            self.error = ""  # com a escuta ligada o erro do microfone e o dela (`voice.problem`)
            return
        old = self._probe
        if wait and old is not None and old.is_alive() and self._probe_closing:
            old.join(timeout=1.5)
        with self._lock:
            if self._probe is not None and self._probe.is_alive():
                return
            self._probe_closing = False
            self._probe = threading.Thread(target=self._probe_loop, args=(listener, sd), name="MicTestProbe", daemon=True)
            self._probe.start()

    def _probe_loop(self, listener: Any, sd: Any) -> None:
        sample_rate = int(getattr(listener, "sample_rate", 16000) or 16000)
        blocksize = int(sample_rate * BLOCK_SEC)
        try:
            # Cada volta abre o microfone escolhido naquele momento: trocou de microfone, o medidor troca junto.
            while self.active and not bool(getattr(listener, "is_running", False)):
                chosen = getattr(listener, "mic_device", None)
                if not self._probe_device(listener, sd, chosen, sample_rate, blocksize):
                    break
        finally:
            self._probe_closing = True
            self._probe_rms = 0.0

    def _probe_device(self, listener: Any, sd: Any, chosen: Any, sample_rate: int, blocksize: int) -> bool:
        """Le o microfone `chosen` ate a janela fechar, a escuta ligar ou a escolha mudar. False: nao abriu."""
        stream = None
        try:
            target = listener._mic_target() if hasattr(listener, "_mic_target") else None
            with PORTAUDIO_LOCK:
                stream = sd.InputStream(
                    samplerate=sample_rate, channels=1, dtype="int16", blocksize=blocksize, device=target
                )
                stream.start()
            self.error = ""
            # A escuta ligou: ela abre o proprio stream e passa a alimentar o teste.
            while (
                self.active
                and not bool(getattr(listener, "is_running", False))
                and getattr(listener, "mic_device", None) == chosen
            ):
                data, _ = stream.read(blocksize)
                pcm = np.asarray(data, dtype=np.int16).reshape(-1)
                self._probe_rms = rms_of(pcm)
                self.capture(pcm.tobytes())
            return True
        except Exception as exc:
            if self.error != str(exc):  # a tela renova a janela a cada 2 s: o mesmo erro vai ao log uma vez
                logger.warning("Teste de microfone: falha ao abrir ou ler o microfone: %s", exc)
            self.error = str(exc) or "erro desconhecido"
            return False
        finally:
            self._probe_rms = 0.0
            if stream is not None:
                with PORTAUDIO_LOCK:
                    for closing in (stream.stop, stream.close):
                        try:
                            closing()
                        except Exception:
                            pass
