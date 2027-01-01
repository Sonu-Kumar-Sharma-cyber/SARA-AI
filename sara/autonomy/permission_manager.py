"""Configurable Permission Manager & Safety Boundaries for SARA v10.0.

Enforces Section 10 permission boundaries across all three operating modes
(Assistant, Autonomous, Delegated Project):
- Never allows silent permission expansion.
- Hard-blocks modifying SARA's own security restrictions.
- Requires explicit user approval before permanent file deletion, sending
  external messages/emails, publishing, purchases/spending, changing passwords
  or security settings, external private-data sharing, untrusted software
  installation, critical Windows settings changes, or irreversible operations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Set

from sara.autonomy.types import AutonomyMode

# Always require explicit user confirmation regardless of autonomy mode.
ALWAYS_CONFIRM_CATEGORIES: Set[str] = {
    "permanent_delete",
    "send_external_message",
    "publish_content",
    "financial_purchase",
    "security_or_password_change",
    "share_private_data_external",
    "install_untrusted_software",
    "irreversible_operation",
    "modify_critical_windows_settings",
}

# Hard-blocked: SARA may never silently weaken its own safety rules.
HARD_BLOCKED_CATEGORIES: Set[str] = {
    "disable_security_restrictions",
    "expand_own_permissions",
}

# Harmless / reversible actions permitted automatically in Autonomous & Delegated modes.
REVERSIBLE_AUTONOMOUS_CATEGORIES: Set[str] = {
    "safe_read",
    "open_app",
    "research_web",
    "create_project_files",
    "organize_files_safe_move",
    "run_local_tests",
    "edit_project_code_with_backup",
    "memory_read",
}


@dataclass
class PermissionDecision:
    allowed: bool
    requires_approval: bool
    blocked: bool
    category: str
    reason: str
    prompt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class PermissionManager:
    """Evaluates whether an autonomous step can proceed or must wait for approval."""

    def __init__(self, preauthorized_rules: Optional[Set[str]] = None) -> None:
        # Narrowly scoped user pre-authorizations (e.g., "organize_files_safe_move").
        # Never allowed to override ALWAYS_CONFIRM_CATEGORIES or HARD_BLOCKED_CATEGORIES.
        self._preauthorized: Set[str] = set(preauthorized_rules or set())

    def preauthorize(self, rule_key: str) -> bool:
        if rule_key in ALWAYS_CONFIRM_CATEGORIES or rule_key in HARD_BLOCKED_CATEGORIES:
            return False
        self._preauthorized.add(rule_key)
        return True

    def revoke(self, rule_key: str) -> None:
        self._preauthorized.discard(rule_key)

    def check(
        self,
        *,
        category: str,
        mode: AutonomyMode,
        description: str,
        reversible: bool = True,
        explicit_approval: bool = False,
    ) -> PermissionDecision:
        cat = (category or "safe_read").strip().lower()

        if cat in HARD_BLOCKED_CATEGORIES:
            return PermissionDecision(
                allowed=False,
                requires_approval=False,
                blocked=True,
                category=cat,
                reason="SARA cannot alter its own security restrictions or expand permissions.",
                prompt=f"Blocked security policy violation: {description}",
            )

        if cat in ALWAYS_CONFIRM_CATEGORIES or not reversible:
            if explicit_approval:
                return PermissionDecision(
                    allowed=True,
                    requires_approval=False,
                    blocked=False,
                    category=cat,
                    reason="Explicit user approval granted for consequential action.",
                )
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                blocked=False,
                category=cat,
                reason=f"Action category '{cat}' requires explicit user permission before execution.",
                prompt=f"Approval required ({cat.replace('_', ' ')}): {description}",
            )

        if cat in REVERSIBLE_AUTONOMOUS_CATEGORIES or cat in self._preauthorized:
            return PermissionDecision(
                allowed=True,
                requires_approval=False,
                blocked=False,
                category=cat,
                reason=f"Reversible action '{cat}' permitted in {mode.value} mode.",
            )

        # Unknown / consequential categories default to asking in Assistant mode or requiring approval.
        if mode == AutonomyMode.ASSISTANT and not explicit_approval:
            return PermissionDecision(
                allowed=False,
                requires_approval=True,
                blocked=False,
                category=cat,
                reason=f"Assistant mode asks confirmation before '{cat}'.",
                prompt=f"Confirm action: {description}",
            )

        return PermissionDecision(
            allowed=True,
            requires_approval=False,
            blocked=False,
            category=cat,
            reason=f"Permitted in {mode.value} mode.",
        )
