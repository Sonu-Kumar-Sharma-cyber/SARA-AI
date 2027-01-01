"""SARA Pilot (Computer Use) Safety Guard & Confirmation Policy — SARA v9.0.

Integrates OpenUltron #491 canonical risky-key-combo detection (Apache 2.0) with
SARA's structured action planner, destructive-action confirmation, outbound
submit guard, shell command sanitizer, and Stop/Cancel support.
"""

from __future__ import annotations

import re
import threading
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from sara.diagnostics.error_center import redact_secrets

_KEY_ALIASES = {
    "control": "ctrl",
    "del": "delete",
    "windows": "win",
    "super": "win",
    "cmd": "win",
    "return": "enter",
}
_MODIFIERS = ("ctrl", "shift", "alt", "win")

# Includes OpenUltron #491 additions: ctrl+a, backspace, shift+backspace, ctrl+backspace.
RISKY_KEYS = {
    "alt+f4",
    "ctrl+a",
    "ctrl+w",
    "ctrl+shift+w",
    "shift+delete",
    "delete",
    "ctrl+shift+delete",
    "ctrl+alt+delete",
    "backspace",
    "shift+backspace",
    "ctrl+backspace",
    "win+l",
}

SUBMIT_KEYS = {"enter", "ctrl+enter"}

_RISKY_TARGET_RE = re.compile(
    r"\b(delete|remove|erase|format|uninstall|install|send|post|publish|submit|buy|pay|purchase|order|"
    r"transfer|empty recycle|reset|sign out|log ?out|shut ?down|restart|turn off|allow|grant|accept|agree)\b"
    r"|^close( tab| window)?$",
    re.I,
)

_OUTBOUND_CONTEXT_RE = re.compile(
    r"\b(send|post|publish|submit|reply|tweet|comment|share|buy|pay|purchase|"
    r"place order|checkout|check out|transfer|message|email|whatsapp|mail|chat)\b",
    re.I,
)

_SEARCH_BOX_RE = re.compile(r"\b(search|address|find|filter|url|go to|calculator)\b", re.I)

_DANGEROUS_SHELL_RE = re.compile(
    r"(?i)(\brm\s+-rf\b|\bdel\s+/[fsq]|\brmdir\s+/s\b|\bformat\s+[a-z]:|\bshutdown\b|\brestart-computer\b|"
    r"\bpowershell\b.*-enc|\breg\s+delete\b|\bdiskpart\b|\bbcdedit\b|\bcurl\b.*\|\s*(?:sh|bash|powershell|iex))",
)


def normalize_key_combo(combo: str) -> str:
    """Normalize key combos so 'f4+alt', 'control+a', 'shift+del', 'ctrl + a' map canonically."""
    raw_parts = [p.strip().lower() for p in str(combo or "").split("+") if p.strip()]
    mapped = [_KEY_ALIASES.get(p, p) for p in raw_parts]
    mods = sorted((k for k in mapped if k in _MODIFIERS), key=_MODIFIERS.index)
    rest = [k for k in mapped if k not in _MODIFIERS]
    return "+".join(mods + rest)


def is_risky_key_combo(combo: str) -> bool:
    """Return True if the normalized key combination requires explicit user confirmation."""
    return normalize_key_combo(combo) in RISKY_KEYS


@dataclass
class PilotAction:
    kind: str  # key_combo | click | type | shell | file_delete | send_message | purchase | system_power
    target: str = ""
    keys: str = ""
    command: str = ""
    app_context: str = ""
    control_type: str = ""


@dataclass
class PilotDecision:
    allowed: bool
    requires_confirmation: bool
    blocked: bool
    reason: str
    normalized_keys: str = ""
    risk_level: str = "low"  # low | medium | high | critical
    user_prompt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SafetyPilot:
    """Evaluates Pilot actions before execution and supports immediate Stop/Cancel."""

    def __init__(self) -> None:
        self._cancel_event = threading.Event()

    def request_cancel(self) -> Dict[str, Any]:
        self._cancel_event.set()
        return {"ok": True, "cancelled": True, "message": "SARA Pilot action stopped."}

    def reset_cancel(self) -> None:
        self._cancel_event.clear()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def evaluate(self, action: PilotAction) -> PilotDecision:
        if self._cancel_event.is_set():
            return PilotDecision(
                allowed=False,
                requires_confirmation=False,
                blocked=True,
                reason="Pilot execution was cancelled by the user.",
                risk_level="high",
                user_prompt="Pilot action cancelled.",
            )

        kind = (action.kind or "").strip().lower()
        target = redact_secrets(action.target)
        ctx = redact_secrets(action.app_context)

        if kind == "key_combo":
            norm = normalize_key_combo(action.keys)
            if norm in RISKY_KEYS:
                return PilotDecision(
                    allowed=False,
                    requires_confirmation=True,
                    blocked=False,
                    reason=f"Risky key combination '{norm}' requires explicit confirmation (#491 guard).",
                    normalized_keys=norm,
                    risk_level="high",
                    user_prompt=f"Confirm '{norm}' in {ctx or 'active window'}? [Allow / Cancel]",
                )
            if norm in SUBMIT_KEYS:
                if _OUTBOUND_CONTEXT_RE.search(f"{target} {ctx}") and not _SEARCH_BOX_RE.search(target):
                    return PilotDecision(
                        allowed=False,
                        requires_confirmation=True,
                        blocked=False,
                        reason=f"Submit key '{norm}' inside outbound context requires confirmation.",
                        normalized_keys=norm,
                        risk_level="high",
                        user_prompt=f"Confirm sending/submitting with '{norm}' in {ctx or target}?",
                    )
            return PilotDecision(
                allowed=True,
                requires_confirmation=False,
                blocked=False,
                reason="Safe key combination.",
                normalized_keys=norm,
                risk_level="low",
            )

        if kind == "shell":
            cmd = str(action.command or "").strip()
            if _DANGEROUS_SHELL_RE.search(cmd):
                return PilotDecision(
                    allowed=False,
                    requires_confirmation=True,
                    blocked=True,
                    reason="Unvalidated destructive shell command blocked pending explicit user approval.",
                    risk_level="critical",
                    user_prompt=f"Blocked high-risk command: {redact_secrets(cmd)[:120]}. Explicit confirmation required.",
                )
            return PilotDecision(
                allowed=False,
                requires_confirmation=True,
                blocked=False,
                reason="Shell execution always requires user confirmation.",
                risk_level="medium",
                user_prompt=f"Allow running command: {redact_secrets(cmd)[:120]}?",
            )

        if kind in ("file_delete", "send_message", "purchase", "system_power", "install"):
            return PilotDecision(
                allowed=False,
                requires_confirmation=True,
                blocked=False,
                reason=f"Consequential action '{kind}' requires explicit user confirmation.",
                risk_level="high",
                user_prompt=f"Confirm {kind.replace('_', ' ')}: {target or ctx}?",
            )

        if kind == "click" and _RISKY_TARGET_RE.search(target):
            return PilotDecision(
                allowed=False,
                requires_confirmation=True,
                blocked=False,
                reason=f"Clicking '{target}' may trigger a destructive or external action.",
                risk_level="high",
                user_prompt=f"Confirm clicking '{target}'?",
            )

        return PilotDecision(
            allowed=True,
            requires_confirmation=False,
            blocked=False,
            reason="Safe read/navigation action.",
            risk_level="low",
        )
