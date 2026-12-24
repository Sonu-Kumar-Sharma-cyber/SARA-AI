"""Plan -> Execute -> Verify autonomous workflow engine with retries, recovery, and resume."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Callable

from executor.cancellation import CancellationController
from ui.hud import HudManager, HudState
from .task_state import StepRecord, TaskRecord, TaskStateStore


@dataclass
class WorkflowStep:
    name: str
    action: Callable[[], tuple[bool, str]]
    verify: Callable[[], bool] | None = None
    recover: Callable[[int, str], bool] | None = None
    destructive: bool = False
    max_retries: int = 2
    app_name: str = ""


@dataclass
class WorkflowResult:
    task_id: str
    ok: bool
    status: str
    completed_steps: int
    total_steps: int
    failed_step: str | None = None
    messages: list[str] = field(default_factory=list)


class WorkflowEngine:
    def __init__(
        self,
        store: TaskStateStore,
        cancellation: CancellationController | None = None,
        hud: HudManager | None = None,
    ) -> None:
        self.store = store
        self.cancellation = cancellation or CancellationController()
        self.hud = hud

    def run_workflow(
        self,
        instruction: str,
        steps: list[WorkflowStep],
        task_id: str | None = None,
    ) -> WorkflowResult:
        tid = task_id or f"task-{uuid.uuid4().hex[:8]}"
        existing = self.store.load(tid)

        if existing and len(existing.steps) == len(steps):
            task = existing
            task.status = "RUNNING"
        else:
            task = TaskRecord(
                task_id=tid,
                instruction=instruction,
                status="RUNNING",
                steps=[StepRecord(i, s.name, destructive=s.destructive) for i, s in enumerate(steps)],
            )
        self.store.save(task)

        messages: list[str] = []
        total = len(steps)

        for idx, step in enumerate(steps):
            rec = task.steps[idx]
            # Resume guard: NEVER repeat an already-completed step (especially destructive ones)
            if rec.status == "COMPLETED":
                messages.append(f"Skipped already-completed step {idx + 1}: {step.name}")
                continue

            if not self.cancellation.wait_if_paused():
                rec.status = "CANCELLED"
                task.status = "CANCELLED"
                self.store.save(task)
                if self.hud:
                    self.hud.set_state(HudState.PAUSED, f"Cancelled at step {idx + 1}/{total}")
                return WorkflowResult(tid, False, "CANCELLED", sum(1 for s in task.steps if s.status == "COMPLETED"), total, step.name, messages)

            task.current_step = idx
            task.current_app = step.app_name
            rec.status = "RUNNING"
            self.store.save(task)
            if self.hud:
                self.hud.set_state(HudState.EXECUTING, f"Step {idx + 1}/{total}: {step.name}", progress=idx / max(1, total))

            succeeded = False
            last_msg = ""
            for attempt in range(step.max_retries + 1):
                if self.cancellation.is_cancelled:
                    break
                try:
                    ok, msg = step.action()
                    last_msg = msg
                    if ok:
                        if self.hud:
                            self.hud.set_state(HudState.VERIFYING, f"Verifying: {step.name}", progress=(idx + 0.5) / max(1, total))
                        verified = True if step.verify is None else bool(step.verify())
                        if verified:
                            rec.verified = True
                            succeeded = True
                            break
                        last_msg = f"Verification failed for '{step.name}'"
                except Exception as exc:
                    last_msg = str(exc)

                rec.retries += 1
                if attempt < step.max_retries and step.recover is not None:
                    step.recover(attempt + 1, last_msg)

            if self.cancellation.is_cancelled:
                rec.status = "CANCELLED"
                task.status = "CANCELLED"
                self.store.save(task)
                return WorkflowResult(tid, False, "CANCELLED", sum(1 for s in task.steps if s.status == "COMPLETED"), total, step.name, messages)

            rec.result_message = last_msg
            if succeeded:
                rec.status = "COMPLETED"
                messages.append(f"Step {idx + 1} OK: {step.name}")
                self.store.save(task)
            else:
                rec.status = "FAILED"
                task.status = "FAILED"
                self.store.save(task)
                if self.hud:
                    self.hud.set_state(HudState.ERROR, f"Failed: {step.name} — {last_msg}")
                return WorkflowResult(tid, False, "FAILED", sum(1 for s in task.steps if s.status == "COMPLETED"), total, step.name, messages)

        task.status = "COMPLETED"
        self.store.save(task)
        if self.hud:
            self.hud.set_state(HudState.COMPLETED, f"Completed: {instruction}", progress=1.0)
        return WorkflowResult(tid, True, "COMPLETED", total, total, None, messages)
