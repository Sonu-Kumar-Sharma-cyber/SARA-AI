"""SARA v3.0 4-Path Fast Execution Intent Router.

Adapted in part from Open Skydive (MIT License, https://github.com/Anil-matcha/open-skydive).
Routes every command to the lowest-latency safe execution pathway:
  - PATH_A_INSTANT_LOCAL: Zero-LLM local OS/file/app/volume/screenshot commands.
  - PATH_B_FAST_AI: Lightweight single-turn Q&A, summarization, or quick reasoning.
  - PATH_C_AUTONOMOUS: Multi-step projects, coding, research + PDF/report, parallel DAGs.
  - PATH_D_COMPUTER_USE: Visual GUI interaction with desktop apps or interactive websites.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class ExecutionPath(str, Enum):
    PATH_A_INSTANT_LOCAL = "PATH_A_INSTANT_LOCAL"
    PATH_B_FAST_AI = "PATH_B_FAST_AI"
    PATH_C_AUTONOMOUS = "PATH_C_AUTONOMOUS"
    PATH_D_COMPUTER_USE = "PATH_D_COMPUTER_USE"


@dataclass(frozen=True)
class IntentDecision:
    path: ExecutionPath
    confidence: float
    reason: str
    requires_llm: bool
    tags: tuple[str, ...] = field(default_factory=tuple)


_PATH_A_PATTERNS = [
    r"^(open|launch|start|kholo|khol)\s+.+$",
    r"^.+(\s+kholo|\s+chalu karo)$",
    r"^(take|capture)\s+(a\s+)?screenshot",
    r"^(volume|mute|unmute|awaz)",
    r"^(create|make|new)\s+(a\s+)?(file|folder|directory)",
    r"^rename\s+(file|folder)",
    r"^(system|computer|pc)\s+info",
    r"^refresh\s+apps$",
    r"^(check|list)\s+(software\s+)?updates?$",
]

_PATH_D_KEYWORDS = (
    "click", "double click", "right click", "drag", "draw ", "paint", "photoshop",
    "capcut", "premiere", "davinci", "fill form", "fill out", "scroll down",
    "browser", "website", "login", "button", "export", "screen",
)

_PATH_C_KEYWORDS = (
    "research", "compare", "generate a pdf", "create a report", "build a",
    "write code", "fix bug", "debug", "refactor", "unit test", "multi-step",
    "workflow", "automate", "edit video", "trim video", "compress video",
    "export 9:16", "convert to", "batch", "install", "upgrade all",
)


class FourPathIntentRouter:
    """Deterministic sub-millisecond intent router for SARA v3.0."""

    def classify(self, instruction: str) -> IntentDecision:
        text = (instruction or "").strip()
        low = text.lower()
        if not low:
            return IntentDecision(ExecutionPath.PATH_B_FAST_AI, 0.5, "Empty input", True)

        # Compound multi-step requests ("research X, compare Y, generate PDF") go to Path C
        multi_clause = any(sep in low for sep in (" and then ", " then ", ", prepare ", ", generate ", " aur phir "))
        if any(k in low for k in _PATH_C_KEYWORDS) or (multi_clause and len(low.split()) >= 8):
            return IntentDecision(
                ExecutionPath.PATH_C_AUTONOMOUS, 0.92,
                "Multi-step, coding, media, or autonomous research workflow", True, ("autonomous",),
            )

        for pat in _PATH_A_PATTERNS:
            if re.match(pat, low, re.IGNORECASE):
                return IntentDecision(
                    ExecutionPath.PATH_A_INSTANT_LOCAL, 0.95,
                    "Instant local OS/app/file command (zero LLM latency)", False, ("local",),
                )

        if any(k in low for k in _PATH_D_KEYWORDS):
            return IntentDecision(
                ExecutionPath.PATH_D_COMPUTER_USE, 0.90,
                "Requires visual desktop UI or interactive browser control", True, ("computer_use",),
            )

        return IntentDecision(
            ExecutionPath.PATH_B_FAST_AI, 0.80,
            "Single-turn reasoning, explanation, or quick AI response", True, ("fast_ai",),
        )
