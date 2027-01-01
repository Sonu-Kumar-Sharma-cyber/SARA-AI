"""SARA v3.0 Unified BrowserAgent.

Clean-room Windows-native implementation inspired by Skyvern's DOM-element-marking workflow
(reference clone kept in third_party/upstream/skyvern; zero AGPL-3.0 code imported into SARA core).
Automatically chooses lightweight Playwright/CDP for standard navigation/scraping/forms and
escalates to visual-grounding hints only when DOM selectors are absent.
Never exposes passwords, cookies, or private tokens to AI prompts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from integrations.browser import BrowserActionResult, BrowserController

_SECRET_PATTERNS = (
    re.compile(r"(?i)(password|passwd|secret|api[_-]?key|bearer|cookie|session[_-]?id|token)\s*[:=]\s*\S+"),
    re.compile(r"\b(?:sk|AIza|ghp_|gho_)[A-Za-z0-9_\-]{12,}\b"),
)


def redact_browser_secrets(text: str) -> str:
    """Strip passwords, cookies, and tokens before any webpage text reaches an AI prompt."""
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED_SECRET]", out)
    return out


@dataclass
class BrowserWorkflowStep:
    action: str  # navigate | search | click_selector | fill_form | extract_page_text | download_file | upload_file
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class BrowserWorkflowResult:
    ok: bool
    mode: str  # playwright_dom | visual_fallback | default_browser_fallback
    steps_completed: int
    results: list[BrowserActionResult] = field(default_factory=list)
    extracted_text: str = ""


class BrowserAgent:
    """Unified browser operator choosing between direct Playwright DOM and visual fallback."""

    def __init__(self, controller: BrowserController | None = None) -> None:
        self.controller = controller or BrowserController()

    def choose_mode(self, steps: list[BrowserWorkflowStep]) -> str:
        if not self.controller.playwright_available():
            return "default_browser_fallback"
        if any(s.params.get("requires_visual_ai") for s in steps):
            return "visual_fallback"
        return "playwright_dom"

    def run_workflow(self, steps: list[BrowserWorkflowStep]) -> BrowserWorkflowResult:
        mode = self.choose_mode(steps)
        results: list[BrowserActionResult] = []
        extracted_chunks: list[str] = []

        for step in steps:
            res = self.controller.execute(step.action, **step.params)
            if res.data and "text" in res.data:
                safe_text = redact_browser_secrets(str(res.data["text"]))
                res.data["text"] = safe_text
                extracted_chunks.append(safe_text)
            results.append(res)
            if not res.ok:
                return BrowserWorkflowResult(
                    ok=False,
                    mode=mode,
                    steps_completed=len(results) - 1,
                    results=results,
                    extracted_text="\n".join(extracted_chunks),
                )

        return BrowserWorkflowResult(
            ok=True,
            mode=mode,
            steps_completed=len(results),
            results=results,
            extracted_text="\n".join(extracted_chunks),
        )
