"""SARA Daily Briefing, Exam/Project Task Planner & Focus Mode (Local SQLite).

Zero cloud dependency, zero unapproved spending, lightweight on 8 GB RAM laptops.
Supports Hindi, English, and Hinglish briefings plus automatic quiet mode during
focus sessions, screen recording, meetings, or gaming.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


QUIET_APP_KEYWORDS = frozenset({
    "obs", "obs64", "bandicam", "camtasia", "loom", "zoom", "teams", "ms-teams",
    "meet", "valorant", "cs2", "csgo", "gta5", "minecraft", "fortnite", "dota2",
    "eldenring", "cyberpunk2077", "steamwebhelper",
})


@dataclass(frozen=True)
class PlannerTask:
    id: int
    title: str
    category: str  # study | project | personal | work
    due_iso: str | None
    priority: int  # 1 (high) .. 3 (low)
    status: str  # open | done
    created_ms: int


@dataclass(frozen=True)
class FocusSession:
    active: bool
    label: str
    started_ms: int
    ends_ms: int
    remaining_minutes: int


@dataclass(frozen=True)
class DailyBriefing:
    headline: str
    summary_hinglish: str
    open_count: int
    high_priority: list[PlannerTask]
    upcoming: list[PlannerTask]
    focus: FocusSession


class DailyBriefingPlanner:
    """Local SQLite store for tasks, exam/project deadlines, daily briefings & focus sessions."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._focus_label: str = ""
        self._focus_started_ms: int = 0
        self._focus_ends_ms: int = 0
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sara_planner_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    due_iso TEXT,
                    priority INTEGER NOT NULL DEFAULT 2,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_ms INTEGER NOT NULL,
                    completed_ms INTEGER
                );
                CREATE TABLE IF NOT EXISTS sara_focus_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    label TEXT NOT NULL,
                    started_ms INTEGER NOT NULL,
                    planned_minutes INTEGER NOT NULL,
                    ended_ms INTEGER
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def add_task(
        self,
        title: str,
        *,
        category: str = "general",
        due_iso: str | None = None,
        priority: int = 2,
    ) -> PlannerTask:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Task title cannot be empty.")
        prio = max(1, min(3, int(priority)))
        now_ms = int(time.time() * 1000)
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO sara_planner_tasks(title, category, due_iso, priority, status, created_ms)
                VALUES (?, ?, ?, ?, 'open', ?)
                """,
                (clean_title, (category or "general").strip().lower(), due_iso, prio, now_ms),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM sara_planner_tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_task(row)

    def complete_task(self, task_id: int) -> bool:
        now_ms = int(time.time() * 1000)
        with self._lock:
            cur = self._conn.execute(
                "UPDATE sara_planner_tasks SET status = 'done', completed_ms = ? WHERE id = ? AND status = 'open'",
                (now_ms, int(task_id)),
            )
            self._conn.commit()
            return cur.rowcount == 1

    def list_tasks(self, *, include_done: bool = False, limit: int = 25) -> list[PlannerTask]:
        sql = "SELECT * FROM sara_planner_tasks"
        if not include_done:
            sql += " WHERE status = 'open'"
        sql += " ORDER BY priority ASC, COALESCE(due_iso, '9999-12-31') ASC, id ASC LIMIT ?"
        with self._lock:
            rows = self._conn.execute(sql, (max(1, int(limit)),)).fetchall()
        return [self._row_to_task(r) for r in rows]

    def start_focus(self, minutes: int = 25, label: str = "Deep Focus") -> FocusSession:
        mins = max(1, min(240, int(minutes)))
        now_ms = int(time.time() * 1000)
        ends_ms = now_ms + mins * 60_000
        clean_label = (label or "Deep Focus").strip()
        with self._lock:
            self._focus_label = clean_label
            self._focus_started_ms = now_ms
            self._focus_ends_ms = ends_ms
            self._conn.execute(
                "INSERT INTO sara_focus_log(label, started_ms, planned_minutes) VALUES (?, ?, ?)",
                (clean_label, now_ms, mins),
            )
            self._conn.commit()
        return self.focus_status()

    def end_focus(self) -> FocusSession:
        now_ms = int(time.time() * 1000)
        with self._lock:
            if self._focus_started_ms:
                self._conn.execute(
                    "UPDATE sara_focus_log SET ended_ms = ? WHERE started_ms = ? AND ended_ms IS NULL",
                    (now_ms, self._focus_started_ms),
                )
                self._conn.commit()
            self._focus_label = ""
            self._focus_started_ms = 0
            self._focus_ends_ms = 0
        return self.focus_status()

    def focus_status(self) -> FocusSession:
        now_ms = int(time.time() * 1000)
        if self._focus_ends_ms > now_ms:
            rem = max(1, int((self._focus_ends_ms - now_ms + 59_999) // 60_000))
            return FocusSession(True, self._focus_label, self._focus_started_ms, self._focus_ends_ms, rem)
        return FocusSession(False, "", 0, 0, 0)

    def should_stay_quiet(self, foreground_process: str = "") -> tuple[bool, str]:
        """Return (quiet, reason) if Focus Mode, recording, meeting, or gaming is active."""
        fs = self.focus_status()
        if fs.active:
            return True, f"Focus Mode active ({fs.label}, {fs.remaining_minutes}m left)"
        proc = (foreground_process or "").strip().lower()
        for kw in QUIET_APP_KEYWORDS:
            if kw in proc:
                return True, f"Quiet mode auto-enabled for foreground app '{foreground_process}'"
        return False, "Active"

    def build_briefing(self, *, now: datetime | None = None) -> DailyBriefing:
        open_tasks = self.list_tasks(include_done=False, limit=15)
        high = [t for t in open_tasks if t.priority == 1][:5]
        focus = self.focus_status()
        if not open_tasks:
            headline = "Aaj koi pending task nahi hai."
            summary = "Schedule clear hai — naya study ya project task add karne ke liye bas bolo."
        else:
            top = open_tasks[0]
            headline = f"{len(open_tasks)} open tasks — top priority: {top.title}"
            due_part = f" (due {top.due_iso})" if top.due_iso else ""
            summary = (
                f"Aaj kul {len(open_tasks)} pending tasks hain. "
                f"Sabse pehle '{top.title}'{due_part} complete karna best rahega."
            )
        return DailyBriefing(
            headline=headline,
            summary_hinglish=summary,
            open_count=len(open_tasks),
            high_priority=high,
            upcoming=open_tasks[:6],
            focus=focus,
        )

    def to_dict(self) -> dict[str, Any]:
        b = self.build_briefing()
        return {
            "headline": b.headline,
            "summary_hinglish": b.summary_hinglish,
            "open_count": b.open_count,
            "focus": {
                "active": b.focus.active,
                "label": b.focus.label,
                "remaining_minutes": b.focus.remaining_minutes,
            },
            "tasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "category": t.category,
                    "due_iso": t.due_iso,
                    "priority": t.priority,
                    "status": t.status,
                }
                for t in b.upcoming
            ],
        }

    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> PlannerTask:
        return PlannerTask(
            id=int(row["id"]),
            title=row["title"],
            category=row["category"],
            due_iso=row["due_iso"],
            priority=int(row["priority"]),
            status=row["status"],
            created_ms=int(row["created_ms"]),
        )
