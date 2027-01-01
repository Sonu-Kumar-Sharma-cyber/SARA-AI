"""SARA v8.0 Instant Local File Indexer (Everything-Style SQLite FTS5, Approved Folders Only)."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class IndexedFile:
    path: str
    name: str
    ext: str
    size_bytes: int
    mtime_s: float


class InstantFileIndexer:
    """Sub-20ms local SQLite FTS5 file finder strictly scoped to owner-approved folders."""

    SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"})

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sara_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                ext TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                mtime_s REAL NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS sara_files_fts USING fts5(
                name, path, ext, content='sara_files', content_rowid='id'
            );
            CREATE TRIGGER IF NOT EXISTS sara_files_ai AFTER INSERT ON sara_files BEGIN
                INSERT INTO sara_files_fts(rowid, name, path, ext) VALUES (new.id, new.name, new.path, new.ext);
            END;
            CREATE TRIGGER IF NOT EXISTS sara_files_ad AFTER DELETE ON sara_files BEGIN
                INSERT INTO sara_files_fts(sara_files_fts, rowid, name, path, ext) VALUES ('delete', old.id, old.name, old.path, old.ext);
            END;
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def index_folders(self, approved_folders: list[str | Path], *, max_files: int = 10_000) -> int:
        count = 0
        with self._lock:
            self._conn.execute("DELETE FROM sara_files")
            for folder in approved_folders:
                root = Path(folder)
                if not root.exists():
                    continue
                for dirpath, dirnames, filenames in os.walk(root):
                    dirnames[:] = [d for d in dirnames if d not in self.SKIP_DIRS]
                    for fn in filenames:
                        full = Path(dirpath) / fn
                        try:
                            st = full.stat()
                        except OSError:
                            continue
                        self._conn.execute(
                            "INSERT OR REPLACE INTO sara_files(path, name, ext, size_bytes, mtime_s) VALUES (?, ?, ?, ?, ?)",
                            (str(full), fn, full.suffix.lower().lstrip("."), st.st_size, st.st_mtime),
                        )
                        count += 1
                        if count >= max_files:
                            self._conn.commit()
                            return count
            self._conn.commit()
        return count

    def search(self, query: str, *, ext: str | None = None, limit: int = 10) -> tuple[list[IndexedFile], float]:
        t0 = time.perf_counter()
        tokens = [t for t in (query or "").replace(".", " ").split() if len(t) >= 2]
        with self._lock:
            if tokens:
                fts_q = " OR ".join(f'"{t}"*' for t in tokens[:6])
                sql = """
                    SELECT f.* FROM sara_files f
                    JOIN sara_files_fts fts ON f.id = fts.rowid
                    WHERE sara_files_fts MATCH ?
                """
                params: list[object] = [fts_q]
                if ext:
                    sql += " AND f.ext = ?"
                    params.append(ext.lower().lstrip("."))
                sql += " ORDER BY f.mtime_s DESC LIMIT ?"
                params.append(max(1, int(limit)))
                rows = self._conn.execute(sql, params).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM sara_files ORDER BY mtime_s DESC LIMIT ?", (limit,)).fetchall()
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        results = [
            IndexedFile(r["path"], r["name"], r["ext"], int(r["size_bytes"]), float(r["mtime_s"]))
            for r in rows
        ]
        return results, elapsed_ms
