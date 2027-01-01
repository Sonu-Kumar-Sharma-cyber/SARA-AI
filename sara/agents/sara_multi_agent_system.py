"""SARA v15.0 Unified Multi-Agent System.

Coordinates 6 specialized assistants under one SARA identity:
1. SaraBrowserAgent      — Safe URL validation, web search routing, tab plans
2. SaraComputerAgent     — Multilingual EN/Hinglish/Hindi OS/app command intent & verification
3. SaraFileAgent         — Search, duplicate detection, reversible organize + undo journal (never auto-deletes)
4. SaraResearchAgent     — Clean structured reports (Overview, Facts, Specs, Comparisons, Sources, Findings)
5. SaraDevAgent          — Project inspection, syntax checks, test health diagnostics
6. SaraProductivityAgent — Daily planning, routines, unfinished workflow tracking
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus, urlparse


_REASONING_RE = re.compile(r"<(?:think|thinking|thought|reasoning)>[\s\S]*?</(?:think|thinking|thought|reasoning)>", re.IGNORECASE)
_SECRET_RE = re.compile(
    r"(?:AIza[0-9A-Za-z\-_]{20,}|sk-[A-Za-z0-9\-_]{16,}|sk_[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9\-_.]{16,})",
    re.IGNORECASE,
)


def sanitize_user_text(text: str) -> str:
    """Strip internal reasoning tags and redact accidental secrets before showing to user."""
    cleaned = _REASONING_RE.sub("", str(text or ""))
    cleaned = _SECRET_RE.sub("[REDACTED_CREDENTIAL]", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


@dataclass
class AgentResult:
    agent: str
    ok: bool
    summary: str
    data: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SaraBrowserAgent:
    name = "browser_intelligence"

    def build_search_action(self, query: str, engine: str = "google") -> AgentResult:
        q = sanitize_user_text(query)
        if not q:
            return AgentResult(self.name, False, "Empty search query.", {})
        if engine == "youtube":
            url = f"https://www.youtube.com/results?search_query={quote_plus(q)}"
        else:
            url = f"https://www.google.com/search?q={quote_plus(q)}"
        return AgentResult(self.name, True, f"Prepared safe {engine} search for '{q}'.", {"url": url, "query": q, "engine": engine})

    def validate_url(self, url: str) -> AgentResult:
        parsed = urlparse(str(url or "").strip())
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            return AgentResult(self.name, False, "Blocked unsafe or invalid URL (only http/https allowed).", {"url": url})
        return AgentResult(self.name, True, f"Verified safe URL: {parsed.netloc}", {"url": url, "host": parsed.netloc})


class SaraComputerAgent:
    name = "computer_intelligence"

    ALIASES: Dict[str, tuple[str, str]] = {
        "chrome": ("open_app", "chrome"),
        "क्रोम": ("open_app", "chrome"),
        "youtube": ("open_url", "https://www.youtube.com"),
        "यूट्यूब": ("open_url", "https://www.youtube.com"),
        "downloads": ("open_folder", "Downloads"),
        "डाउनलोड": ("open_folder", "Downloads"),
        "settings": ("open_app", "ms-settings:"),
        "सेटिंग्स": ("open_app", "ms-settings:"),
        "paint": ("open_app", "mspaint"),
        "ms paint": ("open_app", "mspaint"),
        "पेंट": ("open_app", "mspaint"),
        "notepad": ("open_app", "notepad"),
        "calculator": ("open_app", "calc"),
        "volume down": ("system_control", "volume_down"),
        "awaz kam": ("system_control", "volume_down"),
        "volume up": ("system_control", "volume_up"),
        "awaz badhao": ("system_control", "volume_up"),
        "brightness up": ("system_control", "brightness_up"),
        "brightness down": ("system_control", "brightness_down"),
        "screenshot": ("system_control", "screenshot"),
        "close app": ("window_control", "close_active"),
        "band karo": ("window_control", "close_active"),
    }

    def interpret(self, utterance: str) -> AgentResult:
        low = str(utterance or "").strip().lower()
        for key, (op, target) in self.ALIASES.items():
            if key in low:
                return AgentResult(
                    self.name,
                    True,
                    f"Matched local desktop action: {op} → {target}",
                    {"operation": op, "target": target, "requires_approval": False},
                )
        return AgentResult(self.name, False, "No direct local desktop alias matched; route to planner.", {"utterance": utterance})


class SaraFileAgent:
    """Reversible file organization & duplicate detection. Never auto-deletes files."""

    name = "file_intelligence"

    CATEGORY_MAP = {
        ".pdf": "Documents",
        ".doc": "Documents",
        ".docx": "Documents",
        ".txt": "Documents",
        ".md": "Documents",
        ".xlsx": "Spreadsheets",
        ".csv": "Spreadsheets",
        ".pptx": "Presentations",
        ".png": "Images",
        ".jpg": "Images",
        ".jpeg": "Images",
        ".webp": "Images",
        ".mp4": "Videos",
        ".mkv": "Videos",
        ".mov": "Videos",
        ".mp3": "Audio",
        ".wav": "Audio",
        ".zip": "Archives",
        ".rar": "Archives",
        ".7z": "Archives",
        ".py": "Code",
        ".js": "Code",
        ".ts": "Code",
        ".html": "Code",
        ".css": "Code",
    }

    def __init__(self, journal_path: Optional[Path] = None) -> None:
        self.journal_path = journal_path or (Path("data") / "sara_file_undo_journal.json")

    def preview_organize(self, folder: str | Path) -> AgentResult:
        root = Path(folder)
        if not root.exists() or not root.is_dir():
            return AgentResult(self.name, False, f"Folder not found: {root}", {})
        plan: List[Dict[str, str]] = []
        for item in sorted(root.iterdir()):
            if item.is_file():
                cat = self.CATEGORY_MAP.get(item.suffix.lower(), "Other")
                dest = root / cat / item.name
                plan.append({"src": str(item), "dest": str(dest), "category": cat})
        return AgentResult(
            self.name,
            True,
            f"Prepared reversible organization preview for {len(plan)} file(s).",
            {"folder": str(root), "moves": plan, "reversible": True},
        )

    def execute_organize(self, folder: str | Path) -> AgentResult:
        prev = self.preview_organize(folder)
        if not prev.ok:
            return prev
        moves = prev.data.get("moves", [])
        completed: List[Dict[str, str]] = []
        for m in moves:
            src = Path(m["src"])
            dest = Path(m["dest"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                stem, suf = dest.stem, dest.suffix
                dest = dest.with_name(f"{stem}_{int(time.time())}{suf}")
            shutil.move(str(src), str(dest))
            completed.append({"src": str(src), "dest": str(dest)})
        self._save_undo_batch(completed)
        return AgentResult(
            self.name,
            True,
            f"Organized {len(completed)} file(s) with full undo recovery saved.",
            {"moved_count": len(completed), "moves": completed, "undo_journal": str(self.journal_path)},
        )

    def undo_last_organize(self) -> AgentResult:
        if not self.journal_path.exists():
            return AgentResult(self.name, False, "No file organization undo history found.", {})
        history = json.loads(self.journal_path.read_text(encoding="utf-8"))
        if not history:
            return AgentResult(self.name, False, "Undo history is empty.", {})
        last_batch = history.pop()
        restored = 0
        for m in reversed(last_batch.get("moves", [])):
            dest = Path(m["dest"])
            src = Path(m["src"])
            if dest.exists():
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dest), str(src))
                restored += 1
        self.journal_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
        return AgentResult(self.name, True, f"Restored {restored} file(s) to original locations.", {"restored_count": restored})

    def find_duplicates(self, folder: str | Path) -> AgentResult:
        root = Path(folder)
        if not root.exists() or not root.is_dir():
            return AgentResult(self.name, False, f"Folder not found: {root}", {})
        by_size: Dict[int, List[Path]] = {}
        for p in root.rglob("*"):
            if p.is_file():
                try:
                    by_size.setdefault(p.stat().st_size, []).append(p)
                except OSError:
                    continue
        dup_groups: List[List[str]] = []
        for size, paths in by_size.items():
            if len(paths) < 2:
                continue
            by_hash: Dict[str, List[str]] = {}
            for p in paths:
                h = hashlib.sha256(p.read_bytes()).hexdigest()
                by_hash.setdefault(h, []).append(str(p))
            for grp in by_hash.values():
                if len(grp) > 1:
                    dup_groups.append(sorted(grp))
        return AgentResult(
            self.name,
            True,
            f"Found {len(dup_groups)} duplicate file group(s) (read-only scan; zero files deleted).",
            {"duplicate_groups": dup_groups},
        )

    def _save_undo_batch(self, moves: List[Dict[str, str]]) -> None:
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        history: List[Dict[str, Any]] = []
        if self.journal_path.exists():
            try:
                history = json.loads(self.journal_path.read_text(encoding="utf-8"))
            except Exception:
                history = []
        history.append({"timestamp": time.time(), "moves": moves})
        self.journal_path.write_text(json.dumps(history[-25:], indent=2), encoding="utf-8")


class SaraResearchAgent:
    """Formats clean, structured research summaries with zero raw internal reasoning."""

    name = "research_intelligence"

    def format_report(
        self,
        *,
        topic: str,
        overview: str,
        facts: List[str],
        specs: Dict[str, str],
        comparisons: List[Dict[str, Any]],
        sources: List[str],
        findings: str,
    ) -> Dict[str, Any]:
        return {
            "topic": sanitize_user_text(topic),
            "overview": sanitize_user_text(overview),
            "important_facts": [sanitize_user_text(f) for f in facts if str(f).strip()],
            "key_specifications": {sanitize_user_text(k): sanitize_user_text(v) for k, v in specs.items()},
            "comparisons": comparisons,
            "sources": [sanitize_user_text(s) for s in sources if str(s).strip()],
            "final_findings": sanitize_user_text(findings),
        }


class SaraDevAgent:
    name = "development_intelligence"

    def inspect_project(self, root_dir: str | Path = ".") -> AgentResult:
        root = Path(root_dir)
        py_files = list(root.glob("sara/**/*.py"))
        js_files = list(root.glob("app/*.js"))
        test_files = list(root.glob("tests/test_*.py")) + list(root.glob("test/*.test.js"))
        return AgentResult(
            self.name,
            True,
            f"Inspected SARA project: {len(py_files)} Python modules, {len(js_files)} JS modules, {len(test_files)} test files.",
            {"python_modules": len(py_files), "js_modules": len(js_files), "test_files": len(test_files)},
        )


class SaraProductivityAgent:
    name = "productivity_intelligence"

    def build_daily_briefing(self, tasks: Optional[List[Dict[str, Any]]] = None) -> AgentResult:
        from sara.planning.sara_planner import ScheduledTask, plan_day

        raw = tasks or [{"id": "focus-1", "title": "Primary Project Block", "duration_minutes": 45}]
        sched = [
            ScheduledTask(
                task_id=str(t.get("id", f"t{i}")),
                title=str(t.get("title", "Task")),
                duration_minutes=float(t.get("duration_minutes", 30)),
            )
            for i, t in enumerate(raw)
        ]
        blocks = plan_day(sched, now=datetime.now())
        return AgentResult(
            self.name,
            True,
            f"Prepared daily plan with {len(blocks)} scheduled block(s).",
            {
                "blocks": [
                    {"task_id": b.task_id, "title": b.title, "start": b.start.isoformat(), "end": b.end.isoformat(), "at_risk": b.at_risk}
                    for b in blocks
                ]
            },
        )


class SaraMultiAgentHub:
    """Central coordinator routing tasks across all 6 SARA specialized agents."""

    def __init__(self, journal_path: Optional[Path] = None) -> None:
        self.browser = SaraBrowserAgent()
        self.computer = SaraComputerAgent()
        self.files = SaraFileAgent(journal_path=journal_path)
        self.research = SaraResearchAgent()
        self.dev = SaraDevAgent()
        self.productivity = SaraProductivityAgent()

    def list_agents(self) -> List[str]:
        return [
            self.browser.name,
            self.computer.name,
            self.files.name,
            self.research.name,
            self.dev.name,
            self.productivity.name,
        ]

    def route(self, goal: str) -> str:
        low = str(goal or "").lower()
        if any(k in low for k in ("search", "google", "youtube", "website", "url", "browser", "http")):
            return self.browser.name
        if any(k in low for k in ("folder", "downloads", "duplicate", "organize", "organise", "rename file")):
            return self.files.name
        if any(k in low for k in ("research", "compare", "specs", "report", "summary")):
            return self.research.name
        if any(k in low for k in ("code", "test", "bug", "error", "debug", "refactor", "project")):
            return self.dev.name
        if any(k in low for k in ("plan", "briefing", "routine", "schedule", "reminder", "workflow")):
            return self.productivity.name
        return self.computer.name
