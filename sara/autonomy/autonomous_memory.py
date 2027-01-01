"""Structured Multi-Layer Autonomous Memory System for SARA v10.0 (Section 8).

Implements:
- Short-term working memory (session-scoped)
- Long-term persistent SQLite memory with categories:
  `preference`, `project`, `workflow`, `conversation_summary`, `task_result`, `tool_usage`
- Privacy consent gate before storing sensitive data
- Full user inspect, update, and delete controls
"""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

_SENSITIVE_HINT_RE = re.compile(
    r"(?i)\b(password|passcode|otp|pin|credit card|cvv|aadhaar|pan card|api[_ -]?key|secret|token|bank account)\b"
)


class AutonomousMemory:
    """Multi-layer memory manager with privacy consent and user edit/delete controls."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self.working_memory: Dict[str, Any] = {}
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS autonomous_memories (
                mem_id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                project TEXT NOT NULL DEFAULT '',
                sensitive INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL,
                UNIQUE(category, key, project)
            )
            """
        )
        self._conn.commit()

    def set_working(self, key: str, value: Any) -> None:
        self.working_memory[key] = value

    def get_working(self, key: str, default: Any = None) -> Any:
        return self.working_memory.get(key, default)

    def remember(
        self,
        *,
        category: str,
        key: str,
        value: str,
        project: str = "",
        consent_sensitive: bool = False,
    ) -> Dict[str, Any]:
        is_sensitive = bool(_SENSITIVE_HINT_RE.search(f"{key} {value}"))
        if is_sensitive and not consent_sensitive:
            return {
                "ok": False,
                "stored": False,
                "requires_consent": True,
                "reason": "Sensitive information detected; explicit user consent required before storing in memory.",
            }
        now = time.time()
        self._conn.execute(
            """
            INSERT INTO autonomous_memories (category, key, value, project, sensitive, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(category, key, project) DO UPDATE SET
                value=excluded.value,
                sensitive=excluded.sensitive,
                updated_at=excluded.updated_at
            """,
            (category.strip().lower(), key.strip(), str(value).strip(), project.strip(), int(is_sensitive), now),
        )
        self._conn.commit()
        return {"ok": True, "stored": True, "category": category, "key": key, "project": project}

    def retrieve(
        self,
        *,
        query: str = "",
        category: str = "",
        project: str = "",
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM autonomous_memories WHERE 1=1"
        params: List[Any] = []
        if category:
            sql += " AND category = ?"
            params.append(category.strip().lower())
        if project:
            sql += " AND project = ?"
            params.append(project.strip())
        if query:
            sql += " AND (key LIKE ? OR value LIKE ?)"
            q = f"%{query.strip()}%"
            params.extend([q, q])
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, limit))
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def update(self, mem_id: int, new_value: str) -> Dict[str, Any]:
        cur = self._conn.execute(
            "UPDATE autonomous_memories SET value = ?, updated_at = ? WHERE mem_id = ?",
            (str(new_value).strip(), time.time(), int(mem_id)),
        )
        self._conn.commit()
        return {"ok": cur.rowcount > 0, "updated": cur.rowcount}

    def delete(self, mem_id: int) -> Dict[str, Any]:
        cur = self._conn.execute("DELETE FROM autonomous_memories WHERE mem_id = ?", (int(mem_id),))
        self._conn.commit()
        return {"ok": cur.rowcount > 0, "deleted": cur.rowcount}

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
