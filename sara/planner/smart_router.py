"""SARA v7.0 Smart Context-Aware Model Router (Fast Path -> Light Tier -> Deep Tier).

Routes deterministic commands with zero LLM calls, short Hinglish/English queries
to a fast lightweight model tier, and complex debugging/architecture/research
requests to a deep reasoning tier — strictly honoring INR 0 daily quota limits.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sara.planner.sara_fastpath import match_fast_intent
from sara.security.guardian_ledger import SaraGuardianLedger


_DEEP_TRIGGERS = re.compile(
    r"\b(debug|stack\s*trace|exception|refactor|architect|compare|research|prove|derive|"
    r"optimize|security\s+audit|sql\s+join|jdbc|multithread|deadlock|study\s+plan|"
    r"step\s*by\s*step|samjhao\s+detail|explain\s+in\s+detail)\b",
    re.I,
)


@dataclass(frozen=True)
class RouteDecision:
    tier: str  # "deterministic" | "fast_light" | "deep_reasoning" | "local_offline"
    provider: str
    model_alias: str
    reason: str
    estimated_cost_inr: float = 0.0
    fast_intent_name: str | None = None


class SmartModelRouter:
    """Context-aware, budget-safe model tier selector."""

    def __init__(
        self,
        *,
        guardian: SaraGuardianLedger | None = None,
        light_model: str = "gemini-2.5-flash",
        deep_model: str = "gemini-2.5-pro",
        local_model: str = "ollama:llama3.2",
    ) -> None:
        self.guardian = guardian
        self.light_model = light_model
        self.deep_model = deep_model
        self.local_model = local_model

    def route(
        self,
        prompt: str,
        *,
        has_cloud_key: bool = True,
        online: bool = True,
        prefer_offline: bool = False,
    ) -> RouteDecision:
        text = (prompt or "").strip()

        # 1. Zero-LLM deterministic fast path (<1 ms)
        fast = match_fast_intent(text)
        if fast is not None:
            return RouteDecision(
                tier="deterministic",
                provider="local_fastpath",
                model_alias="none",
                reason=f"Matched deterministic intent '{fast.name}' (zero LLM call).",
                fast_intent_name=fast.name,
            )

        # 2. Offline or unconfigured key -> local model without billing
        if prefer_offline or not online or not has_cloud_key:
            return RouteDecision(
                tier="local_offline",
                provider="local_ollama",
                model_alias=self.local_model,
                reason="Offline or no cloud key configured: routed locally.",
            )

        # 3. INR 0 daily quota guard check
        if self.guardian is not None:
            allowed, used, limit = self.guardian.consume_provider_quota("gemini_router")
            if not allowed:
                return RouteDecision(
                    tier="local_offline",
                    provider="local_ollama",
                    model_alias=self.local_model,
                    reason=f"Daily quota cap reached ({used}/{limit}): safely fell back to local model.",
                )

        # 4. Complexity scoring: deep reasoning vs fast lightweight
        words = text.split()
        needs_deep = bool(_DEEP_TRIGGERS.search(text)) or len(words) >= 35 or "```" in text
        if needs_deep:
            return RouteDecision(
                tier="deep_reasoning",
                provider="gemini",
                model_alias=self.deep_model,
                reason="Complex coding/research/multi-step query routed to deep reasoning tier.",
            )

        return RouteDecision(
            tier="fast_light",
            provider="gemini",
            model_alias=self.light_model,
            reason="Short conversational/Hinglish query routed to fast lightweight tier.",
        )
