"""Unified Multi-Provider AI Router & Failover Engine for SARA v9.0.

Supports Google Gemini, OpenRouter, NVIDIA NIM / Nemotron, Groq, Ollama (local),
OmniRoute (strictly optional — never crashes if absent), and generic OpenAI-compatible
endpoints through a single adapter interface with configurable priority order,
strict HTTP/network/stream error classification, bounded exponential backoff,
zero blind retries on invalid keys, and conversation-context-preserving failover.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence

from sara.diagnostics.error_center import ErrorCenter, redact_secrets


class ErrorClass(str, Enum):
    BAD_REQUEST = "bad_request"          # HTTP 400
    AUTH_INVALID = "auth_invalid"        # HTTP 401
    PERMISSION_DENIED = "permission_denied"  # HTTP 403
    MODEL_NOT_FOUND = "model_not_found"  # HTTP 404 / invalid model
    RATE_LIMITED = "rate_limited"        # HTTP 429
    SERVER_ERROR = "server_error"        # HTTP 5xx
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    STREAM_INTERRUPTED = "stream_interrupted"
    OPTIONAL_UNAVAILABLE = "omniroute_unavailable"
    UNKNOWN = "unknown"


# Never retry invalid keys, forbidden, missing models, bad requests, or absent optional proxies.
NON_RETRYABLE_CLASSES = {
    ErrorClass.BAD_REQUEST,
    ErrorClass.AUTH_INVALID,
    ErrorClass.PERMISSION_DENIED,
    ErrorClass.MODEL_NOT_FOUND,
    ErrorClass.OPTIONAL_UNAVAILABLE,
}

RETRYABLE_CLASSES = {
    ErrorClass.RATE_LIMITED,
    ErrorClass.SERVER_ERROR,
    ErrorClass.TIMEOUT,
    ErrorClass.NETWORK_ERROR,
    ErrorClass.STREAM_INTERRUPTED,
}


class ProviderCallError(Exception):
    """Structured error raised by a ProviderAdapter."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        error_class: Optional[ErrorClass] = None,
        provider: str = "",
        retry_after_sec: Optional[float] = None,
    ) -> None:
        super().__init__(redact_secrets(message))
        self.status_code = status_code
        self.provider = provider
        self.retry_after_sec = retry_after_sec
        self.error_class = error_class or classify_provider_error(status_code=status_code, message=message)


def classify_provider_error(
    *,
    status_code: Optional[int] = None,
    message: str = "",
    exc: Optional[BaseException] = None,
) -> ErrorClass:
    """Classify HTTP status codes, exceptions, and error strings cleanly."""
    if isinstance(exc, ProviderCallError):
        return exc.error_class
    if isinstance(exc, TimeoutError):
        return ErrorClass.TIMEOUT

    low = (message or str(exc or "")).lower()
    if status_code == 400:
        if "model" in low and ("not found" in low or "invalid" in low or "does not exist" in low):
            return ErrorClass.MODEL_NOT_FOUND
        return ErrorClass.BAD_REQUEST
    if status_code == 401:
        return ErrorClass.AUTH_INVALID
    if status_code == 403:
        return ErrorClass.PERMISSION_DENIED
    if status_code == 404:
        return ErrorClass.MODEL_NOT_FOUND
    if status_code == 429:
        return ErrorClass.RATE_LIMITED
    if status_code is not None and 500 <= status_code <= 599:
        return ErrorClass.SERVER_ERROR

    if "stream" in low and ("interrupt" in low or "closed" in low or "broken" in low or "eof" in low):
        return ErrorClass.STREAM_INTERRUPTED
    if "timed out" in low or "timeout" in low:
        return ErrorClass.TIMEOUT
    if "invalid api key" in low or "unauthorized" in low or "api_key_invalid" in low or "401" in low:
        return ErrorClass.AUTH_INVALID
    if "forbidden" in low or "403" in low:
        return ErrorClass.PERMISSION_DENIED
    if "model not found" in low or "invalid model" in low or "does not exist" in low or "404" in low:
        return ErrorClass.MODEL_NOT_FOUND
    if "rate limit" in low or "quota" in low or "429" in low:
        return ErrorClass.RATE_LIMITED
    if "connection refused" in low or "name or service not known" in low or "dns" in low or "network" in low or "unreachable" in low:
        return ErrorClass.NETWORK_ERROR
    if "500" in low or "502" in low or "503" in low or "504" in low or "internal server" in low:
        return ErrorClass.SERVER_ERROR
    return ErrorClass.UNKNOWN


@dataclass
class ProviderConfig:
    name: str
    kind: str  # gemini | openrouter | nvidia_nim | groq | ollama | omniroute | openai_compatible
    model: str
    base_url: str = ""
    api_key_env: str = ""
    api_key: str = ""
    enabled: bool = True
    optional: bool = False
    timeout_sec: float = 20.0
    max_retries: int = 2
    base_backoff_sec: float = 0.6

    def resolved_api_key(self) -> str:
        if self.api_key:
            return self.api_key.strip()
        if self.api_key_env:
            return os.environ.get(self.api_key_env, "").strip()
        return ""

    def is_configured(self) -> bool:
        if not self.enabled:
            return False
        if self.kind in ("ollama", "omniroute"):
            return bool(self.base_url)
        return bool(self.resolved_api_key())

    def safe_summary(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "model": self.model,
            "base_url": self.base_url,
            "enabled": self.enabled,
            "optional": self.optional,
            "configured": self.is_configured(),
            "has_key": bool(self.resolved_api_key()),
        }


DEFAULT_PROVIDER_CONFIGS: List[ProviderConfig] = [
    ProviderConfig(
        name="gemini",
        kind="gemini",
        model="gemini-2.5-flash",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        api_key_env="GEMINI_API_KEY",
        enabled=True,
    ),
    ProviderConfig(
        name="openrouter",
        kind="openrouter",
        model="google/gemini-2.5-flash",
        base_url="https://openrouter.ai/api/v1",
        api_key_env="OPENROUTER_API_KEY",
        enabled=True,
    ),
    ProviderConfig(
        name="nvidia_nim",
        kind="nvidia_nim",
        model="nvidia/llama-3.1-nemotron-70b-instruct",
        base_url="https://integrate.api.nvidia.com/v1",
        api_key_env="NVIDIA_API_KEY",
        enabled=True,
    ),
    ProviderConfig(
        name="groq",
        kind="groq",
        model="llama-3.3-70b-versatile",
        base_url="https://api.groq.com/openai/v1",
        api_key_env="GROQ_API_KEY",
        enabled=True,
    ),
    ProviderConfig(
        name="ollama",
        kind="ollama",
        model="qwen3.5:2b",
        base_url="http://127.0.0.1:11434",
        enabled=True,
        optional=True,
    ),
    ProviderConfig(
        name="omniroute",
        kind="omniroute",
        model="auto",
        base_url="http://127.0.0.1:20128/v1",
        api_key_env="OMNIROUTE_API_KEY",
        enabled=False,
        optional=True,
    ),
    ProviderConfig(
        name="openai_compatible",
        kind="openai_compatible",
        model="gpt-4o-mini",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        enabled=False,
    ),
]


class ProviderAdapter:
    """Base adapter for calling any LLM provider with a unified message list."""

    def __init__(
        self,
        config: ProviderConfig,
        transport: Optional[Callable[[ProviderConfig, List[Dict[str, str]], Dict[str, Any]], str]] = None,
    ) -> None:
        self.config = config
        self._transport = transport

    def complete(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        if self._transport is not None:
            return self._transport(self.config, messages, kwargs)
        return self._http_complete(messages, **kwargs)

    def _http_complete(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        key = self.config.resolved_api_key()
        if self.config.kind == "omniroute" and not self.config.enabled:
            raise ProviderCallError(
                "Optional OmniRoute proxy is disabled.",
                error_class=ErrorClass.OPTIONAL_UNAVAILABLE,
                provider=self.config.name,
            )
        if self.config.kind not in ("ollama", "omniroute") and not key:
            raise ProviderCallError(
                f"Missing API key for provider {self.config.name}",
                status_code=401,
                error_class=ErrorClass.AUTH_INVALID,
                provider=self.config.name,
            )

        if self.config.kind == "gemini":
            url = f"{self.config.base_url.rstrip('/')}/models/{self.config.model}:generateContent?key={key}"
            contents = [
                {
                    "role": "model" if m.get("role") == "assistant" else "user",
                    "parts": [{"text": str(m.get("content", ""))}],
                }
                for m in messages
            ]
            body = json.dumps({"contents": contents}).encode("utf-8")
            headers = {"Content-Type": "application/json"}
        elif self.config.kind == "ollama":
            url = f"{self.config.base_url.rstrip('/')}/api/chat"
            body = json.dumps(
                {"model": self.config.model, "messages": messages, "stream": False}
            ).encode("utf-8")
            headers = {"Content-Type": "application/json"}
        else:
            url = f"{self.config.base_url.rstrip('/')}/chat/completions"
            body = json.dumps(
                {
                    "model": self.config.model,
                    "messages": messages,
                    "temperature": kwargs.get("temperature", 0.4),
                }
            ).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"

        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_sec) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:400]
            except Exception:
                pass
            raise ProviderCallError(
                f"HTTP {e.code}: {err_body}",
                status_code=e.code,
                provider=self.config.name,
            ) from e
        except urllib.error.URLError as e:
            err_cls = ErrorClass.OPTIONAL_UNAVAILABLE if self.config.kind == "omniroute" else ErrorClass.NETWORK_ERROR
            raise ProviderCallError(
                f"Network error: {e.reason}",
                error_class=err_cls,
                provider=self.config.name,
            ) from e
        except TimeoutError as e:
            raise ProviderCallError(
                "Request timed out",
                error_class=ErrorClass.TIMEOUT,
                provider=self.config.name,
            ) from e

        data = json.loads(raw)
        if self.config.kind == "gemini":
            cands = data.get("candidates") or []
            if cands:
                parts = cands[0].get("content", {}).get("parts", [])
                return "".join(str(p.get("text", "")) for p in parts).strip()
            raise ProviderCallError("Empty Gemini response", error_class=ErrorClass.STREAM_INTERRUPTED, provider=self.config.name)
        if self.config.kind == "ollama":
            return str(data.get("message", {}).get("content", "")).strip()
        choices = data.get("choices") or []
        if choices:
            return str(choices[0].get("message", {}).get("content", "")).strip()
        raise ProviderCallError("Empty completion response", error_class=ErrorClass.STREAM_INTERRUPTED, provider=self.config.name)


@dataclass
class AttemptRecord:
    provider: str
    model: str
    attempt: int
    ok: bool
    error_class: str = ""
    status_code: Optional[int] = None
    detail: str = ""
    latency_ms: float = 0.0


@dataclass
class RouteResult:
    ok: bool
    text: str
    provider: str
    model: str
    failover_used: bool
    user_status: str
    preserved_messages: int
    attempts: List[Dict[str, Any]] = field(default_factory=list)
    error_class: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ProviderRouter:
    """Routes chat completions across prioritized providers with bounded retries and failover."""

    def __init__(
        self,
        configs: Optional[Sequence[ProviderConfig]] = None,
        *,
        adapters: Optional[Dict[str, ProviderAdapter]] = None,
        error_center: Optional[ErrorCenter] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.configs: List[ProviderConfig] = list(configs) if configs is not None else [
            ProviderConfig(**asdict(c)) for c in DEFAULT_PROVIDER_CONFIGS
        ]
        self.error_center = error_center or ErrorCenter()
        self._sleep = sleep_fn
        self._adapters: Dict[str, ProviderAdapter] = dict(adapters or {})
        for cfg in self.configs:
            self._adapters.setdefault(cfg.name, ProviderAdapter(cfg))

    def set_priority(self, ordered_names: Sequence[str]) -> List[str]:
        """Reorder provider priority from Settings."""
        by_name = {c.name: c for c in self.configs}
        new_order: List[ProviderConfig] = []
        seen = set()
        for name in ordered_names:
            if name in by_name and name not in seen:
                new_order.append(by_name[name])
                seen.add(name)
        for cfg in self.configs:
            if cfg.name not in seen:
                new_order.append(cfg)
        self.configs = new_order
        return [c.name for c in self.configs]

    def status(self) -> Dict[str, Any]:
        return {
            "priority": [c.name for c in self.configs],
            "providers": [c.safe_summary() for c in self.configs],
            "configured_count": sum(1 for c in self.configs if c.is_configured()),
        }

    def route(
        self,
        messages: List[Dict[str, str]],
        *,
        preferred_provider: Optional[str] = None,
        **kwargs: Any,
    ) -> RouteResult:
        """Execute completion with automatic context-preserving failover."""
        # Preserve a shallow immutable snapshot of conversation messages across failovers.
        convo = [dict(m) for m in messages]
        ordered = list(self.configs)
        if preferred_provider:
            ordered.sort(key=lambda c: 0 if c.name == preferred_provider else 1)

        attempts: List[AttemptRecord] = []
        first_enabled_name: Optional[str] = None

        for cfg in ordered:
            if not cfg.enabled:
                continue
            if cfg.kind == "omniroute" and not cfg.base_url:
                continue
            if first_enabled_name is None:
                first_enabled_name = cfg.name

            adapter = self._adapters.get(cfg.name) or ProviderAdapter(cfg)
            max_tries = 1 + max(0, cfg.max_retries)

            for try_idx in range(1, max_tries + 1):
                t0 = time.perf_counter()
                try:
                    text = adapter.complete(convo, **kwargs)
                    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    attempts.append(
                        AttemptRecord(
                            provider=cfg.name,
                            model=cfg.model,
                            attempt=try_idx,
                            ok=True,
                            latency_ms=latency_ms,
                        )
                    )
                    failover_used = (cfg.name != first_enabled_name) or (len(attempts) > 1)
                    status_msg = (
                        f"Switched smoothly to {cfg.name} ({cfg.model})."
                        if failover_used
                        else f"Answered via {cfg.name} ({cfg.model})."
                    )
                    return RouteResult(
                        ok=True,
                        text=text,
                        provider=cfg.name,
                        model=cfg.model,
                        failover_used=failover_used,
                        user_status=status_msg,
                        preserved_messages=len(convo),
                        attempts=[asdict(a) for a in attempts],
                    )
                except Exception as exc:
                    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    status_code = getattr(exc, "status_code", None)
                    err_cls = classify_provider_error(status_code=status_code, message=str(exc), exc=exc)
                    if cfg.kind == "omniroute" and err_cls == ErrorClass.NETWORK_ERROR:
                        err_cls = ErrorClass.OPTIONAL_UNAVAILABLE

                    clean_detail = redact_secrets(str(exc))
                    attempts.append(
                        AttemptRecord(
                            provider=cfg.name,
                            model=cfg.model,
                            attempt=try_idx,
                            ok=False,
                            error_class=err_cls.value,
                            status_code=status_code,
                            detail=clean_detail,
                            latency_ms=latency_ms,
                        )
                    )
                    self.error_center.record(
                        category="ai_provider",
                        code=err_cls.value,
                        detail=clean_detail,
                        severity="warning" if cfg.optional else "error",
                        provider=cfg.name,
                        meta={"model": cfg.model, "attempt": try_idx, "status_code": status_code},
                    )

                    # No blind retries on invalid keys, forbidden, missing model, 400, or disabled optional proxy.
                    if err_cls in NON_RETRYABLE_CLASSES:
                        break
                    if try_idx < max_tries and err_cls in RETRYABLE_CLASSES:
                        delay = getattr(exc, "retry_after_sec", None)
                        if delay is None:
                            delay = cfg.base_backoff_sec * (2 ** (try_idx - 1))
                        self._sleep(min(float(delay), 5.0))
                        continue
                    break

        last_err = attempts[-1].error_class if attempts else ErrorClass.UNKNOWN.value
        friendly = self.error_center.friendly_message(
            last_err,
            "Koi bhi configured AI provider abhi respond nahi kar raha. Settings mein API key ya internet check karo.",
        )
        return RouteResult(
            ok=False,
            text="",
            provider="",
            model="",
            failover_used=len(attempts) > 1,
            user_status=friendly,
            preserved_messages=len(convo),
            attempts=[asdict(a) for a in attempts],
            error_class=last_err,
        )
