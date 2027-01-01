"""SARA v7.0 Hybrid Semantic Local Memory (SQLite FTS5 + Lightweight Trigram Cosine) & Memory Inspector.

Runs locally on 8 GB RAM with zero heavy ML dependencies. Supports natural Hinglish/English
recall, explicit provenance (`confirmed` vs `assumed`), edit, delete, and JSON export.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MemoryRecord:
    id: int
    content: str
    category: str
    source: str
    status: str  # confirmed | assumed
    tags: str
    created_ms: int
    updated_ms: int
    score: float = 0.0


def _trigrams(text: str) -> Counter[str]:
    clean = re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", (text or "").lower()).strip()
    if not clean:
        return Counter()
    padded = f"  {clean}  "
    grams = Counter(padded[i : i + 3] for i in range(len(padded) - 2))
    # Also boost exact tokens for strong Hindi/English keyword recall
    for tok in clean.split():
        if len(tok) >= 2:
            grams[f"tok:{tok}"] += 3
    return grams


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b[k] for k, v in a.items() if k in b)
    if dot == 0:
        return 0.0
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


class SemanticMemoryEngine:
    """Hybrid FTS5 + trigram-cosine local memory engine with full Inspector CRUD & export."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sara_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    source TEXT NOT NULL DEFAULT 'owner',
                    status TEXT NOT NULL DEFAULT 'confirmed',
                    tags TEXT NOT NULL DEFAULT '',
                    created_ms INTEGER NOT NULL,
                    updated_ms INTEGER NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS sara_memories_fts USING fts5(
                    content, tags, category, content='sara_memories', content_rowid='id'
                );
                CREATE TRIGGER IF NOT EXISTS sara_mem_ai AFTER INSERT ON sara_memories BEGIN
                    INSERT INTO sara_memories_fts(rowid, content, tags, category)
                    VALUES (new.id, new.content, new.tags, new.category);
                END;
                CREATE TRIGGER IF NOT EXISTS sara_mem_ad AFTER DELETE ON sara_memories BEGIN
                    INSERT INTO sara_memories_fts(sara_memories_fts, rowid, content, tags, category)
                    VALUES ('delete', old.id, old.content, old.tags, old.category);
                END;
                CREATE TRIGGER IF NOT EXISTS sara_mem_au AFTER UPDATE ON sara_memories BEGIN
                    INSERT INTO sara_memories_fts(sara_memories_fts, rowid, content, tags, category)
                    VALUES ('delete', old.id, old.content, old.tags, old.category);
                    INSERT INTO sara_memories_fts(rowid, content, tags, category)
                    VALUES (new.id, new.content, new.tags, new.category);
                END;
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def remember(
        self,
        content: str,
        *,
        category: str = "general",
        source: str = "owner",
        confirmed: bool = True,
        tags: str = "",
    ) -> MemoryRecord:
        text = (content or "").strip()
        if not text:
            raise ValueError("Memory content cannot be empty.")
        now = int(time.time() * 1000)
        status = "confirmed" if confirmed else "assumed"
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO sara_memories(content, category, source, status, tags, created_ms, updated_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (text, category.strip().lower(), source.strip().lower(), status, tags.strip(), now, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM sara_memories WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_rec(row)

    def search(self, query: str, *, limit: int = 8) -> list[MemoryRecord]:
        q = (query or "").strip()
        if not q:
            return self.inspect(limit=limit)
        q_grams = _trigrams(q)
        fts_tokens = [t for t in re.findall(r"[a-zA-Z0-9\u0900-\u097f]{2,}", q)]
        fts_boost: dict[int, float] = {}
        with self._lock:
            if fts_tokens:
                fts_q = " OR ".join(f'"{t}"' for t in fts_tokens[:8])
                try:
                    for row in self._conn.execute(
                        "SELECT rowid FROM sara_memories_fts WHERE sara_memories_fts MATCH ? LIMIT 40",
                        (fts_q,),
                    ).fetchall():
                        fts_boost[int(row["rowid"])] = 0.28
                except sqlite3.OperationalError:
                    pass
            rows = self._conn.execute("SELECT * FROM sara_memories ORDER BY updated_ms DESC LIMIT 400").fetchall()

        scored: list[MemoryRecord] = []
        for r in rows:
            sim = _cosine(q_grams, _trigrams(f"{r['content']} {r['tags']} {r['category']}"))
            total = sim + fts_boost.get(int(r["id"]), 0.0)
            if total > 0.04:
                scored.append(self._row_to_rec(r, score=round(total, 4)))
        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[: max(1, int(limit))]

    def inspect(self, *, limit: int = 50) -> list[MemoryRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sara_memories ORDER BY updated_ms DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [self._row_to_rec(r) for r in rows]

    def edit(self, record_id: int, new_content: str, *, confirmed: bool | None = None) -> bool:
        text = (new_content or "").strip()
        if not text:
            raise ValueError("Updated content cannot be empty.")
        now = int(time.time() * 1000)
        with self._lock:
            if confirmed is None:
                cur = self._conn.execute(
                    "UPDATE sara_memories SET content = ?, updated_ms = ? WHERE id = ?",
                    (text, now, int(record_id)),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE sara_memories SET content = ?, status = ?, updated_ms = ? WHERE id = ?",
                    (text, "confirmed" if confirmed else "assumed", now, int(record_id)),
                )
            self._conn.commit()
            return cur.rowcount == 1

    def delete(self, record_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM sara_memories WHERE id = ?", (int(record_id),))
            self._conn.commit()
            return cur.rowcount == 1

    def export_json(self, output_path: str | Path | None = None) -> str:
        records = [
            {
                "id": r.id,
                "content": r.content,
                "category": r.category,
                "source": r.source,
                "status": r.status,
                "tags": r.tags,
                "created_ms": r.created_ms,
                "updated_ms": r.updated_ms,
            }
            for r in self.inspect(limit=5000)
        ]
        payload = json.dumps({"schema": "sara.memory.v1", "records": records}, indent=2, ensure_ascii=False)
        if output_path is not None:
            p = Path(output_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(payload, encoding="utf-8")
        return payload

    @staticmethod
    def _row_to_rec(row: sqlite3.Row, score: float = 0.0) -> MemoryRecord:
        return MemoryRecord(
            id=int(row["id"]),
            content=row["content"],
            category=row["category"],
            source=row["source"],
            status=row["status"],
            tags=row["tags"],
            created_ms=int(row["created_ms"]),
            updated_ms=int(row["updated_ms"]),
            score=score,
        )
