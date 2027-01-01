"""SARA v8.0 Proactive Ambient Intelligence:
1. Clipboard & Download Smart Sense (opt-in, secret-safe)
2. Context-Switch Resume ("Where Was I?" SQLite state)
3. Smart Battery, Thermal & RAM Guardian
4. Local-First Meeting & Class Notes Engine (no external bots)
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


_SECRET_PATTERNS = (
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bsk-[0-9A-Za-z\-_]{16,}\b"),
    re.compile(r"\bghp_[0-9A-Za-z]{20,}\b"),
    re.compile(r"(?i)\b(password|passwd|secret_key|bearer)\s*[:=]\s*\S+"),
)


@dataclass(frozen=True)
class AmbientChip:
    kind: str  # code_error | pdf_summary | archive | none
    suggestion_hinglish: str
    action_id: str
    blocked_secret: bool = False


class ClipboardDownloadSense:
    """Opt-in clipboard and download classifier that never leaks secrets."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def inspect_clipboard(self, text: str) -> AmbientChip:
        if not self.enabled or not (text or "").strip():
            return AmbientChip("none", "", "")
        for pat in _SECRET_PATTERNS:
            if pat.search(text):
                return AmbientChip("none", "", "", blocked_secret=True)
        if re.search(r"(NullPointerException|Traceback \(most recent call last\)|TypeError:|SyntaxError:)", text):
            return AmbientChip("code_error", "Code error detect hua — simple Hinglish mein explain karu?", "explain_error")
        return AmbientChip("none", "", "")

    def inspect_download(self, file_path: str | Path) -> AmbientChip:
        if not self.enabled:
            return AmbientChip("none", "", "")
        p = Path(file_path)
        ext = p.suffix.lower()
        if ext in (".crdownload", ".part", ".tmp"):
            return AmbientChip("none", "", "")
        if ext == ".pdf":
            return AmbientChip("pdf_summary", f"'{p.name}' download hui — 5-bullet summary bana du?", "summarize_pdf")
        if ext in (".zip", ".tar", ".gz"):
            return AmbientChip("archive", f"Archive '{p.name}' mila — safe contents list karu?", "inspect_archive")
        return AmbientChip("none", "", "")


class ContextSwitchResume:
    """SQLite-backed 'Where Was I?' context tracker for instant work resumption."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sara_work_context (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app TEXT NOT NULL,
                active_file TEXT NOT NULL,
                line_num INTEGER NOT NULL DEFAULT 1,
                pending_error TEXT NOT NULL DEFAULT '',
                next_task TEXT NOT NULL DEFAULT '',
                saved_ms INTEGER NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def checkpoint(
        self,
        *,
        app: str,
        active_file: str,
        line_num: int = 1,
        pending_error: str = "",
        next_task: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO sara_work_context(app, active_file, line_num, pending_error, next_task, saved_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (app, active_file, int(line_num), pending_error, next_task, int(time.time() * 1000)),
            )
            self._conn.commit()

    def where_was_i(self) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM sara_work_context ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return {"found": False, "summary_hinglish": "Abhi koi saved work checkpoint nahi hai."}
        err_part = f" | Pending error: {row['pending_error']}" if row["pending_error"] else ""
        task_part = f" | Agla task: {row['next_task']}" if row["next_task"] else ""
        return {
            "found": True,
            "app": row["app"],
            "active_file": row["active_file"],
            "line_num": int(row["line_num"]),
            "pending_error": row["pending_error"],
            "next_task": row["next_task"],
            "summary_hinglish": f"Aap {row['app']} mein '{row['active_file']}' (line {row['line_num']}) par kaam kar rahe the{err_part}{task_part}.",
        }


class ResourceThermalGuardian:
    """Monitors RAM/battery/CPU headroom and trims UI animations without unapproved kills."""

    def evaluate(
        self,
        *,
        ram_used_pct: float,
        on_battery: bool = False,
        cpu_temp_c: float | None = None,
        heavy_processes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        high_ram = ram_used_pct >= 85.0
        hot = cpu_temp_c is not None and cpu_temp_c >= 82.0
        trim_animations = high_ram or on_battery or hot
        pause_bg = high_ram or hot
        mode = "eco_critical" if (high_ram or hot) else ("battery_saver" if on_battery else "balanced")
        candidates = sorted(
            (heavy_processes or []),
            key=lambda p: float(p.get("ram_mb", 0)),
            reverse=True,
        )[:5]
        return {
            "mode": mode,
            "trim_animations": trim_animations,
            "pause_background_tasks": pause_bg,
            "auto_killed_anything": False,  # Never kill user apps without explicit approval
            "heavy_process_suggestions": candidates,
        }


class LocalMeetingNotesEngine:
    """Converts local Whisper/live captions into structured Hindi/English/Hinglish study/meeting notes."""

    _ACTION_RE = re.compile(r"\b(todo|action|submit|complete|deadline|kal|parso|by friday|assign|homework|prepare)\b", re.I)
    _DEF_RE = re.compile(r"^([A-Za-z][A-Za-z0-9\s]{2,32})\s+(?:is|means|refers to|hota hai)\s+(.{8,})$", re.I)

    def summarize_captions(self, title: str, captions: list[str]) -> dict[str, Any]:
        bullets: list[str] = []
        actions: list[str] = []
        definitions: list[dict[str, str]] = []
        for raw in captions:
            line = (raw or "").strip()
            if len(line) < 6:
                continue
            bullets.append(line)
            if self._ACTION_RE.search(line):
                actions.append(line)
            m = self._DEF_RE.match(line)
            if m:
                definitions.append({"term": m.group(1).strip(), "definition": m.group(2).strip()})
        return {
            "title": title,
            "external_bot_joined": False,
            "bullet_count": len(bullets),
            "bullets": bullets[:12],
            "action_items": actions,
            "key_definitions": definitions,
        }
