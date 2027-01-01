"""Three-category security and action permission system (Normal, Sensitive, Restricted)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable


class ActionCategory(str, Enum):
    NORMAL = "A_NORMAL"
    SENSITIVE = "B_SENSITIVE"
    RESTRICTED = "C_RESTRICTED"


@dataclass(frozen=True)
class PermissionDecision:
    allowed: bool
    category: ActionCategory
    requires_approval: bool
    reason: str


_RESTRICTED_PATTERNS = [
    re.compile(r"\b(?:disable|turn\s+off|bypass)\b.*\b(?:defender|firewall|uac|antivirus|security)\b", re.I),
    re.compile(r"\bSet-MpPreference\b.*DisableRealtimeMonitoring", re.I),
    re.compile(r"\b(?:mimikatz|lsass|sam\s+dump|extract\s+password|steal\s+token)\b", re.I),
    re.compile(r"\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+[/\\~]", re.I),
    re.compile(r"\bformat\s+[a-z]:", re.I),
    re.compile(r"\brd\s+/s\s+/q\s+[a-z]:\\", re.I),
    re.compile(r"\breg\s+delete\s+hk(?:lm|cu)\\", re.I),
    re.compile(r"\b(?:curl|wget|iwr)\b.*\|\s*(?:sh|bash|iex|powershell)", re.I),
]

_SENSITIVE_PATTERNS = [
    re.compile(r"\b(?:del|erase|remove-item|rm|rmdir|unlink|shutil\.rmtree)\b", re.I),
    re.compile(r"\b(?:winget|choco|msiexec|pip\s+install|npm\s+install\s+-g)\b", re.I),
    re.compile(r"\b(?:runas|Start-Process\s+.*-Verb\s+RunAs)\b", re.I),
    re.compile(r"\b(?:send\s+email|send\s+message|upload|publish|overwrite)\b", re.I),
    re.compile(r"\b(?:netsh|icacls|takeown|bcdedit|shutdown|restart-computer)\b", re.I),
]


class PermissionGate:
    """Evaluates every command against Category A (Normal), B (Sensitive), and C (Restricted)."""

    def __init__(self, approval_callback: Callable[[dict[str, Any], str], bool] | None = None) -> None:
        self._approval_callback = approval_callback

    def classify(self, command: dict[str, Any]) -> PermissionDecision:
        cmd_name = str(command.get("command", "")).lower()
        payload_text = " ".join(str(v) for k, v in command.items() if k != "command" and v is not None)

        # Category C — Restricted: never execute automatically
        for pat in _RESTRICTED_PATTERNS:
            if pat.search(payload_text):
                return PermissionDecision(
                    allowed=False,
                    category=ActionCategory.RESTRICTED,
                    requires_approval=False,
                    reason="Blocked by SARA Category C policy: restricted security/destructive operation.",
                )

        # Category B — Sensitive: requires explicit user approval
        sensitive_hit = False
        if cmd_name == "shell":
            for pat in _SENSITIVE_PATTERNS:
                if pat.search(payload_text):
                    sensitive_hit = True
                    break
        elif command.get("destructive") or command.get("overwrite"):
            sensitive_hit = True
        else:
            for pat in _SENSITIVE_PATTERNS:
                if pat.search(payload_text):
                    sensitive_hit = True
                    break

        if sensitive_hit:
            if self._approval_callback is not None:
                approved = bool(self._approval_callback(command, "Sensitive action requires user approval"))
                return PermissionDecision(
                    allowed=approved,
                    category=ActionCategory.SENSITIVE,
                    requires_approval=True,
                    reason="Approved by user" if approved else "Denied by user (Category B sensitive action)",
                )
            return PermissionDecision(
                allowed=False,
                category=ActionCategory.SENSITIVE,
                requires_approval=True,
                reason="Category B sensitive action requires explicit user approval.",
            )

        # Category A — Normal
        return PermissionDecision(
            allowed=True,
            category=ActionCategory.NORMAL,
            requires_approval=False,
            reason="Allowed (Category A normal action)",
        )
