from __future__ import annotations

from collections import deque
from collections.abc import Callable
import logging
import queue
import re
import threading
import time
from typing import Any
import unicodedata

import numpy as np

from src.audio.local_stt import GroqWhisperSTT, LocalWhisperSTT, SileroVADDetector, racing_stt_prompt
from src.audio.model_paths import DEFAULT_WHISPER_MODEL
from src.audio.devices import PORTAUDIO_LOCK, list_devices, migrate_saved_device, resolve_device_index
from src.audio.mic_test import rms_of
from src.telemetry.game import IRACING

try:
    import sounddevice as sd
except ImportError:  # pragma: no cover
    sd = None

try:
    import speech_recognition as sr
except ImportError:  # pragma: no cover
    sr = None

logger = logging.getLogger(__name__)

GOOGLE_STT_TIMEOUT_SEC = 8  # prazo de cada chamada ao Google; estourou, a fala e descartada
VALID_VOICE_MODES = ("wake_word", "ptt", "both")
VALID_STT_PROVIDERS = ("whisper", "google")

# Variacoes foneticas comuns devolvidas pelo STT pt-BR sob ruido de motor/volante
_WAKE_ALIASES: dict[str, tuple[str, ...]] = {
    "apex": ("apex", "apice", "apecs", "apeks", "apx", "epex", "atx", "a pecs", "alex", "apexi", "apec"),
    "engenheiro": ("engenheiro", "engenheira", "ingenheiro", "engenheiros"),
}


_PTT_GREETING = r"(?:(?:ei|oi|ola|ok|fala)\W+)?"
# "apice da curva 3" fala do ponto da curva, nao chama o engenheiro
_APEX_OF_CORNER = r"(?!\s+d[aeo]s?\s+(?:curva|chicane|hairpin|grampo|primeira|segunda|terceira|ultima|proxima)\b)"


# Janela aberta pela palavra de chamada dita sozinha, e a folga depois do "Fala, piloto" em que o
# comando dito por cima dele ainda vale.
ARMED_WINDOW_SEC = 8.5
ACK_GRACE_SEC = 6.0
PTT_MIN_HELD_SEC = 0.20  # voz/tamanho-da-gravacao: minimo de audio captado com o botao apertado
# Motivos de `last_discard`: o que foi ouvido e nao virou comando.
DISCARD_NO_WAKE_WORD = "sem_palavra_de_chamada"
DISCARD_TOO_SHORT = "audio_curto"
DISCARD_EMPTY = "transcricao_vazia"
DISCARD_ECHO = "eco"
DISCARD_REASONS = (DISCARD_NO_WAKE_WORD, DISCARD_TOO_SHORT, DISCARD_EMPTY, DISCARD_ECHO)


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", _norm(text)).split()


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    clean = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", clean).strip()


class WakeWordVoiceListener:
    """Captura de voz para o engenheiro: Wake Word ('Apex'/'Engenheiro'), Push-to-Talk ou ambos."""

    def __init__(
        self,
        wake_words: list[str] | None = None,
        on_command: Callable[[str], None] | None = None,
        on_status: Callable[[str, str], None] | None = None,
        mic_device: int | str | None = None,
        energy_threshold: float = 0.015,
        language: str = "pt-BR",
        sample_rate: int = 16000,
        mode: str = "wake_word",
        stt_provider: str = "whisper",
        whisper_model: str = DEFAULT_WHISPER_MODEL,
        silence_timeout_sec: float = 0.90,
        groq_whisper_auto: bool = True,
        get_groq_api_key: Callable[[], str] | None = None,
        should_listen: Callable[[], bool] | None = None,
        should_pause_wake: Callable[[], bool] | None = None,
        on_barge_in: Callable[[], None] | None = None,
        get_spoken_text: Callable[[], str] | None = None,
        on_feedback: Callable[[str, str], str | None] | None = None,
    ) -> None:
        self.wake_words = [w.strip() for w in (wake_words or ["apex", "engenheiro"]) if w.strip()] or ["apex", "engenheiro"]
        self.on_command = on_command
        self.on_status = on_status
        self.mic_device = mic_device
        self._missing_mic_warned: str | None = None
        self.energy_threshold = max(0.002, float(energy_threshold))
        self.language = language
        self.sample_rate = sample_rate
        self.mode = mode if mode in VALID_VOICE_MODES else "wake_word"
        prov = (stt_provider or "whisper").strip().lower()
        self.stt_provider = prov if prov in VALID_STT_PROVIDERS else "whisper"
        self.whisper_model = (whisper_model or DEFAULT_WHISPER_MODEL).strip()
        self.silence_timeout_sec = max(0.5, min(2.5, float(silence_timeout_sec)))
        self.groq_whisper_auto = bool(groq_whisper_auto)
        self.get_groq_api_key = get_groq_api_key
        self.should_listen = should_listen
        self.should_pause_wake = should_pause_wake
        self.on_barge_in = on_barge_in
        self.get_spoken_text = get_spoken_text
        # (motivo, texto ouvido) -> o que o engenheiro respondeu, ou None se ficou calado.
        # Motivos: "wake_only" (so a palavra de chamada) e "not_understood" (transcricao vazia ou falha).
        self.on_feedback = on_feedback

        self._stop_event = threading.Event()
        self._capture_thread: threading.Thread | None = None
        self._stt_thread: threading.Thread | None = None
        self._audio_queue: queue.Queue[tuple[bytes, bool, float, int, bool] | None] = queue.Queue(maxsize=6)
        self._armed_until: float = 0.0
        self._retry_used = False  # "nao peguei" ja dito nesta chamada: so uma vez, para nao responder a ruido
        self._ack_words: set[str] = set()
        self._ack_until: float = 0.0
        self._last_discard: dict[str, object] | None = None
        self._last_rms: float = 0.0
        self._status: str = "disabled"
        self._status_detail: str = ""
        self._mic_error: str = ""  # erro de abertura que persiste; so some quando o microfone abre
        self._warming = False  # modelo local de transcricao carregando
        self._missing_mic: str | None = None
        self._last_heard: str = ""
        self._last_heard_at: float = 0.0
        self._recognizer = sr.Recognizer() if sr is not None else None
        if self._recognizer is not None:
            # Sem prazo, uma conexao engasgada com o Google prende a thread de transcricao para sempre.
            self._recognizer.operation_timeout = GOOGLE_STT_TIMEOUT_SEC
        self._stt_prompt = racing_stt_prompt(IRACING)
        self._local_stt = LocalWhisperSTT(model_name=self.whisper_model, initial_prompt=self._stt_prompt)
        self._groq_stt = GroqWhisperSTT(initial_prompt=self._stt_prompt)
        self._silero_vad = SileroVADDetector()
        self._metrics_lock = threading.Lock()
        self._last_turn_metrics: dict[str, object] | None = None

        self._ptt_lock = threading.Lock()
        self._ptt_active = False
        self._ptt_chunks: list[bytes] = []
        self._ptt_pre_bytes = 0  # quanto de `_ptt_chunks` veio do pre-buffer, antes do aperto
        # voz/teste-de-microfone: janela de teste (`MicTest`) que o laco de captura alimenta; o app a liga aqui.
        self.mic_test: Any = None

    def set_game(self, game: str) -> None:
        """voz/vocabulario-por-jogo: vale na proxima fala, sem recarregar o modelo."""
        self._stt_prompt = racing_stt_prompt(game)
        self._local_stt.initial_prompt = self._groq_stt.initial_prompt = self._stt_prompt

    @staticmethod
    def list_input_devices() -> list[dict[str, object]]:
        """Microfones pelo nome (voz/dispositivo-pelo-nome)."""
        return list_devices(sd, "input")

    @staticmethod
    def saved_mic_name(saved: Any) -> tuple[str | None, bool]:
        """Valor salvo de `voice.mic_device` -> (nome, mudou?); indice antigo vira nome."""
        return migrate_saved_device(sd, saved, "input")

    def _mic_target(self) -> int | None:
        """Indice do PortAudio do microfone escolhido; nome que nao esta na lista cai no padrao do Windows."""
        chosen = self.mic_device
        if chosen is None or isinstance(chosen, int):
            self._missing_mic = None
            return chosen
        index = resolve_device_index(sd, chosen, "input")
        self._missing_mic = chosen if index is None else None
        if index is None and self._missing_mic_warned != chosen:
            self._missing_mic_warned = chosen
            logger.warning("Microfone %r nao esta entre os dispositivos; ouvindo pelo padrao do Windows.", chosen)
        return index

    def _get_valid_groq_key(self) -> str:
        if self.get_groq_api_key is None:
            return ""
        try:
            raw = str(self.get_groq_api_key() or "").strip()
        except Exception:
            return ""
        if len(raw) < 12:
            return ""
        low = raw.lower()
        if any(tok in low for tok in ("placeholder", "your_api_key", "sua_chave", "xxx")):
            return ""
        return raw

    @property
    def groq_key_available(self) -> bool:
        return bool(self._get_valid_groq_key())

    @property
    def active_stt_engine(self) -> str:
        if self.stt_provider == "google":
            return "google"
        if (
            self.stt_provider == "whisper"
            and self.groq_whisper_auto
            and self.groq_key_available
            and not self._groq_stt.is_in_cooldown()
        ):
            return "groq_whisper"
        if self._local_stt.is_configured:
            return "whisper_local"
        return "google"

    @property
    def is_available(self) -> bool:
        if sd is None:
            return False
        if self.stt_provider == "whisper" and (
            self._local_stt.is_configured or (self.groq_whisper_auto and self.groq_key_available)
        ):
            return True
        return sr is not None

    @property
    def is_running(self) -> bool:
        return self._capture_thread is not None and self._capture_thread.is_alive()

    @property
    def is_ptt_active(self) -> bool:
        return self._ptt_active

    @property
    def status(self) -> str:
        # A janela da chamada fecha sozinha; sem isto "armed" ficaria ate a proxima fala transcrita.
        if self._status == "armed" and time.monotonic() >= self._armed_until:
            return "ptt_idle" if self.mode == "ptt" else "listening"
        return self._status

    @property
    def mic_error(self) -> str:
        """Mensagem do erro de abertura do microfone enquanto ele persiste; vazia com o microfone aberto."""
        return self._mic_error

    @property
    def last_rms(self) -> float:
        return self._last_rms

    @property
    def status_detail(self) -> str:
        """O texto que acompanha o status atual (a mensagem do erro, no status `error`)."""
        return self._status_detail

    @property
    def missing_mic(self) -> str | None:
        """Nome do microfone salvo que nao estava entre os dispositivos na ultima abertura; `None` se estava."""
        return self._missing_mic

    @property
    def last_heard(self) -> str:
        """A ultima frase aceita como chamada ou comando; o descartado fica em `last_discard`."""
        return self._last_heard

    @property
    def last_heard_age_sec(self) -> float | None:
        if not self._last_heard:
            return None
        return max(0.0, time.monotonic() - self._last_heard_at)

    def _mark_heard(self, transcript: str) -> None:
        self._last_heard = transcript
        self._last_heard_at = time.monotonic()

    @property
    def last_discard(self) -> dict[str, object] | None:
        """O ultimo audio ouvido e descartado: `reason` (um de DISCARD_REASONS), `heard` e `at` (time.time())."""
        d = self._last_discard
        return dict(d) if d is not None else None

    def _discard(self, reason: str, heard: str = "") -> None:
        self._last_discard = {"reason": reason, "heard": heard, "at": time.time()}

    def _feedback(self, reason: str, heard: str = "") -> str | None:
        if self.on_feedback is None:
            return None
        try:
            return self.on_feedback(reason, heard)
        except Exception as exc:
            logger.warning("Erro no retorno de voz (%s): %s", reason, exc)
            return None

    def _ack_wake(self) -> None:
        """voz/chamada-sozinha-responde: pede a resposta falada e guarda as palavras dela, para reconhecer o eco."""
        self._retry_used = False
        said = self._feedback("wake_only")
        if said:
            self._ack_words = set(_words(said))
            self._ack_until = time.monotonic() + ACK_GRACE_SEC

    def _is_ack_echo(self, transcript: str) -> bool:
        words = _words(transcript)
        return bool(words) and time.monotonic() < self._ack_until and set(words) <= self._ack_words

    def _on_no_transcript(self, *, is_ptt: bool, during_speech: bool, speech_end_ts: float) -> None:
        """voz/retorno-quando-nao-entende: o piloto falou e nada foi reconhecido."""
        self._discard(DISCARD_EMPTY)
        if is_ptt:
            self._feedback("not_understood")
            return
        now = time.monotonic()
        in_window = now < self._armed_until or speech_end_ts < self._armed_until
        if during_speech or not in_window or self._retry_used:
            return
        self._retry_used = True
        if self._feedback("not_understood"):
            self._armed_until = now + ARMED_WINDOW_SEC
            self._set_status("armed", "Aguardando seu comando...")

    def consume_last_turn_metrics(self) -> dict[str, object] | None:
        with self._metrics_lock:
            m = self._last_turn_metrics
            self._last_turn_metrics = None
            return dict(m) if m is not None else None

    def _set_status(self, state: str, detail: str = "") -> None:
        self._status = state
        self._status_detail = detail
        if self.on_status is not None:
            try:
                self.on_status(state, detail)
            except Exception:
                pass

    def _trigger_barge_in(self) -> None:
        if self.on_barge_in is not None:
            try:
                self.on_barge_in()
            except Exception:
                pass

    def _is_self_echo(self, transcript: str) -> bool:
        if self.get_spoken_text is None:
            return False
        nt = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", _norm(transcript))).strip()
        spoken = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", _norm(str(self.get_spoken_text() or "")))).strip()
        if not nt or not spoken or len(nt.split()) < 2:
            return False
        return nt in spoken

    def begin_ptt(self) -> None:
        if not self.is_running or self.mode not in ("ptt", "both"):
            return
        if self.should_listen is not None and not self.should_listen():
            return
        with self._ptt_lock:
            if self._ptt_active:
                return
            self._ptt_active = True
            self._ptt_chunks = []
            self._ptt_pre_bytes = 0
        self._trigger_barge_in()
        self._set_status("ptt_recording", "PTT ativo — fale e solte para enviar...")

    def end_ptt(self) -> None:
        utterance: bytes | None = None
        with self._ptt_lock:
            if not self._ptt_active:
                return
            self._ptt_active = False
            pre_bytes = self._ptt_pre_bytes
            self._ptt_pre_bytes = 0
            if self._ptt_chunks:
                utterance = b"".join(self._ptt_chunks)
                self._ptt_chunks = []

        # voz/tamanho-da-gravacao: o minimo conta so o que foi captado depois do aperto; o pre-buffer
        # vai junto na gravacao aceita, mas sozinho nao faz de um toque acidental uma fala.
        held_bytes = len(utterance) - pre_bytes if utterance else 0
        if utterance and held_bytes >= self.sample_rate * 2 * PTT_MIN_HELD_SEC:
            try:
                self._audio_queue.put_nowait((utterance, True, time.monotonic(), 0, False))
            except queue.Full:
                self._restore_idle_status()
        else:
            self._discard(DISCARD_TOO_SHORT)
            self._restore_idle_status()

    def update_config(
        self,
        *,
        wake_words: list[str] | None = None,
        energy_threshold: float | None = None,
        mic_device: int | str | None = ...,
        mode: str | None = None,
        stt_provider: str | None = None,
        whisper_model: str | None = None,
        silence_timeout_sec: float | None = None,
        groq_whisper_auto: bool | None = None,
    ) -> None:
        if wake_words is not None:
            self.wake_words = [w.strip() for w in wake_words if w.strip()] or ["apex", "engenheiro"]
        if energy_threshold is not None:
            self.energy_threshold = max(0.002, float(energy_threshold))
        if silence_timeout_sec is not None:
            try:
                self.silence_timeout_sec = max(0.5, min(2.5, float(silence_timeout_sec)))
            except (TypeError, ValueError):
                pass
        if groq_whisper_auto is not None:
            self.groq_whisper_auto = bool(groq_whisper_auto)
            if self.groq_whisper_auto:
                self._groq_stt.clear_cooldown()
        if mode is not None and mode in VALID_VOICE_MODES:
            self.mode = mode
        if stt_provider is not None:
            prov = stt_provider.strip().lower()
            if prov in VALID_STT_PROVIDERS:
                prev_prov = self.stt_provider
                self.stt_provider = prov
                if prev_prov == "whisper" and prov != "whisper":
                    self._local_stt.unload()
        if whisper_model is not None and whisper_model.strip() and whisper_model.strip() != self.whisper_model:
            self.whisper_model = whisper_model.strip()
            self._local_stt.unload()
            self._local_stt = LocalWhisperSTT(model_name=self.whisper_model, initial_prompt=self._stt_prompt)
        if mic_device is not ... and mic_device != self.mic_device:
            self.mic_device = mic_device
            if self.is_running:
                self.stop()
                self.start()
        elif self.is_running:
            self._restore_idle_status()

    def start(self) -> bool:
        if not self.is_available:
            self._set_status("unavailable", "Instale sounddevice e SpeechRecognition")
            return False
        if self.is_running:
            return True

        # Fila e parada novas a cada inicio: a thread antiga pode ainda estar transcrevendo.
        self._stop_event = threading.Event()
        self._audio_queue = queue.Queue(maxsize=6)
        session = (self._stop_event, self._audio_queue)
        self._stt_thread = threading.Thread(target=self._stt_loop, args=session, name="VoiceSTT", daemon=True)
        self._capture_thread = threading.Thread(target=self._capture_loop, args=session, name="VoiceCapture", daemon=True)
        self._stt_thread.start()
        self._capture_thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        with self._ptt_lock:
            self._ptt_active = False
            self._ptt_chunks = []
        try:
            self._audio_queue.put_nowait(None)
        except queue.Full:
            pass
        if self._capture_thread is not None:
            self._capture_thread.join(timeout=2.0)
            self._capture_thread = None
        if self._stt_thread is not None:
            self._stt_thread.join(timeout=2.0)
            self._stt_thread = None
        self._set_status("disabled", "Microfone desligado")

    def _capture_loop(
        self,
        stop_event: threading.Event | None = None,
        audio_queue: queue.Queue[tuple[bytes, bool, float, int, bool] | None] | None = None,
    ) -> None:
        assert sd is not None
        stop_event = stop_event or self._stop_event
        audio_queue = audio_queue or self._audio_queue
        block_sec = 0.08
        blocksize = int(self.sample_rate * block_sec)
        pre_buffer: deque[bytes] = deque(maxlen=10)
        recording_chunks: list[bytes] = []
        is_recording = False
        recording_during_speech = False
        silence_blocks = 0
        max_blocks = int(12.0 / block_sec)
        max_barge_blocks = int(4.5 / block_sec)
        use_silero = self._silero_vad.is_available
        max_ptt_blocks = int(12.0 / block_sec)
        noise_floor = self.energy_threshold * 0.45
        if use_silero:
            self._silero_vad.reset()

        consecutive_errors = 0
        use_default_fallback = False

        while not stop_event.is_set():
            stream = None
            target_device = None if use_default_fallback else self._mic_target()
            try:
                with PORTAUDIO_LOCK:
                    stream = sd.InputStream(
                        samplerate=self.sample_rate,
                        channels=1,
                        dtype="int16",
                        blocksize=blocksize,
                        device=target_device,
                    )
                    stream.start()
                if consecutive_errors > 0:
                    logger.info("Microfone reconectado com sucesso (device=%s).", target_device)
                consecutive_errors = 0
                self._mic_error = ""
                is_recording = False
                recording_during_speech = False
                recording_chunks = []
                silence_blocks = 0
                pre_buffer.clear()
                self._restore_idle_status()
                while not stop_event.is_set():
                    data, _ = stream.read(blocksize)
                    # voz/teste-de-microfone: unica excecao ao corte de "sem sessao" logo abaixo.
                    test = self.mic_test
                    testing = test is not None and test.active
                    if testing and test.capture(data.reshape(-1).tobytes()):
                        # "Fale algo": o bloco e so do teste e nunca chega a fila de comandos.
                        self._last_rms = rms_of(data)
                        if is_recording:
                            self._restore_idle_status()  # a frase em curso foi cedida ao teste
                        is_recording = False
                        recording_during_speech = False
                        recording_chunks = []
                        pre_buffer.clear()
                        with self._ptt_lock:
                            self._ptt_active = False
                            self._ptt_chunks = []
                        continue
                    if self.should_listen is not None and not self.should_listen():
                        self._last_rms = rms_of(data) if testing else 0.0
                        is_recording = False
                        recording_during_speech = False
                        recording_chunks = []
                        pre_buffer.clear()
                        with self._ptt_lock:
                            self._ptt_active = False
                            self._ptt_chunks = []
                        continue

                    pcm = data.reshape(-1)
                    rms = float(np.sqrt(np.mean((pcm.astype(np.float32) / 32768.0) ** 2)))
                    self._last_rms = rms
                    raw = pcm.tobytes()

                    with self._ptt_lock:
                        ptt_now = self._ptt_active
                        if ptt_now:
                            if not self._ptt_chunks and pre_buffer:
                                self._ptt_chunks.extend(list(pre_buffer)[-7:])
                                self._ptt_pre_bytes = sum(len(c) for c in self._ptt_chunks)
                            if len(self._ptt_chunks) < max_ptt_blocks:
                                self._ptt_chunks.append(raw)
                            ptt_full = len(self._ptt_chunks) >= max_ptt_blocks
                        else:
                            ptt_full = False

                    if ptt_full:
                        # voz/tamanho-da-gravacao: botao preso ou volante que sumiu nao seguram a escuta alem dos 12 s
                        self.end_ptt()
                    if ptt_now:
                        is_recording = False
                        recording_during_speech = False
                        recording_chunks = []
                        pre_buffer.clear()
                        continue

                    if self.mode == "ptt":
                        pre_buffer.append(raw)
                        continue

                    speaking_now = bool(self.should_pause_wake is not None and self.should_pause_wake())
                    if speaking_now and self.on_barge_in is None:
                        if not is_recording:
                            pre_buffer.clear()
                        continue

                    # Limiar adaptativo suave + Silero VAD: ignora ronco continuo de motor e protege contra eco durante fala
                    if not is_recording:
                        if not speaking_now and rms < self.energy_threshold * 2.0:
                            noise_floor = noise_floor * 0.96 + rms * 0.04
                        eff_thresh = max(self.energy_threshold, min(self.energy_threshold * 2.2, noise_floor * 2.1))
                        start_thresh = max(eff_thresh * 1.35, self.energy_threshold * 1.45) if speaking_now else eff_thresh
                        vad_min = 0.50 if speaking_now else 0.45
                        pre_buffer.append(raw)
                        if rms >= start_thresh:
                            vad_ok = True
                            if use_silero:
                                vad_ok = self._silero_vad.speech_probability(pcm, self.sample_rate) >= vad_min
                            if vad_ok:
                                is_recording = True
                                recording_during_speech = speaking_now
                                silence_blocks = 0
                                recording_chunks = list(pre_buffer)
                                if not speaking_now:
                                    self._set_status("hearing", "Captando voz...")
                    else:
                        recording_during_speech = recording_during_speech or speaking_now
                        eff_thresh = max(self.energy_threshold, min(self.energy_threshold * 2.2, noise_floor * 2.1))
                        active_thresh = max(eff_thresh * 1.35, self.energy_threshold * 1.45) if speaking_now else eff_thresh
                        recording_chunks.append(raw)
                        if use_silero:
                            speech_prob = self._silero_vad.speech_probability(pcm, self.sample_rate)
                            is_silent = speech_prob < 0.28 and rms < active_thresh * 0.65
                        else:
                            is_silent = rms < active_thresh * 0.72
                        if is_silent:
                            silence_blocks += 1
                        else:
                            silence_blocks = 0

                        if speaking_now and recording_during_speech:
                            eff_silence_sec = min(self.silence_timeout_sec, 0.55)
                            eff_max_blocks = max_barge_blocks
                        else:
                            eff_silence_sec = self.silence_timeout_sec if use_silero else max(self.silence_timeout_sec, 1.25)
                            eff_max_blocks = max_blocks
                        silence_limit = max(1, int(round(eff_silence_sec / block_sec)))
                        if silence_blocks >= silence_limit or len(recording_chunks) >= eff_max_blocks:
                            utterance = b"".join(recording_chunks)
                            vad_wait_sec = silence_blocks * block_sec
                            speech_end_ts = time.monotonic() - vad_wait_sec
                            was_during_speech = recording_during_speech
                            is_recording = False
                            recording_during_speech = False
                            recording_chunks = []
                            pre_buffer.clear()
                            if use_silero:
                                self._silero_vad.reset()
                            min_dur_sec = 0.28 if was_during_speech else 0.35
                            if len(utterance) >= self.sample_rate * 2 * min_dur_sec:
                                try:
                                    audio_queue.put_nowait(
                                        (utterance, False, speech_end_ts, int(round(vad_wait_sec * 1000)), was_during_speech)
                                    )
                                except queue.Full:
                                    self._restore_idle_status()
                            elif not was_during_speech:
                                self._discard(DISCARD_TOO_SHORT)
                                self._restore_idle_status()
            except Exception as exc:
                if stop_event.is_set():
                    break
                self._last_rms = 0.0  # sem leitura nao ha nivel: o medidor nao fica preso no ultimo bloco
                consecutive_errors += 1
                use_default_fallback = (
                    self.mic_device is not None
                    and consecutive_errors >= 2
                    and (consecutive_errors % 2 == 0)
                )
                backoff = min(10.0, 1.5 * (2 ** min(consecutive_errors - 1, 3)))
                logger.warning(
                    "Erro no microfone (tentativa %d, fallback_padrao=%s): %s — reconectando em %.1fs.",
                    consecutive_errors,
                    use_default_fallback,
                    exc,
                    backoff,
                )
                if consecutive_errors <= 2:
                    self._set_status("reconnecting", "Reconectando microfone...")
                else:
                    self._mic_error = f"Erro no microfone: {exc}"
                    self._set_status("error", f"Erro no microfone: {exc} (tentando reconectar...)")
                stop_event.wait(backoff)
            finally:
                if stream is not None:
                    with PORTAUDIO_LOCK:
                        try:
                            stream.stop()
                        except Exception:
                            pass
                        try:
                            stream.close()
                        except Exception:
                            pass

    def _restore_idle_status(self) -> None:
        if self._stop_event.is_set():
            self._set_status("disabled", "Microfone desligado")
        elif self._warming:
            self._set_status("loading", "Carregando reconhecimento de voz local...")
        elif self._ptt_active:
            self._set_status("ptt_recording", "PTT ativo — fale e solte para enviar...")
        elif self.mode == "ptt":
            self._set_status("ptt_idle", "Push-to-Talk pronto")
        elif time.monotonic() < self._armed_until:
            self._set_status("armed", "Aguardando seu comando...")
        else:
            self._set_status("listening", f"Ouvindo '{self.wake_words[0]}'...")

    def _extract_after_wake_word(self, transcript: str, *, at_start: bool = False) -> tuple[bool, str]:
        """Texto depois da palavra de chamada; com `at_start`, ela so conta se abrir a frase."""
        norm_text = _norm(transcript)
        exact = [nw for nw in map(_norm, self.wake_words) if nw]
        aliases = [alias for nw in exact for alias in _WAKE_ALIASES.get(nw, ())]
        for words in (exact, aliases):
            if not words:
                continue
            call = rf"\b(?:{'|'.join(map(re.escape, words))})\b"
            match = (
                re.match(rf"\W*{_PTT_GREETING}{call}{_APEX_OF_CORNER}", norm_text)
                if at_start
                else re.search(call, norm_text)
            )
            if match:
                after = norm_text[match.end() :].strip(" ,.:;!?-")
                return True, after
        return False, ""

    def warmup_local_models(self) -> None:
        if (
            self.is_running
            and self.stt_provider == "whisper"
            and self._local_stt.is_configured
            and not self._local_stt.is_loaded
        ):
            self._local_stt.warmup()

    def unload_local_models(self) -> bool:
        unloaded_stt = self._local_stt.unload()
        unloaded_vad = self._silero_vad.unload()
        return bool(unloaded_stt or unloaded_vad)

    def _handle_transcript(
        self,
        transcript: str,
        *,
        is_ptt: bool,
        during_speech: bool,
        speech_end_ts: float,
        stop_event: threading.Event | None = None,
    ) -> bool:
        """Processa transcricao reconhecida com suporte a barge-in seguro contra eco.

        `stop_event` e a parada da escuta que gravou a fala: se ela ja foi desligada, nada volta a "armed".
        """
        if is_ptt:
            self._mark_heard(transcript)
            self._trigger_barge_in()
            found_wake, after = self._extract_after_wake_word(transcript, at_start=True)
            cmd = after if (found_wake and after) else transcript
            self._armed_until = 0.0
            self._dispatch_command(cmd)
            return True

        now = time.monotonic()
        found_wake, command_after = self._extract_after_wake_word(transcript)
        in_window = now < self._armed_until or speech_end_ts < self._armed_until
        if during_speech:
            echo = self._is_self_echo(transcript) or self._is_ack_echo(transcript)
            # voz/chamada-durante-a-fala: por cima do "Fala, piloto" o comando vale, sem repetir a chamada
            over_ack = not found_wake and not echo and in_window and speech_end_ts < self._ack_until
            if over_ack:
                self._mark_heard(transcript)
                self._trigger_barge_in()
                self._armed_until = 0.0
                self._dispatch_command(transcript)
                return True
            if not found_wake or echo:
                logger.debug("STT ignorado durante fala (eco/sem wake word): '%s'", transcript)
                self._discard(DISCARD_ECHO if echo else DISCARD_NO_WAKE_WORD, transcript)
                return False
            self._mark_heard(transcript)
            self._trigger_barge_in()
            if command_after:
                self._armed_until = 0.0
                self._dispatch_command(command_after)
            elif not self._voice_turned_off(stop_event):
                self._armed_until = max(now, speech_end_ts) + ARMED_WINDOW_SEC
                self._set_status("armed", "Sim, piloto? Pode falar o comando...")
                self._ack_wake()
            return True

        if found_wake:
            self._mark_heard(transcript)
            if self.should_pause_wake is not None and self.should_pause_wake():
                self._trigger_barge_in()
            if command_after:
                self._armed_until = 0.0
                self._dispatch_command(command_after)
            elif not self._voice_turned_off(stop_event):
                self._armed_until = max(now, speech_end_ts) + ARMED_WINDOW_SEC
                self._set_status("armed", "Sim, piloto? Pode falar o comando...")
                self._ack_wake()
            return True
        elif in_window:
            if self._is_ack_echo(transcript):
                self._discard(DISCARD_ECHO, transcript)
                return False
            self._mark_heard(transcript)
            if self.should_pause_wake is not None and self.should_pause_wake():
                self._trigger_barge_in()
            self._armed_until = 0.0
            self._dispatch_command(transcript)
            return True
        logger.debug("STT ignorado (sem wake word): '%s'", transcript)
        self._discard(DISCARD_NO_WAKE_WORD, transcript)
        return False

    def _voice_turned_off(self, stop_event: threading.Event | None) -> bool:
        """A escuta que gravou a fala foi parada e nenhuma outra foi ligada depois."""
        return (stop_event or self._stop_event).is_set() and self._stop_event.is_set()

    def transcribe(self, utterance: bytes) -> tuple[str, str]:
        """Texto e motor usado para um trecho PCM de 16 bits (voz/ordem-da-transcricao); erro sobe para quem chama."""
        if self.stt_provider == "whisper":
            groq_key = self._get_valid_groq_key() if self.groq_whisper_auto else ""
            if groq_key and not self._groq_stt.is_in_cooldown():
                try:
                    text = self._groq_stt.transcribe_pcm16(
                        utterance,
                        api_key=groq_key,
                        sample_rate=self.sample_rate,
                        language=self.language,
                    )
                    return text, "groq_whisper"
                except Exception as exc:
                    logger.warning("Groq Whisper falhou (%s) — usando fallback local.", exc)
            if self._local_stt.is_configured:
                text = self._local_stt.transcribe_pcm16(utterance, sample_rate=self.sample_rate, language=self.language)
                return text, "whisper_local"
            if sr is None or self._recognizer is None:
                raise RuntimeError("Groq Whisper indisponivel e modelo Whisper local ausente.")
        elif sr is None or self._recognizer is None:
            raise RuntimeError("SpeechRecognition indisponivel e modelo Whisper local ausente.")
        audio_data = sr.AudioData(utterance, self.sample_rate, 2)
        return self._recognizer.recognize_google(audio_data, language=self.language), "google"

    def _stt_loop(
        self,
        stop_event: threading.Event | None = None,
        audio_queue: queue.Queue[tuple[bytes, bool, float, int, bool] | None] | None = None,
    ) -> None:
        stop_event = stop_event or self._stop_event
        audio_queue = audio_queue or self._audio_queue
        can_listen_now = self.should_listen is None or self.should_listen()
        use_groq_startup = self.groq_whisper_auto and self.groq_key_available
        if can_listen_now and self.stt_provider == "whisper" and self._local_stt.is_configured and not use_groq_startup:
            self._warming = True
            self._set_status("loading", "Carregando reconhecimento de voz local...")
            try:
                self._local_stt.warmup()
            finally:
                self._warming = False
        if not stop_event.is_set():
            self._restore_idle_status()

        while not stop_event.is_set():
            item = audio_queue.get()
            if item is None:
                break
            utterance, is_ptt, speech_end_ts, vad_wait_ms = item[0], item[1], item[2], item[3]
            during_speech = bool(item[4]) if len(item) >= 5 else False
            handled_barge = False
            transcribed = False

            try:
                if is_ptt or not during_speech:
                    self._set_status("transcribing", "Reconhecendo fala...")
                t_stt0 = time.monotonic()
                transcript, used_engine = self.transcribe(utterance)
                stt_ms = int(round((time.monotonic() - t_stt0) * 1000))
                transcript = transcript.strip()
                transcribed = True
                if not transcript:
                    self._on_no_transcript(is_ptt=is_ptt, during_speech=during_speech, speech_end_ts=speech_end_ts)
                    if not during_speech or is_ptt:
                        self._restore_idle_status()
                    continue

                with self._metrics_lock:
                    self._last_turn_metrics = {
                        "input_mode": "ptt" if is_ptt else "wake_word",
                        "speech_end_ts": speech_end_ts,
                        "vad_wait_ms": vad_wait_ms,
                        "stt_ms": stt_ms,
                        "stt_engine": used_engine,
                    }

                handled = self._handle_transcript(
                    transcript,
                    is_ptt=is_ptt,
                    during_speech=during_speech,
                    speech_end_ts=speech_end_ts,
                    stop_event=stop_event,
                )
                if during_speech and handled:
                    handled_barge = True
            except Exception as exc:
                if sr is not None and isinstance(exc, sr.UnknownValueError):
                    pass
                else:
                    # Inclui o prazo estourado do Google: a fala e descartada e a escuta segue.
                    logger.warning("Erro STT: %s", exc)
                if not transcribed:
                    self._on_no_transcript(is_ptt=is_ptt, during_speech=during_speech, speech_end_ts=speech_end_ts)
            finally:
                # "hearing" posto no comeco de uma gravacao que acabou por cima da fala do engenheiro tambem volta ao repouso
                stuck_hearing = self._status == "hearing"
                if time.monotonic() >= self._armed_until and (not during_speech or is_ptt or handled_barge or stuck_hearing):
                    self._restore_idle_status()

    def _dispatch_command(self, command: str) -> None:
        self._set_status("processing", f"Comando: {command}")
        if self.on_command is not None:
            try:
                self.on_command(command)
            except Exception as exc:
                logger.warning("Erro ao processar comando de voz '%s': %s", command, exc)
        self._restore_idle_status()
