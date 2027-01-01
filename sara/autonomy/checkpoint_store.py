"""Persistent SQLite Task Checkpoint Store for SARA v10.0 (Section 16).

Saves structured task state (objective, task_id, mode, status, completed steps,
remaining steps, modified files, decisions, pending approvals, verification
results, and environment fingerprint) so SARA can cleanly resume long tasks
after a restart without duplicating completed steps or auto-restarting
dangerous/externally consequential actions.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


class TaskCheckpointStore:
    """SQLite-backed checkpoint store for crash-safe task resumption."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS task_checkpoints (
                task_id TEXT PRIMARY KEY,
                objective TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                completed_steps_json TEXT NOT NULL,
                remaining_steps_json TEXT NOT NULL,
                files_modified_json TEXT NOT NULL,
                decisions_json TEXT NOT NULL,
                pending_approval_json TEXT,
                verification_json TEXT NOT NULL,
                errors_json TEXT NOT NULL,
                recovery_attempts INTEGER NOT NULL DEFAULT 0,
                env_fingerprint TEXT NOT NULL DEFAULT '',
                updated_at REAL NOT NULL
            )
            """
        )
        self._conn.commit()

    def save(self, checkpoint: Dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO task_checkpoints (
                task_id, objective, mode, status,
                completed_steps_json, remaining_steps_json,
                files_modified_json, decisions_json,
                pending_approval_json, verification_json,
                errors_json, recovery_attempts, env_fingerprint, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id) DO UPDATE SET
                objective=excluded.objective,
                mode=excluded.mode,
                status=excluded.status,
                completed_steps_json=excluded.completed_steps_json,
                remaining_steps_json=excluded.remaining_steps_json,
                files_modified_json=excluded.files_modified_json,
                decisions_json=excluded.decisions_json,
                pending_approval_json=excluded.pending_approval_json,
                verification_json=excluded.verification_json,
                errors_json=excluded.errors_json,
                recovery_attempts=excluded.recovery_attempts,
                env_fingerprint=excluded.env_fingerprint,
                updated_at=excluded.updated_at
            """,
            (
                str(checkpoint["task_id"]),
                str(checkpoint["objective"]),
                str(checkpoint.get("mode", "autonomous")),
                str(checkpoint.get("status", "IDLE")),
                json.dumps(checkpoint.get("completed_steps", []), ensure_ascii=False),
                json.dumps(checkpoint.get("remaining_steps", []), ensure_ascii=False),
                json.dumps(checkpoint.get("files_modified", []), ensure_ascii=False),
                json.dumps(checkpoint.get("decisions", []), ensure_ascii=False),
                json.dumps(checkpoint.get("pending_approval"), ensure_ascii=False)
                if checkpoint.get("pending_approval") is not None
                else None,
                json.dumps(checkpoint.get("verification", {}), ensure_ascii=False),
                json.dumps(checkpoint.get("errors", []), ensure_ascii=False),
                int(checkpoint.get("recovery_attempts", 0)),
                str(checkpoint.get("env_fingerprint", "")),
                time.time(),
            ),
        )
        self._conn.commit()

    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "task_id": row["task_id"],
            "objective": row["objective"],
            "mode": row["mode"],
            "status": row["status"],
            "completed_steps": json.loads(row["completed_steps_json"]),
            "remaining_steps": json.loads(row["remaining_steps_json"]),
            "files_modified": json.loads(row["files_modified_json"]),
            "decisions": json.loads(row["decisions_json"]),
            "pending_approval": json.loads(row["pending_approval_json"])
            if row["pending_approval_json"]
            else None,
            "verification": json.loads(row["verification_json"]),
            "errors": json.loads(row["errors_json"]),
            "recovery_attempts": row["recovery_attempts"],
            "env_fingerprint": row["env_fingerprint"],
            "updated_at": row["updated_at"],
        }

    def load(self, task_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            "SELECT * FROM task_checkpoints WHERE task_id = ?", (task_id,)
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM task_checkpoints ORDER BY updated_at DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def list_unfinished(self) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT * FROM task_checkpoints
            WHERE status NOT IN ('COMPLETED', 'CANCELLED')
            ORDER BY updated_at DESC
            """
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
