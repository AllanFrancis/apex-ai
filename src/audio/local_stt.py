from __future__ import annotations

import importlib.util
import io
import logging
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
import unicodedata
import wave

import numpy as np
import requests

from src.audio.model_paths import (
    DEFAULT_WHISPER_MODEL,
    get_silero_vad_model_path,
    get_whisper_model_dir,
)
from src.telemetry.game import LMU

def _has_package(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False

logger = logging.getLogger(__name__)

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_STT_MODEL = "whisper-large-v3-turbo"

RACING_STT_PROMPT = (
    "iRacing, Apex, engenheiro, box, pit, combustível, litros, pneus, desgaste, composto seco, chuva, "
    "SOF, iRating, Safety Rating, gap, carro da frente, carro de trás, overlay, grid, relative, radar, "
    "delta, mapa da pista, reparo rápido, fast repair, para-brisa, undercut, stint, incidente, "
    "volume, aumentar, abaixar, silenciar, reverter, desfazer, Faber, Cadu, Jeff, Edresson, Helena, Antônio, Francisca, "
    "chat, boa corrida, sorry, thanks, desculpa, obrigado, telemetria, discord, configurações, "
    "entrar no box, apenas abastecer, trocar pneus, "
    "inputs, 60 Hz, Apex AI ao vivo, legenda do rádio, classificação, relativo, pedais e volante, barra do box, barra de delta, frente e trás, dianteiro direito, dianteiro esquerdo, traseiro direito, traseiro esquerdo, "
    "desmarcar tudo, desativar tudo, não fazer nada, pista molhada, composto molhado, "
    "multiclasse, classe, detrás, à frente."
)

# voz/vocabulario-por-jogo: os termos da base que so servem ao iRacing e os que entram no lugar deles
_IRACING_STT_TERMS = frozenset({
    "iRacing", "SOF", "iRating", "Safety Rating", "reparo rápido", "fast repair", "para-brisa", "incidente", "chat",
    "boa corrida", "sorry", "thanks", "desculpa",
})
_LMU_STT_TERMS = (
    "Le Mans Ultimate", "energia virtual", "full course yellow", "amarela geral", "punição", "limites de pista",
    "troca de piloto", "pneu macio", "pneu médio", "pneu duro", "Hypercar", "LMP2", "LMGT3",
)


def racing_stt_prompt(game: str) -> str:
    """Vocabulario da transcricao: base comum mais o do jogo, que vai no fim, a parte que o Whisper nunca corta."""
    if game != LMU:
        return RACING_STT_PROMPT
    common = [t for t in RACING_STT_PROMPT.rstrip(".").split(", ") if t not in _IRACING_STT_TERMS]
    return ", ".join([*common, *_LMU_STT_TERMS]) + "."


# Alucinacoes classicas do Whisper quando recebe silencio / ruido baixo
_SILENCE_HALLUCINATIONS = {
    "obrigado",
    "obrigada",
    "obrigado por assistir",
    "legendas pela comunidade",
    "amem",
    "tchau",
    "ate a proxima",
    "inscreva-se",
    "inscreva se",
    "e isso",
    "valeu",
    "musica",
    "aplausos",
}


def _norm_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (text or "").lower())
    clean = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    clean = re.sub(r"[^\w\s-]", " ", clean)
    return re.sub(r"\s+", " ", clean).strip()


class SileroVADDetector:
    """Detector de voz neural leve (silero_vad_v6.onnx) em CPU, 100% offline."""

    _FRAME_SAMPLES = 512
    _CONTEXT_SAMPLES = 64

    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = model_path if model_path is not None else get_silero_vad_model_path()
        self._session: Any = None
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros((self._CONTEXT_SAMPLES,), dtype=np.float32)
        self._lock = threading.Lock()

    def _ensure_session(self) -> Any:
        if self._session is not None:
            return self._session
        if not _has_package("onnxruntime") or self.model_path is None or not self.model_path.is_file():
            return None
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            opts.enable_cpu_mem_arena = False
            opts.log_severity_level = 4
            self._session = ort.InferenceSession(
                str(self.model_path),
                providers=["CPUExecutionProvider"],
                sess_options=opts,
            )
        except Exception as exc:
            logger.warning("Falha ao carregar Silero VAD (%s): %s", self.model_path, exc)
            self._session = None
        return self._session

    @property
    def is_available(self) -> bool:
        return bool(
            self._session is not None
            or (_has_package("onnxruntime") and self.model_path is not None and self.model_path.is_file())
        )

    def unload(self) -> bool:
        with self._lock:
            had_session = self._session is not None
            self._session = None
            self._h.fill(0.0)
            self._c.fill(0.0)
            self._context.fill(0.0)
        return had_session

    def reset(self) -> None:
        with self._lock:
            self._h.fill(0.0)
            self._c.fill(0.0)
            self._context.fill(0.0)

    def speech_probability(self, pcm_int16: np.ndarray, sample_rate: int = 16000) -> float:
        """Retorna a maior probabilidade de fala (0.0..1.0) no bloco recebido."""
        if pcm_int16.size == 0:
            return 0.0
        with self._lock:
            session = self._ensure_session()
            if session is None:
                return 0.0
            audio = pcm_int16.reshape(-1).astype(np.float32) / 32768.0
            if sample_rate != 16000 and sample_rate > 0:
                n_out = max(1, int(round(audio.size * 16000 / sample_rate)))
                x_old = np.linspace(0.0, 1.0, audio.size, endpoint=False)
                x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
                audio = np.interp(x_new, x_old, audio).astype(np.float32)

            n_frames = audio.size // self._FRAME_SAMPLES
            if n_frames <= 0:
                return 0.0

            usable = audio[: n_frames * self._FRAME_SAMPLES]
            max_prob = 0.0
            for i in range(n_frames):
                frame = usable[i * self._FRAME_SAMPLES : (i + 1) * self._FRAME_SAMPLES]
                window = np.concatenate([self._context, frame]).reshape(1, -1)
                self._context = frame[-self._CONTEXT_SAMPLES :].copy()
                probs, hn, cn = session.run(
                    None,
                    {"input": window, "h": self._h, "c": self._c},
                )
                self._h = hn
                self._c = cn
                prob = float(np.max(probs))
                if prob > max_prob:
                    max_prob = prob
            return max_prob


class LocalWhisperSTT:
    """STT 100% offline usando faster-whisper INT8 na CPU (zero internet)."""

    def __init__(
        self,
        model_name: str = DEFAULT_WHISPER_MODEL,
        model_dir: Path | None = None,
        initial_prompt: str = RACING_STT_PROMPT,
    ) -> None:
        self.model_name = (model_name or DEFAULT_WHISPER_MODEL).strip()
        self.model_dir = Path(model_dir) if model_dir is not None else get_whisper_model_dir(self.model_name)
        self.initial_prompt = initial_prompt
        self._load_lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._model: Any = None

    @property
    def is_configured(self) -> bool:
        return bool(_has_package("faster_whisper") and (self.model_dir / "model.bin").is_file())

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def unload(self) -> bool:
        with self._load_lock:
            with self._infer_lock:
                had_model = self._model is not None
                self._model = None
        return had_model

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._load_lock:
            if self._model is not None:
                return self._model
            if not self.is_configured:
                raise RuntimeError(f"Modelo faster-whisper local ausente em: {self.model_dir}")
            from faster_whisper import WhisperModel

            threads = max(2, min(8, (os.cpu_count() or 4) // 2))
            self._model = WhisperModel(
                str(self.model_dir),
                device="cpu",
                compute_type="int8",
                cpu_threads=threads,
                local_files_only=True,
            )
            return self._model

    def warmup(self) -> None:
        if not self.is_configured:
            return
        try:
            self._ensure_model()
        except Exception as exc:
            logger.warning("Falha no warmup do Whisper local: %s", exc)

    def transcribe_pcm16(
        self,
        pcm_bytes: bytes,
        sample_rate: int = 16000,
        language: str = "pt",
    ) -> str:
        if not pcm_bytes:
            return ""
        pcm = np.frombuffer(pcm_bytes, dtype=np.int16)
        if pcm.size == 0:
            return ""

        audio = pcm.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(audio * audio)))

        if sample_rate != 16000 and sample_rate > 0:
            n_out = max(1, int(round(audio.size * 16000 / sample_rate)))
            x_old = np.linspace(0.0, 1.0, audio.size, endpoint=False)
            x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
            audio = np.interp(x_new, x_old, audio).astype(np.float32)

        # Normalizacao suave de ganho + padding silencioso nas pontas para melhorar 1a e ultima palavra
        if rms > 0.004:
            gain = min(4.0, 0.08 / rms)
            audio = np.clip(audio * gain, -0.98, 0.98).astype(np.float32)
        pad = np.zeros(int(16000 * 0.15), dtype=np.float32)
        audio = np.concatenate([pad, audio, pad])

        lang_code = (language or "pt").split("-")[0].strip().lower() or "pt"
        model = self._ensure_model()
        with self._infer_lock:
            segments, _info = model.transcribe(
                audio,
                language=lang_code,
                task="transcribe",
                beam_size=3,
                best_of=1,
                temperature=0.0,
                vad_filter=False,
                condition_on_previous_text=False,
                without_timestamps=True,
                initial_prompt=self.initial_prompt,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip())

        text = " ".join(text.split()).strip()
        if not text:
            return ""
        if rms < 0.004 and _norm_text(text) in _SILENCE_HALLUCINATIONS:
            return ""
        return text


class GroqWhisperSTT:
    """STT rapido na nuvem via Groq Whisper (whisper-large-v3-turbo), com cooldown e fallback local."""

    def __init__(
        self,
        initial_prompt: str = RACING_STT_PROMPT,
        timeout_sec: tuple[float, float] = (2.5, 6.0),
    ) -> None:
        self.initial_prompt = initial_prompt
        self.timeout_sec = timeout_sec
        self._lock = threading.Lock()
        self._cooldown_until: float = 0.0
        self._last_error: str | None = None

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    def is_in_cooldown(self) -> bool:
        with self._lock:
            return time.monotonic() < self._cooldown_until

    def clear_cooldown(self) -> None:
        with self._lock:
            self._cooldown_until = 0.0
            self._last_error = None

    def _set_cooldown(self, seconds: float, error: str) -> None:
        with self._lock:
            self._cooldown_until = time.monotonic() + max(1.0, float(seconds))
            self._last_error = error

    @staticmethod
    def _pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> tuple[bytes, float]:
        pcm = np.frombuffer(pcm_bytes, dtype=np.int16)
        if pcm.size == 0:
            return b"", 0.0
        sr_out = sample_rate if sample_rate > 0 else 16000
        audio = pcm.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(audio * audio)))
        if rms > 0.004:
            gain = min(4.0, 0.08 / rms)
            audio = np.clip(audio * gain, -0.98, 0.98).astype(np.float32)
        pad = np.zeros(int(sr_out * 0.12), dtype=np.float32)
        padded = np.concatenate([pad, audio, pad])
        out_int16 = np.clip(padded * 32767.0, -32768.0, 32767.0).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr_out)
            wf.writeframes(out_int16.tobytes())
        return buf.getvalue(), rms

    def transcribe_pcm16(
        self,
        pcm_bytes: bytes,
        api_key: str,
        sample_rate: int = 16000,
        language: str = "pt",
    ) -> str:
        clean_key = (api_key or "").strip()
        if not clean_key:
            raise RuntimeError("groq_stt_missing_key")
        if self.is_in_cooldown():
            raise RuntimeError(self.last_error or "groq_stt_cooldown")
        wav_bytes, rms = self._pcm16_to_wav_bytes(pcm_bytes, sample_rate=sample_rate)
        if not wav_bytes:
            return ""
        lang_code = (language or "pt").split("-")[0].strip().lower() or "pt"
        try:
            resp = requests.post(
                GROQ_STT_URL,
                headers={"Authorization": f"Bearer {clean_key}"},
                files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                data={
                    "model": GROQ_STT_MODEL,
                    "language": lang_code,
                    "prompt": self.initial_prompt,
                    "temperature": "0",
                    "response_format": "json",
                },
                timeout=self.timeout_sec,
            )
        except requests.RequestException as exc:
            err = f"groq_stt_network_error:{type(exc).__name__}"
            self._set_cooldown(15.0, err)
            raise RuntimeError(err) from exc

        status = int(resp.status_code)
        if status == 429:
            self._set_cooldown(45.0, "groq_stt_rate_limit")
            raise RuntimeError("groq_stt_rate_limit")
        if status in (401, 403):
            self._set_cooldown(180.0, "groq_stt_auth_error")
            raise RuntimeError("groq_stt_auth_error")
        if status >= 400:
            err = f"groq_stt_http_{status}"
            self._set_cooldown(15.0, err)
            raise RuntimeError(err)

        try:
            payload = resp.json()
        except ValueError as exc:
            err = "groq_stt_invalid_json"
            self._set_cooldown(15.0, err)
            raise RuntimeError(err) from exc

        with self._lock:
            self._last_error = None
        text = " ".join(str(payload.get("text") or "").split()).strip()
        if not text:
            return ""
        if rms < 0.004 and _norm_text(text) in _SILENCE_HALLUCINATIONS:
            return ""
        return text
