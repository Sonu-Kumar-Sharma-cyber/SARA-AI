"""Provider failover with error classification, backoff, and capability-change disclosure."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Iterator

from .base import AIProvider, AuthError, NetworkError, ProviderError, RateLimitError, ServerOutageError


@dataclass(frozen=True)
class FailoverEvent:
    from_provider: str
    to_provider: str
    failure_kind: str  # auth | rate_limit | network | outage | error
    reason: str
    capability_notice: str


class FailoverRouter:
    """Executes streaming requests with retry-on-transient and explicit failover disclosure."""

    def __init__(self, providers: list[AIProvider], max_retries_per_provider: int = 1, backoff_s: float = 0.05) -> None:
        if not providers:
            raise ValueError("FailoverRouter requires at least one provider")
        self.providers = providers
        self.max_retries_per_provider = max(0, max_retries_per_provider)
        self.backoff_s = backoff_s
        self.events: list[FailoverEvent] = []
        self.active_provider: AIProvider = providers[0]

    @staticmethod
    def _classify_error(exc: Exception) -> tuple[str, bool]:
        if isinstance(exc, AuthError):
            return "auth", False
        if isinstance(exc, RateLimitError):
            return "rate_limit", True
        if isinstance(exc, NetworkError):
            return "network", True
        if isinstance(exc, ServerOutageError):
            return "outage", True
        return "error", False

    def stream_with_failover(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
    ) -> Iterator[str]:
        primary = self.providers[0]
        last_exc: Exception | None = None

        for idx, provider in enumerate(self.providers):
            attempts = self.max_retries_per_provider + 1
            for attempt in range(attempts):
                try:
                    self.active_provider = provider
                    yield from provider.stream_plan(system_prompt, messages)
                    return
                except Exception as exc:
                    last_exc = exc
                    kind, retryable = self._classify_error(exc)
                    if retryable and attempt + 1 < attempts:
                        time.sleep(self.backoff_s * (2 ** attempt))
                        continue
                    # Move to next fallback provider if available
                    if idx + 1 < len(self.providers):
                        nxt = self.providers[idx + 1]
                        cap_diff = ""
                        if primary.config.supports_vision and not nxt.config.supports_vision:
                            cap_diff = f"Notice: fallback model '{nxt.model}' does not support vision."
                        else:
                            cap_diff = f"Switched from {provider.config.display_name} ({provider.model}) to {nxt.config.display_name} ({nxt.model})."
                        self.events.append(FailoverEvent(
                            from_provider=provider.config.name,
                            to_provider=nxt.config.name,
                            failure_kind=kind,
                            reason=str(exc),
                            capability_notice=cap_diff,
                        ))
                    break

        raise ProviderError(f"All configured providers failed. Last error: {last_exc}")
