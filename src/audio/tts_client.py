from __future__ import annotations

from abc import ABC, abstractmethod
import argparse
import asyncio
from collections import OrderedDict
from collections.abc import Iterator
import importlib.util
import inspect
import io
import json
import logging
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
import wave

from dotenv import load_dotenv

from src.audio.alerts import (
    FIXED_ALERTS,
    PHRASE_BOOK,
    STYLE_BANTER,
    STYLE_PARTNER,
    STYLE_SERIOUS,
    normalize_style,
)
from src.audio.model_paths import (
    DEFAULT_PIPER_VOICE,
    configure_espeak_data_env,
    get_piper_model_paths,
    is_piper_model_available,
)

VOICE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "piper:pt_BR-faber-medium",
        "provider": "piper",
        "voice": "pt_BR-faber-medium",
        "label": "Faber (Padrão · Offline Local)",
        "lang": "pt-BR",
        "mode": "offline",
        "gender": "M",
        "size_mb": 63,
    },
    {
        "id": "piper:pt_BR-cadu-medium",
        "provider": "piper",
        "voice": "pt_BR-cadu-medium",
        "label": "Cadu (Grave Local)",
        "lang": "pt-BR",
        "mode": "offline",
        "gender": "M",
        "size_mb": 63,
    },
    {
        "id": "piper:pt_BR-jeff-medium",
        "provider": "piper",
        "voice": "pt_BR-jeff-medium",
        "label": "Jeff (Ágil Local)",
        "lang": "pt-BR",
        "mode": "offline",
        "gender": "M",
        "size_mb": 63,
    },
    {
        "id": "piper:pt_BR-edresson-medium",
        "provider": "piper",
        "voice": "pt_BR-edresson-medium",
        "label": "Edresson (Suave Local)",
        "lang": "pt-BR",
        "mode": "offline",
        "gender": "M",
        "size_mb": 63,
    },
    {
        "id": "piper:pt_BR-helena-medium",
        "provider": "piper",
        "voice": "pt_BR-helena-medium",
        "label": "Helena (Feminina Local)",
        "lang": "pt-BR",
        "mode": "offline",
        "gender": "F",
        "size_mb": 63,
    },
    {
        "id": "edge:pt-BR-AntonioNeural",
        "provider": "edge",
        "voice": "pt-BR-AntonioNeural",
        "label": "Antônio (BR Online)",
        "lang": "pt-BR",
        "mode": "online",
        "gender": "M",
        "size_mb": 0,
    },
    {
        "id": "edge:pt-BR-FranciscaNeural",
        "provider": "edge",
        "voice": "pt-BR-FranciscaNeural",
        "label": "Francisca (BR Online)",
        "lang": "pt-BR",
        "mode": "online",
        "gender": "F",
        "size_mb": 0,
    },
    {
        "id": "edge:pt-PT-DuarteNeural",
        "provider": "edge",
        "voice": "pt-PT-DuarteNeural",
        "label": "Duarte (PT Online)",
        "lang": "pt-PT",
        "mode": "online",
        "gender": "M",
        "size_mb": 0,
    },
    {
        "id": "edge:pt-PT-RaquelNeural",
        "provider": "edge",
        "voice": "pt-PT-RaquelNeural",
        "label": "Raquel (PT Online)",
        "lang": "pt-PT",
        "mode": "online",
        "gender": "F",
        "size_mb": 0,
    },
)


def _has_package(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _is_edge_runtime_available() -> bool:
    return _has_package("edge_tts") and _has_package("av")


def _is_piper_runtime_available() -> bool:
    return _has_package("piper_tts") or _has_package("piper")


def _is_genai_available() -> bool:
    return _has_package("google.genai")


def _import_edge_tts() -> Any:
    import edge_tts as _edge_tts
    return _edge_tts


def _import_av() -> Any:
    import av as _av
    return _av


def _import_genai() -> tuple[Any, Any]:
    from google import genai as _genai
    from google.genai import types as _types
    return _genai, _types


def _import_piper() -> tuple[Any, Any, Any]:
    try:
        from piper_tts import PiperVoice as _pv, SynthesisConfig as _sc
        try:
            from piper_tts.config import PiperConfig as _pc
        except ImportError:
            _pc = None
        return _pv, _sc, _pc
    except ImportError:
        from piper import PiperVoice as _pv, SynthesisConfig as _sc  # type: ignore[no-redef]
        try:
            from piper.config import PiperConfig as _pc  # type: ignore[no-redef]
        except ImportError:
            _pc = None
        return _pv, _sc, _pc


def list_voice_catalog() -> list[dict[str, Any]]:
    """Lista as vozes suportadas com status real de disponibilidade local/online."""
    edge_ready = _is_edge_runtime_available()
    piper_ready = _is_piper_runtime_available()
    items: list[dict[str, Any]] = []
    for entry in VOICE_CATALOG:
        if entry["provider"] == "piper":
            installed = bool(piper_ready and is_piper_model_available(entry["voice"]))
        else:
            installed = edge_ready
        items.append({**entry, "installed": installed})
    return items

logger = logging.getLogger(__name__)

try:
    import aiohttp
except ImportError:  # pragma: no cover
    aiohttp = None


_GEMINI_TTS_TIMEOUT_MS = 10500  # o padrao do SDK e esperar para sempre

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    """Divide texto em frases curtas preservando numeros decimais (ex: 22.5) e tempos (1:33.4)."""
    clean = " ".join((text or "").strip().split())
    if not clean:
        return []
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(clean) if p.strip()]
    # Junta fragmentos muito curtos com a frase seguinte para manter prosodia natural no radio
    merged: list[str] = []
    for part in parts:
        if merged and len(merged[-1]) < 12 and not merged[-1].endswith(("?", "!")):
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    return merged or [clean]


DEFAULT_STYLE_INSTRUCTION = (
    "Fale em Português do Brasil com voz firme, ágil, clara e objetiva "
    "de engenheiro de corrida falando pelo rádio de equipe com o piloto na pista. "
    "Sem teatralidade exagerada, ritmo natural de rádio de corrida:"
)
# Instrucao da voz Gemini por estilo do engenheiro; o "serio" guarda a de antes.
STYLE_INSTRUCTIONS: dict[str, str] = {
    STYLE_SERIOUS: DEFAULT_STYLE_INSTRUCTION,
    STYLE_PARTNER: (
        "Fale em Português do Brasil com voz firme, ágil e clara, em tom próximo e descontraído "
        "de engenheiro de corrida parceiro do piloto, falando pelo rádio de equipe com ele na pista. "
        "Sem teatralidade exagerada, ritmo natural de rádio de corrida:"
    ),
    STYLE_BANTER: (
        "Fale em Português do Brasil com voz ágil e clara, em tom solto, animado e bem-humorado "
        "de engenheiro de corrida amigo do piloto, falando pelo rádio de equipe com ele na pista. "
        "Sem gritar e sem teatralidade exagerada, ritmo natural de rádio de corrida:"
    ),
}


def gemini_style_instruction(style: str | None = None) -> str:
    """Instrucao de estilo da voz Gemini para o estilo pedido ou, sem ele, o do engenheiro agora."""
    return STYLE_INSTRUCTIONS[normalize_style(style if style is not None else PHRASE_BOOK.style)]


class BaseTTSClient(ABC):
    """Interface comum para provedores de voz (Edge Neural TTS ou Gemini TTS)."""

    def __init__(self, voice_name: str, sample_rate: int = 24000) -> None:
        self.voice_name = voice_name
        self.sample_rate = sample_rate

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Indica se o provedor esta pronto para sintetizar voz."""

    @abstractmethod
    def synthesize_pcm(self, text: str) -> bytes:
        """Gera audio PCM 16-bit mono completo para um texto."""

    @abstractmethod
    def stream_pcm(self, text: str) -> Iterator[bytes]:
        """Faz streaming de chunks PCM 16-bit mono."""

    def save_wav(self, pcm_bytes: bytes, output_path: Path) -> Path:
        """Grava PCM 16-bit mono em arquivo .wav padrao."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit signed PCM
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm_bytes)
        return output_path

    def generate_wav(self, text: str, output_path: Path) -> Path:
        pcm = self.synthesize_pcm(text)
        return self.save_wav(pcm, output_path)

    def pregenerate_cache(
        self,
        cache_dir: Path,
        alert_ids: list[str] | None = None,
        force: bool = False,
        delay_between_calls_sec: float = 0.25,
    ) -> dict[str, Path]:
        """Pre-gera arquivos .wav locais para os alertas fixos do Caminho 1."""
        cache_dir.mkdir(parents=True, exist_ok=True)
        selected = alert_ids if alert_ids is not None else list(FIXED_ALERTS.keys())
        generated: dict[str, Path] = {}

        for idx, alert_id in enumerate(selected):
            if alert_id not in FIXED_ALERTS:
                raise KeyError(f"Alerta desconhecido: {alert_id}")
            alert = FIXED_ALERTS[alert_id]
            target = cache_dir / f"{alert.alert_id}.wav"
            if target.exists() and not force:
                generated[alert_id] = target
                continue

            self.generate_wav(alert.text, target)
            generated[alert_id] = target
            if delay_between_calls_sec > 0 and idx < len(selected) - 1:
                time.sleep(delay_between_calls_sec)

        return generated


class EdgeTTSClient(BaseTTSClient):
    """Cliente de voz neural gratuita (Microsoft Edge TTS) com loop persistente, keep-alive e cache LRU."""

    def __init__(
        self,
        voice_name: str = "pt-BR-AntonioNeural",
        rate: str = "+18%",
        pitch: str = "+0Hz",
        sample_rate: int = 24000,
        cache_max_entries: int = 24,
    ) -> None:
        super().__init__(voice_name=voice_name, sample_rate=sample_rate)
        self.rate = rate
        self.pitch = pitch
        self._cache_max_entries = max(0, int(cache_max_entries))
        self._cache_lock = threading.Lock()
        self._pcm_cache: OrderedDict[tuple[str, str, str, str], bytes] = OrderedDict()
        self._loop_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._connector: object | None = None

    @property
    def is_configured(self) -> bool:
        return _is_edge_runtime_available()

    def unload(self) -> bool:
        with self._cache_lock:
            had_cache = bool(self._pcm_cache)
            self._pcm_cache.clear()
        return self.close() or had_cache

    def close(self, timeout: float = 1.0) -> bool:
        """Encerra o laco e a thread da Edge; a proxima fala cria outros. Devolve se havia o que encerrar."""
        with self._loop_lock:
            loop, thread, connector = self._loop, self._loop_thread, self._connector
            self._loop = self._loop_thread = self._connector = None
        if loop is None or thread is None or not thread.is_alive():
            return False

        async def _shutdown() -> None:
            # Sintese em andamento termina antes: cancelar derrubaria quem espera o resultado.
            pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            try:
                if connector is not None and not getattr(connector, "closed", True):
                    closing = connector.close()
                    if inspect.isawaitable(closing):
                        await closing
            finally:
                loop.stop()

        try:
            asyncio.run_coroutine_threadsafe(_shutdown(), loop)
        except RuntimeError:  # laco ja fechado
            return False
        thread.join(timeout=timeout)
        return True

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._loop_lock:
            if self._loop is not None and self._loop.is_running():
                return self._loop
            loop = asyncio.new_event_loop()
            ready = threading.Event()

            def _runner() -> None:
                asyncio.set_event_loop(loop)
                ready.set()
                try:
                    loop.run_forever()
                finally:
                    loop.close()

            t = threading.Thread(target=_runner, name="EdgeTTSLoop", daemon=True)
            t.start()
            ready.wait(timeout=2.0)
            self._loop = loop
            self._loop_thread = t
            self._connector = None
            return loop

    async def _fetch_mp3(self, text: str) -> bytes:
        edge_tts_mod = _import_edge_tts()
        # force_close=True evita reuso de sockets WebSocket/TCP ja encerrados pela Microsoft
        # (que causavam picos de 3s-7s por timeout/retry), mantendo cache DNS de 5 minutos.
        if aiohttp is not None and (self._connector is None or getattr(self._connector, "closed", True)):
            self._connector = aiohttp.TCPConnector(limit=4, force_close=True, ttl_dns_cache=300)
        comm = edge_tts_mod.Communicate(
            text.strip(),
            voice=self.voice_name,
            rate=self.rate,
            pitch=self.pitch,
            connector=self._connector if aiohttp is not None else None,
            connect_timeout=4,
            receive_timeout=8,
            max_retries=2,
            retry_delay=0.25,
        )
        chunks: list[bytes] = []
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    def _decode_mp3_to_pcm(self, mp3_bytes: bytes) -> bytes:
        av_mod = _import_av()
        if not mp3_bytes:
            raise RuntimeError("Edge TTS retornou audio vazio.")
        container = av_mod.open(io.BytesIO(mp3_bytes), format="mp3")
        resampler = av_mod.AudioResampler(format="s16", layout="mono", rate=self.sample_rate)
        pcm_parts: list[bytes] = []
        for frame in container.decode(audio=0):
            for rframe in resampler.resample(frame):
                pcm_parts.append(rframe.to_ndarray().tobytes())
        return b"".join(pcm_parts)

    def synthesize_pcm(self, text: str) -> bytes:
        if not self.is_configured:
            raise RuntimeError("Pacotes 'edge-tts' e 'av' necessarios. Rode: pip install edge-tts av")
        norm_text = text.strip()
        cache_key = (self.voice_name, self.rate, self.pitch, norm_text)
        if self._cache_max_entries > 0:
            with self._cache_lock:
                cached = self._pcm_cache.get(cache_key)
                if cached is not None:
                    self._pcm_cache.move_to_end(cache_key)
                    return cached

        loop = self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(self._fetch_mp3(norm_text), loop)
        mp3_bytes = fut.result(timeout=12.0)
        pcm = self._decode_mp3_to_pcm(mp3_bytes)

        if self._cache_max_entries > 0 and pcm:
            with self._cache_lock:
                self._pcm_cache[cache_key] = pcm
                self._pcm_cache.move_to_end(cache_key)
                while len(self._pcm_cache) > self._cache_max_entries:
                    self._pcm_cache.popitem(last=False)
        return pcm

    def stream_pcm(self, text: str) -> Iterator[bytes]:
        # O audio ja chega inteiro: reparti-lo so criaria pausas entre os blocos no WinMM.
        pcm = self.synthesize_pcm(text)
        if pcm:
            yield pcm


class GeminiTTSClient(BaseTTSClient):
    """Cliente Gemini TTS para streaming de voz e pre-geracao de cache .wav local."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-2.5-flash-preview-tts",
        voice_name: str = "Orus",
        sample_rate: int = 24000,
        style_instruction: str | None = None,
    ) -> None:
        super().__init__(voice_name=voice_name, sample_rate=sample_rate)
        load_dotenv()
        self._api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        self.model = model
        self.style_instruction = style_instruction
        self._client = None

    @property
    def is_configured(self) -> bool:
        return bool(
            _is_genai_available()
            and self._api_key
            and self._api_key != "sua_chave_aqui"
        )

    def _get_client(self):
        try:
            genai_mod, types_mod = _import_genai()
        except ImportError as exc:
            raise RuntimeError("Pacote 'google-genai' nao instalado. Rode: pip install google-genai") from exc
        if not self.is_configured:
            raise RuntimeError(
                "GEMINI_API_KEY nao configurada. Copie .env.example para .env e informe sua chave."
            )
        if self._client is None:
            self._client = genai_mod.Client(
                api_key=self._api_key,
                http_options=types_mod.HttpOptions(timeout=_GEMINI_TTS_TIMEOUT_MS),
            )
        return self._client

    def _build_config(self):
        _genai_mod, types_mod = _import_genai()
        return types_mod.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types_mod.SpeechConfig(
                voice_config=types_mod.VoiceConfig(
                    prebuilt_voice_config=types_mod.PrebuiltVoiceConfig(
                        voice_name=self.voice_name,
                    )
                )
            ),
        )

    def _format_prompt(self, text: str) -> str:
        # sem instrucao propria, vale a do estilo do engenheiro no momento da fala
        return f"{self.style_instruction or gemini_style_instruction()}\n\n{text.strip()}"

    @staticmethod
    def _extract_audio_bytes(response) -> bytes:
        chunks: list[bytes] = []
        candidates = getattr(response, "candidates", None) or []
        for cand in candidates:
            content = getattr(cand, "content", None)
            parts = getattr(content, "parts", None) or []
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    data = inline.data
                    if isinstance(data, (bytes, bytearray)):
                        chunks.append(bytes(data))
        return b"".join(chunks)

    def synthesize_pcm(self, text: str) -> bytes:
        client = self._get_client()
        response = client.models.generate_content(
            model=self.model,
            contents=self._format_prompt(text),
            config=self._build_config(),
        )
        pcm = self._extract_audio_bytes(response)
        if not pcm:
            raise RuntimeError("A API Gemini TTS nao retornou dados de audio.")
        return pcm

    def stream_pcm(self, text: str) -> Iterator[bytes]:
        client = self._get_client()
        stream = client.models.generate_content_stream(
            model=self.model,
            contents=self._format_prompt(text),
            config=self._build_config(),
        )
        yielded_any = False
        for chunk in stream:
            data = self._extract_audio_bytes(chunk)
            if data:
                yielded_any = True
                yield data
        if not yielded_any:
            raise RuntimeError("Stream Gemini TTS encerrou sem retornar audio.")


_PTBR_ACCENT_FIXES: dict[str, str] = {
    "posicao": "posição",
    "posicoes": "posições",
    "pressao": "pressão",
    "pressoes": "pressões",
    "classificacao": "classificação",
    "condicao": "condição",
    "condicoes": "condições",
    "atencao": "atenção",
    "sessao": "sessão",
    "direcao": "direção",
    "configuracao": "configuração",
    "projecao": "projeção",
    "alteracao": "alteração",
    "reversao": "reversão",
    "voce": "você",
    "nao": "não",
    "combustivel": "combustível",
    "rapido": "rápido",
    "agua": "água",
    "oleo": "óleo",
    "distancia": "distância",
    "media": "média",
    "ultima": "última",
    "minimo": "mínimo",
    "maximo": "máximo",
    "saido": "saído",
    "saida": "saída",
}

_PTBR_ACCENT_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in _PTBR_ACCENT_FIXES) + r")\b",
    re.IGNORECASE,
)

# Simbolo e sigla que o espeak-ng soletra ou pula: "P5", "4/17", "~65%", "1,3x" e as rodas.
_PTBR_SPOKEN_SYMBOLS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bP(\d{1,2})\b"), r"pê \1"),
    # "4/17" e contagem; "50/50" e "1,8/1,9" nao sao "tantos de tantos"
    (re.compile(r"(?<![\d,/])(\d{1,3})/(?!\1(?!\d))(\d{1,3})(?![\d,/])"), r"\1 de \2"),
    (re.compile(r"~\s*(?=\d)"), "cerca de "),
    (re.compile(r"~"), ""),
    (re.compile(r"(?<=\d)\s*%"), " por cento"),
    (re.compile(r"(?<=\d)x\b"), " vezes"),
    (re.compile(r"\bLF\b(?! [A-ZÀ-Ý])"), "dianteiro esquerdo"),
    (re.compile(r"\bRF\b(?! [A-ZÀ-Ý])"), "dianteiro direito"),
    (re.compile(r"\bLR\b(?! [A-ZÀ-Ý])"), "traseiro esquerdo"),
    (re.compile(r"\bRR\b(?! [A-ZÀ-Ý])"), "traseiro direito"),
)

_PTBR_PHONETIC_TERMS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bi-?rating\b", re.IGNORECASE), "ai rêiting"),
    (re.compile(r"\boff-?tracks?\b", re.IGNORECASE), "óf tréqui"),
    (re.compile(r"\bundercut\b", re.IGNORECASE), "ândercât"),
    (re.compile(r"\bovercut\b", re.IGNORECASE), "ôvercât"),
    (re.compile(r"\bpit\s*lane\b", re.IGNORECASE), "píti leine"),
    (re.compile(r"\bhypercar(s?)\b", re.IGNORECASE), r"ráiper car\1"),
    (re.compile(r"\bstint(s?)\b", re.IGNORECASE), r"istínti\1"),
    (re.compile(r"\bfull\s+course\s+yellow\b", re.IGNORECASE), "ful córse iélou"),
    (re.compile(r"\bLMP2\b", re.IGNORECASE), "éle eme pê dois"),
    (re.compile(r"\bLMGT3\b", re.IGNORECASE), "éle eme gê tê três"),
)


def normalize_ptbr_for_tts(text: str) -> str:
    """Corrige decimais, acentuacao, termos em ingles, simbolos e siglas de roda para a Piper falar em pt-BR."""
    # No pt-BR, o espeak-ng interpreta ponto entre digitos (ex: 22.5) como separador de milhar (225)
    out = re.sub(r"(?<=\d)\.(?=\d)", ",", text or "")

    def _replace_accent(m: re.Match[str]) -> str:
        word = m.group(1)
        fixed = _PTBR_ACCENT_FIXES[word.lower()]
        if word.isupper():
            return fixed.upper()
        if word[0].isupper():
            return fixed[0].upper() + fixed[1:]
        return fixed

    out = _PTBR_ACCENT_RE.sub(_replace_accent, out)
    for pat, repl in _PTBR_PHONETIC_TERMS + _PTBR_SPOKEN_SYMBOLS:
        out = pat.sub(repl, out)
    return out


class PiperTTSClient(BaseTTSClient):
    """Cliente de voz neural 100% local offline (Piper ONNX) com cache LRU e streaming por frase."""

    def __init__(
        self,
        voice_name: str = DEFAULT_PIPER_VOICE,
        speed: float = 1.18,
        model_path: Path | None = None,
        config_path: Path | None = None,
        sample_rate: int = 22050,
        cache_max_entries: int = 24,
    ) -> None:
        super().__init__(voice_name=voice_name, sample_rate=sample_rate)
        self.speed = max(0.6, min(2.0, float(speed)))
        default_onnx, default_cfg = get_piper_model_paths(voice_name)
        self.model_path = Path(model_path) if model_path is not None else default_onnx
        self.config_path = Path(config_path) if config_path is not None else default_cfg
        self._cache_max_entries = max(0, int(cache_max_entries))
        self._cache_lock = threading.Lock()
        self._pcm_cache: OrderedDict[tuple[str, float, str], bytes] = OrderedDict()
        self._load_lock = threading.Lock()
        self._voice: Any = None
        self._warmed_up = False

    @property
    def is_configured(self) -> bool:
        return bool(
            _is_piper_runtime_available()
            and self.model_path.is_file()
            and self.config_path.is_file()
        )

    def unload(self) -> bool:
        with self._load_lock:
            had_voice = self._voice is not None
            self._voice = None
            self._warmed_up = False
        with self._cache_lock:
            had_cache = bool(self._pcm_cache)
            self._pcm_cache.clear()
        return had_voice or had_cache

    def _ensure_voice(self) -> Any:
        if self._voice is not None:
            return self._voice
        with self._load_lock:
            if self._voice is not None:
                return self._voice
            if not self.is_configured:
                raise RuntimeError(
                    f"Piper TTS nao configurado ou modelo ausente: {self.model_path}"
                )
            piper_voice_cls, _syn_cfg_cls, piper_cfg_cls = _import_piper()
            espeak_dir = configure_espeak_data_env()
            voice: Any = None
            if piper_cfg_cls is not None:
                try:
                    import onnxruntime as ort

                    opts = ort.SessionOptions()
                    opts.enable_cpu_mem_arena = False
                    opts.enable_mem_pattern = False
                    opts.intra_op_num_threads = max(2, min(4, (os.cpu_count() or 4) // 2))
                    opts.inter_op_num_threads = 1
                    opts.log_severity_level = 4
                    with open(self.config_path, "r", encoding="utf-8") as fh:
                        cfg_dict = json.load(fh)
                    session = ort.InferenceSession(
                        str(self.model_path),
                        sess_options=opts,
                        providers=["CPUExecutionProvider"],
                    )
                    voice_kwargs: dict[str, Any] = {
                        "session": session,
                        "config": piper_cfg_cls.from_dict(cfg_dict),
                    }
                    if espeak_dir is not None:
                        voice_kwargs["espeak_data_dir"] = Path(espeak_dir)
                    voice = piper_voice_cls(**voice_kwargs)
                except Exception as exc:
                    logger.warning("Fallback para PiperVoice.load padrao (%s)", exc)
                    voice = None
            if voice is None:
                load_kwargs: dict[str, Any] = {
                    "config_path": self.config_path,
                    "use_cuda": False,
                }
                if espeak_dir is not None:
                    load_kwargs["espeak_data_dir"] = espeak_dir
                voice = piper_voice_cls.load(self.model_path, **load_kwargs)
            cfg = getattr(voice, "config", None)
            cfg_rate = getattr(cfg, "sample_rate", None)
            if isinstance(cfg_rate, int) and cfg_rate > 0:
                self.sample_rate = cfg_rate
            self._voice = voice
            return voice

    def warmup(self) -> None:
        """Pre-carrega o modelo ONNX e executa uma sintese curta para zerar atraso na primeira fala."""
        if not self.is_configured or self._warmed_up:
            return
        try:
            self._synthesize_uncached("Ok.")
            self._warmed_up = True
        except Exception as exc:
            logger.warning("Falha no warmup do Piper TTS: %s", exc)

    def _synthesize_uncached(self, text: str) -> bytes:
        voice = self._ensure_voice()
        _piper_voice_cls, syn_cfg_cls, _piper_cfg_cls = _import_piper()
        spoken_text = normalize_ptbr_for_tts(text)
        syn_cfg = None
        if syn_cfg_cls is not None:
            syn_cfg = syn_cfg_cls(
                length_scale=1.0 / max(0.6, min(2.0, self.speed)),
                normalize_audio=True,
                volume=1.0,
                sentence_silence=0.04,
            )
        parts: list[bytes] = []
        for chunk in voice.synthesize(spoken_text, syn_config=syn_cfg):
            if getattr(chunk, "sample_rate", None):
                self.sample_rate = int(chunk.sample_rate)
            parts.append(bytes(chunk.audio_int16_bytes))
        return b"".join(parts)

    def _synthesize_cached(self, text: str) -> bytes:
        norm_text = " ".join((text or "").strip().split())
        if not norm_text:
            return b""
        key = (self.voice_name, round(self.speed, 2), norm_text)
        if self._cache_max_entries > 0:
            with self._cache_lock:
                cached = self._pcm_cache.get(key)
                if cached is not None:
                    self._pcm_cache.move_to_end(key)
                    return cached

        pcm = self._synthesize_uncached(norm_text)
        if self._cache_max_entries > 0 and pcm:
            with self._cache_lock:
                self._pcm_cache[key] = pcm
                self._pcm_cache.move_to_end(key)
                while len(self._pcm_cache) > self._cache_max_entries:
                    self._pcm_cache.popitem(last=False)
        return pcm

    def synthesize_pcm(self, text: str) -> bytes:
        sentences = split_sentences(text)
        if not sentences:
            return b""
        if len(sentences) == 1:
            return self._synthesize_cached(sentences[0])
        return b"".join(self._synthesize_cached(s) for s in sentences)

    def stream_pcm(self, text: str) -> Iterator[bytes]:
        sentences = split_sentences(text)
        for sentence in sentences:
            pcm = self._synthesize_cached(sentence)
            if pcm:
                yield pcm

    def prewarm_sentence(self, sentence: str) -> None:
        """Sintetiza uma frase em background e armazena no cache LRU para playback instantaneo."""
        if not self.is_configured:
            return
        clean = " ".join((sentence or "").strip().split())
        if not clean:
            return
        try:
            self._synthesize_cached(clean)
        except Exception:
            pass


def create_tts_client(settings: dict[str, Any] | None = None, provider: str | None = None) -> BaseTTSClient:
    """Fabrica o provedor de TTS configurado ('piper', 'edge', 'gemini' ou 'auto')."""
    cfg = settings or {}
    audio_cfg = cfg.get("audio", {})
    ai_cfg = cfg.get("ai", {})

    chosen = (provider or audio_cfg.get("tts_provider") or "piper").lower()
    sample_rate = int(audio_cfg.get("sample_rate", 24000))

    if chosen == "piper":
        piper_client = PiperTTSClient(
            voice_name=str(audio_cfg.get("piper_voice") or DEFAULT_PIPER_VOICE),
            speed=float(audio_cfg.get("piper_speed", 1.18)),
        )
        if piper_client.is_configured:
            return piper_client
        logger.warning(
            "Piper TTS selecionado, mas modelo '%s' nao encontrado em disco; usando Edge TTS.",
            piper_client.model_path,
        )

    if chosen == "gemini":
        return GeminiTTSClient(
            model=str(ai_cfg.get("tts_model", "gemini-2.5-flash-preview-tts")),
            voice_name=str(ai_cfg.get("tts_voice", "Orus")),
            sample_rate=sample_rate,
        )

    if chosen == "auto":
        piper_client = PiperTTSClient(
            voice_name=str(audio_cfg.get("piper_voice") or DEFAULT_PIPER_VOICE),
            speed=float(audio_cfg.get("piper_speed", 1.18)),
        )
        if piper_client.is_configured:
            return piper_client
        gem = GeminiTTSClient(
            model=str(ai_cfg.get("tts_model", "gemini-2.5-flash-preview-tts")),
            voice_name=str(ai_cfg.get("tts_voice", "Orus")),
            sample_rate=sample_rate,
        )
        if gem.is_configured:
            return gem

    return EdgeTTSClient(
        voice_name=str(audio_cfg.get("edge_voice", "pt-BR-AntonioNeural")),
        rate=str(audio_cfg.get("edge_rate", "+18%")),
        sample_rate=sample_rate,
    )


def create_offline_backup_tts(settings: dict[str, Any] | None = None) -> PiperTTSClient | None:
    """Piper instalada que assume a fala quando a voz online falha; None se nao houver nenhuma."""
    audio_cfg = (settings or {}).get("audio", {})
    voices = [str(audio_cfg.get("piper_voice") or DEFAULT_PIPER_VOICE)]
    voices += [str(v["voice"]) for v in VOICE_CATALOG if v["provider"] == "piper" and v["lang"] == "pt-BR"]
    for voice in dict.fromkeys(voices):
        client = PiperTTSClient(voice_name=voice, speed=float(audio_cfg.get("piper_speed", 1.18)))
        if client.is_configured:
            return client
    return None


def main() -> None:
    from src.telemetry.monitor import ensure_settings_file, load_settings

    parser = argparse.ArgumentParser(description="Gerador de cache e teste de voz (Piper Local / Edge / Gemini TTS)")
    parser.add_argument("--config", type=Path, default=Path("config/settings.yaml"), help="Arquivo settings.yaml")
    parser.add_argument("--provider", choices=("piper", "edge", "gemini", "auto"), default=None, help="Provedor de voz")
    parser.add_argument("--generate-cache", action="store_true", help="Pre-gera todos os .wav em cache/audio")
    parser.add_argument("--force", action="store_true", help="Sobrescreve arquivos .wav existentes")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Diretorio do cache .wav")
    parser.add_argument("--voice", default=None, help="Nome da voz")
    parser.add_argument("--rate", default=None, help="Velocidade da fala no Edge TTS (ex: +40%%)")
    parser.add_argument("--say", type=str, default=None, help="Fala uma frase agora")
    args = parser.parse_args()

    ensure_settings_file(args.config)
    settings = load_settings(args.config)
    audio_cfg = settings.get("audio", {})
    cache_dir = args.cache_dir or Path(audio_cfg.get("cache_dir", "cache/audio"))
    provider = args.provider or audio_cfg.get("tts_provider", "piper")

    if provider == "piper":
        tts: BaseTTSClient = PiperTTSClient(
            voice_name=args.voice or str(audio_cfg.get("piper_voice") or DEFAULT_PIPER_VOICE),
            speed=float(audio_cfg.get("piper_speed", 1.18)),
        )
    elif provider == "edge":
        tts = EdgeTTSClient(
            voice_name=args.voice or str(audio_cfg.get("edge_voice", "pt-BR-AntonioNeural")),
            rate=args.rate or str(audio_cfg.get("edge_rate", "+18%")),
            sample_rate=int(audio_cfg.get("sample_rate", 24000)),
        )
    elif provider == "gemini":
        tts = GeminiTTSClient(
            voice_name=args.voice or str(settings.get("ai", {}).get("tts_voice", "Orus")),
            sample_rate=int(audio_cfg.get("sample_rate", 24000)),
        )
    else:
        tts = create_tts_client(settings=settings, provider="auto")

    if not tts.is_configured:
        print(f"ERRO: Provedor '{provider}' nao esta configurado.")
        raise SystemExit(1)

    if args.generate_cache:
        extra = f", rate={tts.rate}" if isinstance(tts, EdgeTTSClient) else ""
        print(f"Pre-gerando {len(FIXED_ALERTS)} alertas em {cache_dir} (voz={tts.voice_name}{extra})...")
        files = tts.pregenerate_cache(cache_dir, force=args.force)
        for alert_id, path in files.items():
            print(f"  [OK] {alert_id} -> {path}")

    if args.say:
        from src.audio.alerts import AlertPriority
        from src.audio.player import AudioPlayer

        with AudioPlayer(
            tts_client=tts,
            cache_dir=cache_dir,
            radio_filter=bool(audio_cfg.get("radio_filter", False)),
        ) as player:
            player.enqueue_tts(args.say, priority=AlertPriority.HIGH, key="cli_say")
            player.wait_until_idle(timeout=30.0)


if __name__ == "__main__":
    main()
