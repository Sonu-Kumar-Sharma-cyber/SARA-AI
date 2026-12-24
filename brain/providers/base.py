"""Provider-agnostic AI base classes, typed errors, and HTTP streaming adapters."""
from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Iterator

import httpx

from config.providers import ProviderConfig


class ProviderError(RuntimeError):
    """Base error for provider failures."""


class AuthError(ProviderError):
    """Invalid or missing API credentials (401/403)."""


class RateLimitError(ProviderError):
    """Provider quota or rate limit exceeded (429)."""


class NetworkError(ProviderError):
    """DNS, connection, or timeout error."""


class ServerOutageError(ProviderError):
    """Upstream 5xx server failure."""


@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class ProviderResponse:
    provider: str
    model: str
    text: str
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: float = 0.0


class AIProvider(ABC):
    def __init__(self, config: ProviderConfig, api_key: str = "", model: str | None = None, timeout_s: float = 30.0) -> None:
        self.config = config
        self.api_key = api_key
        self.model = model or config.default_model
        self.timeout_s = timeout_s
        self.usage_totals = TokenUsage()

    @abstractmethod
    def stream_plan(self, system_prompt: str, messages: list[dict[str, Any]]) -> Iterator[str]:
        """Yield incremental text chunks representing validated JSON commands."""

    def test_connection(self) -> tuple[bool, str]:
        if self.config.env_key and not self.api_key:
            return False, f"Missing {self.config.env_key}"
        return True, f"{self.config.display_name} ({self.model}) configured"


class OpenAICompatibleProvider(AIProvider):
    """Unified streaming adapter for OpenAI, DeepSeek, OpenRouter, Ollama, LM Studio, and compatible endpoints."""

    def __init__(self, config: ProviderConfig, api_key: str = "", model: str | None = None, base_url: str | None = None, timeout_s: float = 30.0) -> None:
        super().__init__(config, api_key=api_key, model=model, timeout_s=timeout_s)
        self.base_url = (base_url or config.base_url).rstrip("/")

    def stream_plan(self, system_prompt: str, messages: list[dict[str, Any]]) -> Iterator[str]:
        if self.config.env_key and not self.api_key:
            raise AuthError(f"Missing {self.config.env_key} for {self.config.display_name}")

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "stream": True,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
        }
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                with client.stream("POST", f"{self.base_url}/chat/completions", headers=headers, json=payload) as resp:
                    if resp.status_code in (401, 403):
                        raise AuthError(f"{self.config.display_name} authentication failed ({resp.status_code})")
                    if resp.status_code == 429:
                        raise RateLimitError(f"{self.config.display_name} rate limited (429)")
                    if resp.status_code >= 500:
                        raise ServerOutageError(f"{self.config.display_name} server error ({resp.status_code})")
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        obj = json.loads(data)
                        delta = obj.get("choices", [{}])[0].get("delta", {}).get("content")
                        if delta:
                            yield delta
        except (AuthError, RateLimitError, ServerOutageError):
            raise
        except httpx.HTTPError as exc:
            raise NetworkError(f"{self.config.display_name} network error: {exc}") from exc


class GeminiProvider(AIProvider):
    """Streaming adapter for Google Gemini REST API."""

    def stream_plan(self, system_prompt: str, messages: list[dict[str, Any]]) -> Iterator[str]:
        if not self.api_key:
            raise AuthError("Missing GEMINI_API_KEY for Google Gemini")
        url = f"{self.config.base_url}/models/{self.model}:streamGenerateContent?alt=sse&key={self.api_key}"
        contents = [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": str(m["content"])}]}
            for m in messages
        ]
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
        }
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                with client.stream("POST", url, json=payload) as resp:
                    if resp.status_code in (401, 403):
                        raise AuthError(f"Gemini authentication failed ({resp.status_code})")
                    if resp.status_code == 429:
                        raise RateLimitError("Gemini rate limit reached (429)")
                    if resp.status_code >= 500:
                        raise ServerOutageError(f"Gemini server error ({resp.status_code})")
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        obj = json.loads(line[5:].strip())
                        for cand in obj.get("candidates", []):
                            for part in cand.get("content", {}).get("parts", []):
                                if "text" in part:
                                    yield part["text"]
        except (AuthError, RateLimitError, ServerOutageError):
            raise
        except httpx.HTTPError as exc:
            raise NetworkError(f"Gemini network error: {exc}") from exc


class AnthropicProvider(AIProvider):
    """Streaming adapter for Anthropic Claude Messages API."""

    def stream_plan(self, system_prompt: str, messages: list[dict[str, Any]]) -> Iterator[str]:
        if not self.api_key:
            raise AuthError("Missing ANTHROPIC_API_KEY for Anthropic Claude")
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 2048,
            "stream": True,
            "system": system_prompt,
            "messages": messages,
        }
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                with client.stream("POST", f"{self.config.base_url}/messages", headers=headers, json=payload) as resp:
                    if resp.status_code in (401, 403):
                        raise AuthError(f"Anthropic authentication failed ({resp.status_code})")
                    if resp.status_code == 429:
                        raise RateLimitError("Anthropic rate limit reached (429)")
                    if resp.status_code >= 500:
                        raise ServerOutageError(f"Anthropic server error ({resp.status_code})")
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        obj = json.loads(line[5:].strip())
                        if obj.get("type") == "content_block_delta":
                            text = obj.get("delta", {}).get("text")
                            if text:
                                yield text
        except (AuthError, RateLimitError, ServerOutageError):
            raise
        except httpx.HTTPError as exc:
            raise NetworkError(f"Anthropic network error: {exc}") from exc


class ScriptedProvider(AIProvider):
    """Deterministic local/test provider that yields scripted chunks or raises configured errors."""

    def __init__(
        self,
        name: str = "scripted",
        chunks: list[str] | None = None,
        error: Exception | None = None,
        supports_vision: bool = True,
    ) -> None:
        cfg = ProviderConfig(
            name=name,
            display_name=name,
            default_model=f"{name}-v1",
            env_key=None,
            base_url="local://scripted",
            supports_vision=supports_vision,
            is_local=True,
        )
        super().__init__(cfg)
        self._chunks = list(chunks or [])
        self._error = error

    def stream_plan(self, system_prompt: str, messages: list[dict[str, Any]]) -> Iterator[str]:
        if self._error is not None:
            raise self._error
        for chunk in self._chunks:
            yield chunk
