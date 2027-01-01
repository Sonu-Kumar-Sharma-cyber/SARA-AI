"""SARA v8.0 Personal Knowledge Graph & Memory Contradiction/Hygiene Engine (Local SQLite)."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class PersonalKnowledgeGraph:
    """Connected entity-relation graph + contradiction-aware preference hygiene."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sara_kg_nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                name TEXT NOT NULL,
                meta TEXT NOT NULL DEFAULT '',
                created_ms INTEGER NOT NULL,
                UNIQUE(kind, name)
            );
            CREATE TABLE IF NOT EXISTS sara_kg_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                src_id INTEGER NOT NULL,
                rel TEXT NOT NULL,
                dst_id INTEGER NOT NULL,
                created_ms INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sara_kg_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fact_key TEXT NOT NULL,
                fact_value TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                superseded_by INTEGER,
                updated_ms INTEGER NOT NULL
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def upsert_node(self, kind: str, name: str, meta: str = "") -> int:
        now = int(time.time() * 1000)
        k, n = kind.strip().lower(), name.strip()
        with self._lock:
            self._conn.execute(
                "INSERT INTO sara_kg_nodes(kind, name, meta, created_ms) VALUES (?, ?, ?, ?) ON CONFLICT(kind, name) DO UPDATE SET meta = excluded.meta",
                (k, n, meta, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT id FROM sara_kg_nodes WHERE kind = ? AND name = ?", (k, n)).fetchone()
            return int(row["id"])

    def link(self, src_kind: str, src_name: str, rel: str, dst_kind: str, dst_name: str) -> None:
        s_id = self.upsert_node(src_kind, src_name)
        d_id = self.upsert_node(dst_kind, dst_name)
        with self._lock:
            self._conn.execute(
                "INSERT INTO sara_kg_edges(src_id, rel, dst_id, created_ms) VALUES (?, ?, ?, ?)",
                (s_id, rel.strip().lower(), d_id, int(time.time() * 1000)),
            )
            self._conn.commit()

    def neighbors(self, kind: str, name: str) -> list[dict[str, str]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT e.rel, d.kind AS dst_kind, d.name AS dst_name
                FROM sara_kg_nodes s
                JOIN sara_kg_edges e ON e.src_id = s.id
                JOIN sara_kg_nodes d ON d.id = e.dst_id
                WHERE s.kind = ? AND s.name = ?
                """,
                (kind.strip().lower(), name.strip()),
            ).fetchall()
        return [{"rel": r["rel"], "kind": r["dst_kind"], "name": r["dst_name"]} for r in rows]

    def set_fact_with_hygiene(self, fact_key: str, fact_value: str) -> dict[str, Any]:
        """Store a preference/fact and automatically archive contradicting older values."""
        k = fact_key.strip().lower()
        v = fact_value.strip()
        now = int(time.time() * 1000)
        with self._lock:
            prev = self._conn.execute(
                "SELECT id, fact_value FROM sara_kg_facts WHERE fact_key = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                (k,),
            ).fetchone()
            cur = self._conn.execute(
                "INSERT INTO sara_kg_facts(fact_key, fact_value, status, updated_ms) VALUES (?, ?, 'active', ?)",
                (k, v, now),
            )
            new_id = int(cur.lastrowid)
            archived_prev = False
            if prev and prev["fact_value"] != v:
                self._conn.execute(
                    "UPDATE sara_kg_facts SET status = 'archived', superseded_by = ? WHERE id = ?",
                    (new_id, int(prev["id"])),
                )
                archived_prev = True
            self._conn.commit()
            return {"id": new_id, "key": k, "value": v, "archived_contradiction": archived_prev}

    def get_active_fact(self, fact_key: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT fact_value FROM sara_kg_facts WHERE fact_key = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                (fact_key.strip().lower(),),
            ).fetchone()
        return row["fact_value"] if row else None
