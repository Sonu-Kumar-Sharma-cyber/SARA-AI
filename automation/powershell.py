"""Controlled shell/PowerShell executor with permission gate, arg-list safety, and timeouts."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from executor.permissions import ActionCategory, PermissionGate


@dataclass(frozen=True)
class ShellResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str
    category: ActionCategory
    elapsed_ms: float
    blocked_reason: str = ""


class ControlledShellExecutor:
    def __init__(self, permissions: PermissionGate | None = None) -> None:
        self.permissions = permissions or PermissionGate()

    def run(
        self,
        argv: list[str],
        cwd: Path | str | None = None,
        timeout_s: float = 15.0,
    ) -> ShellResult:
        if not argv or not all(isinstance(a, str) and a for a in argv):
            return ShellResult(False, -1, "", "Empty or invalid argv", ActionCategory.RESTRICTED, 0.0, "Invalid argv")

        cmd_str = " ".join(argv)
        decision = self.permissions.classify({"command": "shell", "cmd": cmd_str})
        if not decision.allowed:
            return ShellResult(False, -1, "", "", decision.category, 0.0, decision.reason)

        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                argv,
                cwd=str(cwd) if cwd else None,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                shell=False,  # Strict argument-list execution: never unsafe shell string concatenation
                check=False,
            )
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            return ShellResult(proc.returncode == 0, proc.returncode, proc.stdout, proc.stderr, decision.category, elapsed)
        except subprocess.TimeoutExpired:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            return ShellResult(False, -1, "", f"Command timed out after {timeout_s}s", decision.category, elapsed)
        except Exception as exc:
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            return ShellResult(False, -1, "", str(exc), decision.category, elapsed)
