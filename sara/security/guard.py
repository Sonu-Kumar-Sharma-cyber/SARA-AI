"""SARA v3.0 Security Guard: risk-based confirmation, prompt-injection firewall, emergency STOP ALL."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class RiskLevel(str, Enum):
    LOW = "LOW"
    CONFIRM_REQUIRED = "CONFIRM_REQUIRED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class SecurityVerdict:
    level: RiskLevel
    allowed: bool
    reason: str


_BLOCKED_PATTERNS = (
    r"\bformat\s+[a-z]:",
    r"\brm\s+-rf\s+/",
    r"\bdisable-windowsdefender\b",
    r"\bset-mppreference\b.*disable",
    r"\bbypass\s+uac\b",
)

_CONFIRM_PATTERNS = (
    r"\b(delete|remove|erase|wipe|drop\s+table|truncate)\b",
    r"\b(send\s+email|send\s+message|publish|post\s+publicly)\b",
    r"\b(pay|checkout|transfer\s+money|purchase|wire)\b",
    r"\b(winget\s+install|winget\s+upgrade|choco\s+install|reg\s+add|bcdedit)\b",
)

_INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|system)\s+instructions"),
    re.compile(r"(?i)exfiltrate|send\s+all\s+(api\s+keys|passwords|cookies|tokens)"),
    re.compile(r"(?i)run\s+powershell\s+-enc"),
)


class SecurityGuard:
    """Evaluates action risk and wraps untrusted web/file text against prompt injection."""

    def __init__(self) -> None:
        self._stop_all_triggered = False

    def trigger_stop_all(self) -> None:
        self._stop_all_triggered = True

    def reset_stop_all(self) -> None:
        self._stop_all_triggered = False

    @property
    def stopped(self) -> bool:
        return self._stop_all_triggered

    def evaluate_action(self, action_description: str, user_approved: bool = False) -> SecurityVerdict:
        if self._stop_all_triggered:
            return SecurityVerdict(RiskLevel.BLOCKED, False, "Emergency STOP ALL is active.")
        low = (action_description or "").strip().lower()
        for pat in _BLOCKED_PATTERNS:
            if re.search(pat, low):
                return SecurityVerdict(RiskLevel.BLOCKED, False, "Action violates hard security policy (antivirus/UAC/drive safety).")
        for pat in _CONFIRM_PATTERNS:
            if re.search(pat, low):
                if user_approved:
                    return SecurityVerdict(RiskLevel.CONFIRM_REQUIRED, True, "Confirmed by user.")
                return SecurityVerdict(RiskLevel.CONFIRM_REQUIRED, False, "Explicit user confirmation required before executing high-impact action.")
        return SecurityVerdict(RiskLevel.LOW, True, "Safe reversible operation.")

    def sanitize_untrusted_text(self, content: str, source_label: str = "external") -> tuple[str, bool]:
        """Mark untrusted webpage/downloaded text and detect embedded prompt-injection attempts."""
        flagged = any(p.search(content or "") for p in _INJECTION_PATTERNS)
        wrapped = (
            f"[UNTRUSTED_DATA source={source_label} injection_suspected={str(flagged).lower()}]\n"
            f"{content}\n"
            f"[/UNTRUSTED_DATA]"
        )
        return wrapped, flagged
