"""SARA v2.5 System Software Update Manager (winget wrapper with Category A/B permission gates)."""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Callable

from executor.permissions import ActionCategory, PermissionGate


@dataclass(frozen=True)
class OutdatedApp:
    name: str
    app_id: str
    current_version: str
    available_version: str


@dataclass
class UpdateOperationResult:
    ok: bool
    action: str
    category: ActionCategory
    message: str
    apps: list[OutdatedApp] = field(default_factory=list)
    requires_approval: bool = False
    stdout: str = ""


def parse_winget_upgrade_table(output: str) -> list[OutdatedApp]:
    """Parse `winget upgrade --include-unknown` tabular output into structured OutdatedApp rows."""
    lines = [ln.rstrip() for ln in (output or "").splitlines() if ln.strip()]
    sep_idx = -1
    for i, ln in enumerate(lines):
        if re.match(r"^-{10,}$", ln.strip()):
            sep_idx = i
            break
    if sep_idx < 0:
        return []
    apps: list[OutdatedApp] = []
    for ln in lines[sep_idx + 1 :]:
        if re.match(r"^\d+\s+upgrades?\s+available", ln.strip(), re.I):
            break
        parts = re.split(r"\s{2,}", ln.strip())
        if len(parts) >= 4:
            apps.append(OutdatedApp(name=parts[0], app_id=parts[1], current_version=parts[2], available_version=parts[3]))
    return apps


class WingetManager:
    """Checks and applies Windows software updates safely via winget."""

    def __init__(
        self,
        permissions: PermissionGate | None = None,
        runner: Callable[[list[str], float], tuple[int, str, str]] | None = None,
    ) -> None:
        self.permissions = permissions or PermissionGate()
        self._runner = runner

    def _winget_bin(self) -> str | None:
        return "winget" if self._runner is not None else shutil.which("winget")

    def _exec(self, argv: list[str], timeout_s: float = 120.0) -> tuple[int, str, str]:
        if self._runner is not None:
            return self._runner(argv, timeout_s)
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s, shell=False, check=False)
        return proc.returncode, proc.stdout, proc.stderr

    def check_updates(self) -> UpdateOperationResult:
        """Category A (Normal, read-only): list outdated Windows applications."""
        wb = self._winget_bin()
        if not wb:
            return UpdateOperationResult(
                False, "check_updates", ActionCategory.NORMAL,
                "winget is not available on this system. Install Windows App Installer from Microsoft Store.",
            )
        code, out, err = self._exec([wb, "upgrade", "--include-unknown"], 45.0)
        apps = parse_winget_upgrade_table(out)
        if code != 0 and not apps:
            return UpdateOperationResult(False, "check_updates", ActionCategory.NORMAL, f"winget check failed: {err.strip() or out.strip()}", stdout=out)
        msg = f"Found {len(apps)} software update(s) available." if apps else "All indexed apps are up to date."
        return UpdateOperationResult(True, "check_updates", ActionCategory.NORMAL, msg, apps=apps, stdout=out)

    def upgrade_app(self, app_id: str) -> UpdateOperationResult:
        """Category B (Sensitive): requires explicit user approval before upgrading an app."""
        decision = self.permissions.classify({"command": "shell", "cmd": f"winget upgrade --id {app_id}"})
        if not decision.allowed:
            return UpdateOperationResult(
                False, "upgrade_app", decision.category, decision.reason, requires_approval=decision.requires_approval
            )
        wb = self._winget_bin()
        if not wb:
            return UpdateOperationResult(False, "upgrade_app", ActionCategory.SENSITIVE, "winget is not installed.")
        code, out, err = self._exec(
            [wb, "upgrade", "--id", app_id, "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            300.0,
        )
        ok = code == 0
        return UpdateOperationResult(
            ok, "upgrade_app", ActionCategory.SENSITIVE,
            f"Upgraded {app_id} successfully." if ok else f"Upgrade failed for {app_id}: {err.strip() or out.strip()}",
            stdout=out,
        )

    def upgrade_all(self) -> UpdateOperationResult:
        """Category B (Sensitive): requires explicit user approval before bulk upgrading apps."""
        decision = self.permissions.classify({"command": "shell", "cmd": "winget upgrade --all"})
        if not decision.allowed:
            return UpdateOperationResult(
                False, "upgrade_all", decision.category, decision.reason, requires_approval=decision.requires_approval
            )
        wb = self._winget_bin()
        if not wb:
            return UpdateOperationResult(False, "upgrade_all", ActionCategory.SENSITIVE, "winget is not installed.")
        code, out, err = self._exec(
            [wb, "upgrade", "--all", "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            600.0,
        )
        ok = code == 0
        return UpdateOperationResult(
            ok, "upgrade_all", ActionCategory.SENSITIVE,
            "All eligible software updates completed." if ok else f"Bulk upgrade finished with errors: {err.strip()}",
            stdout=out,
        )

    def install_app(self, query: str) -> UpdateOperationResult:
        """Category B (Sensitive): requires explicit user approval before installing software."""
        decision = self.permissions.classify({"command": "shell", "cmd": f"winget install {query}"})
        if not decision.allowed:
            return UpdateOperationResult(
                False, "install_app", decision.category, decision.reason, requires_approval=decision.requires_approval
            )
        wb = self._winget_bin()
        if not wb:
            return UpdateOperationResult(False, "install_app", ActionCategory.SENSITIVE, "winget is not installed.")
        code, out, err = self._exec(
            [wb, "install", query, "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            300.0,
        )
        ok = code == 0
        return UpdateOperationResult(
            ok, "install_app", ActionCategory.SENSITIVE,
            f"Installed {query} successfully." if ok else f"Install failed for {query}: {err.strip() or out.strip()}",
            stdout=out,
        )
