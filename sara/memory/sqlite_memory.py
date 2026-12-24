"""SARA v3.0 Persistent SQLite Memory (preferences, apps, folders, projects, workflows, context)."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MemoryItem:
    category: str  # preference | app | folder | project | workflow | context
    key: str
    value: str
    updated_at: float


class PersistentMemory:
    """Lightweight SQLite store for user-approved facts with search, update, and deletion."""

    VALID_CATEGORIES = ("preference", "app", "folder", "project", "workflow", "context")

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sara_memory (
                    category TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (category, key)
                )
                """
            )
            conn.commit()

    def remember(self, category: str, key: str, value: str) -> MemoryItem:
        cat = category.strip().lower()
        if cat not in self.VALID_CATEGORIES:
            raise ValueError(f"Unsupported memory category '{category}'. Allowed: {self.VALID_CATEGORIES}")
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sara_memory(category, key, value, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(category, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (cat, key.strip(), value.strip(), now),
            )
            conn.commit()
        return MemoryItem(cat, key.strip(), value.strip(), now)

    def recall(self, category: str, key: str) -> MemoryItem | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT category, key, value, updated_at FROM sara_memory WHERE category=? AND key=?",
                (category.strip().lower(), key.strip()),
            ).fetchone()
        return MemoryItem(*row) if row else None

    def search(self, query: str, category: str | None = None) -> list[MemoryItem]:
        q = f"%{query.strip().lower()}%"
        with self._connect() as conn:
            if category:
                rows = conn.execute(
                    "SELECT category, key, value, updated_at FROM sara_memory "
                    "WHERE category=? AND (LOWER(key) LIKE ? OR LOWER(value) LIKE ?) ORDER BY updated_at DESC",
                    (category.strip().lower(), q, q),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT category, key, value, updated_at FROM sara_memory "
                    "WHERE LOWER(key) LIKE ? OR LOWER(value) LIKE ? ORDER BY updated_at DESC",
                    (q, q),
                ).fetchall()
        return [MemoryItem(*r) for r in rows]

    def forget(self, category: str, key: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM sara_memory WHERE category=? AND key=?",
                (category.strip().lower(), key.strip()),
            )
            conn.commit()
            return cur.rowcount > 0

    def list_all(self, category: str | None = None) -> list[MemoryItem]:
        with self._connect() as conn:
            if category:
                rows = conn.execute(
                    "SELECT category, key, value, updated_at FROM sara_memory WHERE category=? ORDER BY updated_at DESC",
                    (category.strip().lower(),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT category, key, value, updated_at FROM sara_memory ORDER BY updated_at DESC"
                ).fetchall()
        return [MemoryItem(*r) for r in rows]
