from __future__ import annotations

from dataclasses import dataclass
import json
import re
import threading
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError
import requests


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    id: str
    name: str
    badge: str
    env_var: str
    protocol: str  # "gemini_sdk" | "openai_compat"
    requires_api_key: bool
    default_enabled: bool
    default_model: str
    suggested_models: tuple[str, ...]
    base_url: str
    console_url: str
    placeholder: str


PROVIDER_CATALOG: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="gemini",
        name="Google Gemini",
        badge="Grátis · AI Studio",
        env_var="GEMINI_API_KEY",
        protocol="gemini_sdk",
        requires_api_key=True,
        default_enabled=True,
        default_model="gemini-3.5-flash-lite",
        suggested_models=("gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"),
        base_url="",
        console_url="https://aistudio.google.com/apikey",
        placeholder="Cole sua chave AIza...",
    ),
    ProviderSpec(
        id="groq",
        name="Groq",
        badge="Grátis · ~200 ms",
        env_var="GROQ_API_KEY",
        protocol="openai_compat",
        requires_api_key=True,
        default_enabled=True,
        default_model="llama-3.3-70b-versatile",
        suggested_models=("llama-3.3-70b-versatile", "llama-3.1-8b-instant", "qwen/qwen3-32b"),
        base_url="https://api.groq.com/openai/v1",
        console_url="https://console.groq.com/keys",
        placeholder="Cole sua chave gsk_...",
    ),
    ProviderSpec(
        id="openrouter",
        name="OpenRouter",
        badge="Grátis / Pago",
        env_var="OPENROUTER_API_KEY",
        protocol="openai_compat",
        requires_api_key=True,
        default_enabled=True,
        default_model="meta-llama/llama-3.3-70b-instruct:free",
        suggested_models=(
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemini-2.0-flash-exp:free",
            "openai/gpt-4o-mini",
        ),
        base_url="https://openrouter.ai/api/v1",
        console_url="https://openrouter.ai/keys",
        placeholder="Cole sua chave sk-or-v1-...",
    ),
    ProviderSpec(
        id="xai",
        name="xAI Grok",
        badge="API Grok",
        env_var="XAI_API_KEY",
        protocol="openai_compat",
        requires_api_key=True,
        default_enabled=True,
        default_model="grok-3-mini-fast",
        suggested_models=("grok-3-mini-fast", "grok-3-mini", "grok-3-fast"),
        base_url="https://api.x.ai/v1",
        console_url="https://console.x.ai/",
        placeholder="Cole sua chave xai-...",
    ),
    ProviderSpec(
        id="openai",
        name="OpenAI",
        badge="GPT-4o / 4.1",
        env_var="OPENAI_API_KEY",
        protocol="openai_compat",
        requires_api_key=True,
        default_enabled=True,
        default_model="gpt-4o-mini",
        suggested_models=("gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1-nano"),
        base_url="https://api.openai.com/v1",
        console_url="https://platform.openai.com/api-keys",
        placeholder="Cole sua chave sk-...",
    ),
    ProviderSpec(
        id="ollama",
        name="Ollama (Local)",
        badge="100% Local · Sem chave",
        env_var="",
        protocol="openai_compat",
        requires_api_key=False,
        default_enabled=False,
        default_model="llama3.2:3b",
        suggested_models=("llama3.2:3b", "qwen2.5:7b", "gemma3:4b"),
        base_url="http://127.0.0.1:11434/v1",
        console_url="https://ollama.com/download",
        placeholder="",
    ),
)

PROVIDER_MAP: dict[str, ProviderSpec] = {spec.id: spec for spec in PROVIDER_CATALOG}
DEFAULT_PROVIDER_PRIORITY: tuple[str, ...] = tuple(spec.id for spec in PROVIDER_CATALOG)

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_RETRY_DELAY_RE = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)s", re.IGNORECASE)


def normalize_provider_priority(raw_priority: list[str] | tuple[str, ...] | None) -> list[str]:
    ordered: list[str] = []
    if raw_priority:
        for item in raw_priority:
            pid = str(item or "").strip().lower()
            if pid in PROVIDER_MAP and pid not in ordered:
                ordered.append(pid)
    for pid in DEFAULT_PROVIDER_PRIORITY:
        if pid not in ordered:
            ordered.append(pid)
    return ordered


def validate_ollama_base_url(url: str | None) -> str:
    """Aceita apenas endpoints HTTP loopback locais para evitar SSRF."""
    raw = str(url or "").strip()
    if not raw:
        return DEFAULT_OLLAMA_BASE_URL
    parsed = urlparse(raw)
    if parsed.scheme != "http":
        return DEFAULT_OLLAMA_BASE_URL
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost"):
        return DEFAULT_OLLAMA_BASE_URL
    path = (parsed.path or "").rstrip("/")
    port_part = f":{parsed.port}" if parsed.port is not None else ""
    if not path:
        path = "/v1"
    return f"http://{host}{port_part}{path}"


class EngineerReplySchema(BaseModel):
    """Schema estrito Pydantic v2 para validar respostas JSON de qualquer provedor de IA."""

    model_config = ConfigDict(extra="ignore")

    reply: str = Field(default="")
    actions: list[dict[str, Any]] = Field(default_factory=list)


def _extract_first_json_object(text: str) -> str | None:
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start : i + 1]
    return None


def parse_structured_engineer_response(raw_text: str) -> tuple[str, list[dict[str, Any]]]:
    """Extrai e valida (reply, actions) com Pydantic v2; texto solto nunca executa acoes."""
    cleaned = _THINK_BLOCK_RE.sub("", (raw_text or "")).strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    if not cleaned:
        return "Entendido, piloto.", []

    candidates: list[str] = [cleaned]
    extracted = _extract_first_json_object(cleaned)
    if extracted and extracted != cleaned:
        candidates.append(extracted)

    for cand in candidates:
        try:
            raw_obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if not isinstance(raw_obj, dict):
            continue
        try:
            validated = EngineerReplySchema.model_validate(raw_obj)
        except ValidationError:
            raw_reply = raw_obj.get("reply")
            reply_txt = " ".join(str(raw_reply or "").split()).strip()
            if reply_txt:
                return reply_txt, []
            continue
        reply_clean = " ".join(str(validated.reply or "").split()).strip()
        if not reply_clean:
            reply_clean = "Entendido, piloto."
        return reply_clean, list(validated.actions)

    return " ".join(cleaned.split()).strip(), []


class ProviderHTTPStatusError(RuntimeError):
    """Erro HTTP padronizado preservando codigo numerico para classificacao de failover."""

    def __init__(self, status_code: int, body_excerpt: str) -> None:
        self.status_code = int(status_code)
        self.body_excerpt = " ".join((body_excerpt or "").split())[:260]
        super().__init__(f"HTTP {self.status_code}: {self.body_excerpt}")


def classify_provider_error(provider_name: str, exc: Exception) -> tuple[str, str, float]:
    """Classifica erro como ('fatal'|'rate_limit'|'transient'|'other', msg_amigavel, cooldown_sec)."""
    msg = str(exc or "").lower()
    if any(
        tok in msg
        for tok in (
            "401",
            "unauthenticated",
            "api_key_invalid",
            "invalid_api_key",
            "access_token_type_unsupported",
            "api key not valid",
            "incorrect api key",
            "invalid api key",
        )
    ):
        return (
            "fatal",
            f"Chave da API {provider_name} recusada (401). Verifique ou gere uma chave válida.",
            300.0,
        )
    if any(tok in msg for tok in ("402", "prepayment", "billing", "insufficient_quota", "payment required")):
        return (
            "fatal",
            f"Créditos da API {provider_name} esgotados (402). Verifique o faturamento ou use outro provedor.",
            300.0,
        )
    if any(tok in msg for tok in ("403", "permission_denied", "forbidden")):
        return (
            "fatal",
            f"Permissão negada na API {provider_name} (403). Verifique as restrições da chave.",
            300.0,
        )
    if any(tok in msg for tok in ("429", "resource_exhausted", "rate_limit", "rate limit", "too many requests")):
        m = _RETRY_DELAY_RE.search(str(exc or ""))
        cooldown = 60.0
        if m:
            try:
                cooldown = max(15.0, min(120.0, float(m.group(1))))
            except ValueError:
                cooldown = 60.0
        return (
            "rate_limit",
            f"Limite de requisições de {provider_name} atingido (429). Tentando próximo provedor.",
            cooldown,
        )
    if any(
        tok in msg
        for tok in (
            "500",
            "502",
            "503",
            "504",
            "unavailable",
            "high demand",
            "overloaded",
            "timeout",
            "timed out",
            "connection",
            "connecterror",
        )
    ):
        return (
            "transient",
            f"{provider_name} temporariamente indisponível ou lento.",
            20.0,
        )
    excerpt = " ".join(str(exc or "").split())[:140]
    return ("other", f"Falha em {provider_name}: {excerpt}", 15.0)


class OpenAICompatClient:
    """Cliente REST leve compativel com OpenAI /chat/completions com Keep-Alive."""

    def __init__(self) -> None:
        self._sessions: dict[str, requests.Session] = {}
        self._lock = threading.Lock()

    def _get_session(self, provider_id: str) -> requests.Session:
        with self._lock:
            sess = self._sessions.get(provider_id)
            if sess is None:
                sess = requests.Session()
                self._sessions[provider_id] = sess
            return sess

    def chat_completion(
        self,
        *,
        provider_id: str,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 220,
        json_mode: bool = True,
        timeout: tuple[float, float] = (3.0, 7.5),
    ) -> str:
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if provider_id == "openrouter":
            headers["HTTP-Referer"] = "https://github.com/ErikPervious/apex-ai"
            headers["X-Title"] = "Apex AI"

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        sess = self._get_session(provider_id)
        resp = sess.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 400 and json_mode and "response_format" in (resp.text or "").lower():
            payload.pop("response_format", None)
            resp = sess.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code >= 400:
            raise ProviderHTTPStatusError(resp.status_code, resp.text or resp.reason)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise RuntimeError(f"{provider_id} retornou resposta vazia.")
        msg = choices[0].get("message") or {}
        content = msg.get("content")
        if isinstance(content, list):
            parts = [str(p.get("text") or "") for p in content if isinstance(p, dict)]
            text = "".join(parts).strip()
        else:
            text = str(content or "").strip()
        if not text:
            raise RuntimeError(f"{provider_id} retornou conteúdo vazio.")
        return text
