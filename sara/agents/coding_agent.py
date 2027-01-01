"""SARA v3.0 Autonomous Coding Agent (inspect, edit, run tests, inspect errors, verify)."""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ProjectSnapshot:
    root: str
    files: list[str]
    languages: list[str]


@dataclass
class TestRunResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str
    command: list[str] = field(default_factory=list)


class CodingAgent:
    """Inspects workspaces, applies verified file edits, and runs real compiler/test checks."""

    LANG_BY_EXT = {
        ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
        ".html": "HTML", ".css": "CSS", ".java": "Java", ".c": "C", ".cpp": "C++",
        ".cs": "C#", ".sql": "SQL", ".rs": "Rust", ".go": "Go",
    }

    def __init__(self, workspace_root: Path | str) -> None:
        self.root = Path(workspace_root).resolve()

    def _safe_path(self, rel_path: str) -> Path:
        target = (self.root / rel_path).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError(f"Path escape blocked: {rel_path}")
        return target

    def inspect_project(self, max_files: int = 200) -> ProjectSnapshot:
        files: list[str] = []
        langs: set[str] = set()
        for p in sorted(self.root.rglob("*")):
            if not p.is_file():
                continue
            if any(part in (".git", "node_modules", "__pycache__", ".venv", "venv") for part in p.parts):
                continue
            rel = str(p.relative_to(self.root))
            files.append(rel)
            if p.suffix.lower() in self.LANG_BY_EXT:
                langs.add(self.LANG_BY_EXT[p.suffix.lower()])
            if len(files) >= max_files:
                break
        return ProjectSnapshot(str(self.root), files, sorted(langs))

    def write_file(self, rel_path: str, content: str) -> Path:
        target = self._safe_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def patch_file(self, rel_path: str, old_text: str, new_text: str) -> bool:
        target = self._safe_path(rel_path)
        src = target.read_text(encoding="utf-8")
        if old_text not in src:
            return False
        target.write_text(src.replace(old_text, new_text, 1), encoding="utf-8")
        return True

    def run_tests(self, command: list[str] | None = None, timeout_s: float = 45.0) -> TestRunResult:
        cmd = command or [sys.executable, "-m", "unittest", "discover", "-v"]
        proc = subprocess.run(cmd, cwd=str(self.root), capture_output=True, text=True, timeout=timeout_s)
        return TestRunResult(
            ok=proc.returncode == 0,
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            command=cmd,
        )
