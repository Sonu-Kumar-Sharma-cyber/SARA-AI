"""SQLite persistent workflow & task state ledger supporting crash recovery without re-running completed destructive steps."""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class StepRecord:
    step_index: int
    name: str
    status: str = "PENDING"  # PENDING | RUNNING | COMPLETED | FAILED | SKIPPED | CANCELLED
    destructive: bool = False
    retries: int = 0
    result_message: str = ""
    verified: bool = False


@dataclass
class TaskRecord:
    task_id: str
    instruction: str
    status: str = "QUEUED"  # QUEUED | RUNNING | PAUSED | COMPLETED | FAILED | CANCELLED
    current_step: int = 0
    current_app: str = ""
    steps: list[StepRecord] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    updated_at: float = field(default_factory=time.time)


class TaskStateStore:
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
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    instruction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_step INTEGER NOT NULL,
                    current_app TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    outputs_json TEXT NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def save(self, task: TaskRecord) -> None:
        task.updated_at = time.time()
        steps_payload = [
            {
                "step_index": s.step_index,
                "name": s.name,
                "status": s.status,
                "destructive": s.destructive,
                "retries": s.retries,
                "result_message": s.result_message,
                "verified": s.verified,
            }
            for s in task.steps
        ]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tasks
                (task_id, instruction, status, current_step, current_app, steps_json, outputs_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.task_id,
                    task.instruction,
                    task.status,
                    task.current_step,
                    task.current_app,
                    json.dumps(steps_payload),
                    json.dumps(task.outputs),
                    task.updated_at,
                ),
            )
            conn.commit()

    def load(self, task_id: str) -> TaskRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT task_id, instruction, status, current_step, current_app, steps_json, outputs_json, updated_at FROM tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        if not row:
            return None
        steps = [StepRecord(**s) for s in json.loads(row[5])]
        return TaskRecord(
            task_id=row[0],
            instruction=row[1],
            status=row[2],
            current_step=row[3],
            current_app=row[4],
            steps=steps,
            outputs=json.loads(row[6]),
            updated_at=row[7],
        )

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT task_id, instruction, status, current_step, updated_at FROM tasks ORDER BY updated_at DESC").fetchall()
        return [{"task_id": r[0], "instruction": r[1], "status": r[2], "current_step": r[3], "updated_at": r[4]} for r in rows]
