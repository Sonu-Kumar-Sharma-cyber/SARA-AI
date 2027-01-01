"""SARA UIA-First Contextual Screen & Code Copilot (Zero-Screenshot Privacy-First).

Uses foreground window title, process name, and Windows UI Automation elements
to explain code errors, identify the next clickable control for SARA's spatial
cursor, and automatically switch to quiet mode during recording/meetings/gaming —
without uploading screenshots to any cloud provider.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Sequence

from sara.planner.daily_briefing import QUIET_APP_KEYWORDS
from vision.element_detection import UIElement, WindowsUIAScanner


_CODE_ERROR_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"NullPointerException", re.I),
        "Java NullPointerException",
        "Koi variable null hai jahan method ya field call ho raha hai. Pehle `if (obj != null)` check lagao ya default value initialize karo.",
    ),
    (
        re.compile(r"SyntaxError|IndentationError", re.I),
        "Python Syntax / Indentation Error",
        "Line ke colon (`:`), brackets, ya 4-space indentation check karo — wahin syntax break ho raha hai.",
    ),
    (
        re.compile(r"TypeError:\s*Cannot read propert", re.I),
        "JavaScript Undefined Property",
        "Object undefined/null hai. Optional chaining (`obj?.prop`) use karo ya pehle value verify karo.",
    ),
    (
        re.compile(r"ModuleNotFoundError|Cannot find module", re.I),
        "Missing Dependency / Module",
        "Required package installed nahi hai — Python ke liye `pip install` ya Node ke liye `npm install` chalao.",
    ),
    (
        re.compile(r"EADDRINUSE|Address already in use", re.I),
        "Port Already In Use",
        "Is port par pehle se koi server chal raha hai. Purana process band karo ya doosra port use karo.",
    ),
)


@dataclass(frozen=True)
class CopilotInsight:
    app_context: str  # vscode | browser | explorer | terminal | quiet | general
    privacy_quiet: bool
    title: str
    hint_hinglish: str
    target_element: UIElement | None = None
    requires_screenshot: bool = False

    def to_spatial_mark(self) -> dict[str, Any]:
        """Convert insight into a payload for SARA's Electron spatial overlay cursor."""
        cx, cy = self.target_element.center if self.target_element else (640, 220)
        return {
            "action": "answer",
            "x": cx,
            "y": cy,
            "tag": f"SARA · {self.app_context.upper()}",
            "title": self.title,
            "body": self.hint_hinglish,
            "verified": self.target_element is not None,
        }


class ScreenCopilot:
    """Zero-screenshot UIA-first contextual screen & code helper."""

    def __init__(self, scanner: WindowsUIAScanner | None = None) -> None:
        self.scanner = scanner or WindowsUIAScanner()

    @staticmethod
    def classify_app(window_title: str, process_name: str = "") -> tuple[str, bool]:
        combined = f"{window_title} {process_name}".lower()
        for kw in QUIET_APP_KEYWORDS:
            if kw in combined:
                return "quiet", True
        if any(k in combined for k in ("visual studio code", "vscode", "code.exe", "intellij", "pycharm")):
            return "vscode", False
        if any(k in combined for k in ("chrome", "edge", "firefox", "brave")):
            return "browser", False
        if any(k in combined for k in ("powershell", "cmd.exe", "windows terminal", "bash")):
            return "terminal", False
        if any(k in combined for k in ("file explorer", "explorer.exe")):
            return "explorer", False
        return "general", False

    def analyze(
        self,
        *,
        window_title: str,
        process_name: str = "",
        accessible_text: str = "",
        elements: Sequence[UIElement] | None = None,
        user_query: str = "",
    ) -> CopilotInsight:
        ctx, quiet = self.classify_app(window_title, process_name)
        if quiet:
            return CopilotInsight(
                app_context="quiet",
                privacy_quiet=True,
                title="Quiet / Privacy Mode",
                hint_hinglish="Recording, meeting ya gaming detect hua — SARA overlay aur screen inspection paused hai.",
                requires_screenshot=False,
            )

        ui_items = list(elements) if elements is not None else self.scanner.scan_foreground()
        combined_text = f"{accessible_text}\n" + "\n".join(e.name for e in ui_items)

        # 1. Code / terminal error detection from accessible UI text (zero screenshot)
        for pattern, err_title, err_hint in _CODE_ERROR_PATTERNS:
            if pattern.search(combined_text):
                # Prefer highlighting a Run/Fix/Problems button if present
                target = self._find_best_control(ui_items, ("quick fix", "fix", "problems", "run", "debug"))
                return CopilotInsight(
                    app_context=ctx,
                    privacy_quiet=False,
                    title=err_title,
                    hint_hinglish=err_hint,
                    target_element=target,
                    requires_screenshot=False,
                )

        # 2. Match user's target button/control request directly via UIA
        if user_query.strip():
            tokens = [t for t in re.findall(r"[a-z0-9]+", user_query.lower()) if len(t) > 2]
            target = self._find_best_control(ui_items, tuple(tokens))
            if target is not None:
                return CopilotInsight(
                    app_context=ctx,
                    privacy_quiet=False,
                    title=f'Control mil gaya: "{target.name}"',
                    hint_hinglish=f"SARA cursor ne '{target.name}' ({target.control_type}) locate kar liya hai — click karne ke liye confirm karo.",
                    target_element=target,
                    requires_screenshot=False,
                )

        return CopilotInsight(
            app_context=ctx,
            privacy_quiet=False,
            title=window_title or "Active Window",
            hint_hinglish=f"{len(ui_items)} interactive controls detect hue (zero-screenshot UIA mode).",
            target_element=ui_items[0] if ui_items else None,
            requires_screenshot=False,
        )

    @staticmethod
    def _find_best_control(elements: Sequence[UIElement], keywords: tuple[str, ...]) -> UIElement | None:
        if not elements or not keywords:
            return None
        best: tuple[int, UIElement] | None = None
        for el in elements:
            if not el.bounds_valid or not el.enabled:
                continue
            low = el.name.lower()
            score = sum(2 if kw == low else (1 if kw in low else 0) for kw in keywords)
            if score > 0 and (best is None or score > best[0]):
                best = (score, el)
        return best[1] if best else None
