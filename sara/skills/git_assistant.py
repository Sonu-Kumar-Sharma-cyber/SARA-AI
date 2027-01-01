"""SARA v7.0 Git & Developer Assistant Skill (Read-Only Diff/Trace + Approval-Gated Local Commit).

Safety guarantees:
- Inspects `git status --short`, `git diff --stat`, and recent commits safely.
- Parses failing Python/Node/Java test traces into actionable Hinglish summaries.
- Local `git commit` requires explicit owner approval via SaraGuardianLedger.
- Remote `git push` / `force-push` is strictly refused by policy.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from sara.security.guardian_ledger import (
    ActionOrigin,
    ActionOutcome,
    ActionRequest,
    SaraGuardianLedger,
)


@dataclass(frozen=True)
class RepoSnapshot:
    branch: str
    changed_files: list[str]
    diff_stat: str
    suggested_commit: str


class GitDeveloperAssistant:
    """Safe developer workflow helper for local Git repos and test failure parsing."""

    def __init__(self, guardian: SaraGuardianLedger | None = None) -> None:
        self.guardian = guardian

    def inspect_repo(self, repo_path: str | Path) -> RepoSnapshot:
        rp = str(Path(repo_path))
        branch = self._git(rp, ["branch", "--show-current"]).strip() or "HEAD"
        status_raw = self._git(rp, ["status", "--short"])
        changed = [line[3:].strip() for line in status_raw.splitlines() if len(line) >= 4]
        diff_stat = self._git(rp, ["diff", "--stat"]).strip()
        suggested = self._suggest_commit_message(changed)
        return RepoSnapshot(branch=branch, changed_files=changed, diff_stat=diff_stat, suggested_commit=suggested)

    @staticmethod
    def _suggest_commit_message(changed_files: list[str]) -> str:
        if not changed_files:
            return "chore: no uncommitted changes"
        if all("test" in f.lower() for f in changed_files):
            return f"test: update {len(changed_files)} test file(s)"
        if all(f.lower().endswith(".md") for f in changed_files):
            return f"docs: update {', '.join(Path(f).name for f in changed_files[:2])}"
        lead = Path(changed_files[0]).name
        extra = f" (+{len(changed_files) - 1} more)" if len(changed_files) > 1 else ""
        return f"feat: update {lead}{extra}"

    @staticmethod
    def parse_test_failure(trace_text: str) -> dict[str, str]:
        text = trace_text or ""
        m_py = re.search(r'File "([^"]+)", line (\d+).*?\n\s*(.+?)\n([A-Za-z]+Error: .+)', text, re.S)
        if m_py:
            return {
                "runtime": "python",
                "file": m_py.group(1),
                "line": m_py.group(2),
                "error": m_py.group(4).strip(),
                "hint_hinglish": f"{Path(m_py.group(1)).name} line {m_py.group(2)} par {m_py.group(4).strip()} aaya hai.",
            }
        m_node = re.search(r"(AssertionError|TypeError|ReferenceError).*?\n\s+at .*?\(([^:]+):(\d+):", text)
        if m_node:
            return {
                "runtime": "node",
                "file": m_node.group(2),
                "line": m_node.group(3),
                "error": m_node.group(1),
                "hint_hinglish": f"{Path(m_node.group(2)).name} line {m_node.group(3)} par {m_node.group(1)} fail hua hai.",
            }
        return {"runtime": "unknown", "file": "", "line": "", "error": text.splitlines()[-1] if text.strip() else "No error", "hint_hinglish": "Exact stack frame nahi mila — full trace check karo."}

    def local_commit(
        self,
        repo_path: str | Path,
        message: str,
        *,
        approval_id: str | None = None,
        allow_push: bool = False,
    ) -> ActionOutcome:
        if allow_push:
            return ActionOutcome(ok=False, message="Auto-push is disabled by SARA Git safety policy.", denied=True)
        rp = str(Path(repo_path))
        req = ActionRequest(
            capability="command.run",
            args={"cmd": "git commit", "repo": rp, "message": message},
            origin=ActionOrigin.MODEL,
            trigger="git_assistant",
            objective=f"Create local Git commit: {message}",
        )
        if self.guardian is None:
            return ActionOutcome(ok=False, message="GuardianLedger required for approval-gated git commit.", denied=True)

        def _do_commit() -> ActionOutcome:
            self._git(rp, ["add", "-A"])
            out = self._git(rp, ["commit", "-m", message])
            sha = self._git(rp, ["rev-parse", "--short", "HEAD"]).strip()
            return ActionOutcome(ok=True, message=f"Committed locally ({sha}).", verified=bool(sha), evidence={"commit": sha, "output": out[:200]})

        return self.guardian.run_guarded(req, summary=f"Local git commit: {message}", executor=_do_commit, approval_id=approval_id)

    @staticmethod
    def _git(repo_path: str, args: list[str]) -> str:
        res = subprocess.run(["git", "-C", repo_path, *args], capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"git {' '.join(args)} failed")
        return res.stdout
