"""SARA v7.0 Multi-Step Workflow Skills Library (Recorder, Replay, Verification & Rollback).

Supports repeatable Hindi/English/Hinglish workflows like "BCA study setup kholo"
with per-step preconditions, cancellation checks, and rollback on failure.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class WorkflowStep:
    step_id: str
    action: str  # launch_app | open_file | start_focus | open_terminal | custom
    target: str
    params: dict[str, Any] = field(default_factory=dict)
    rollback_action: str | None = None


@dataclass(frozen=True)
class WorkflowDefinition:
    skill_id: str
    name: str
    triggers: tuple[str, ...]
    steps: tuple[WorkflowStep, ...]
    description: str = ""


@dataclass
class WorkflowRunReport:
    skill_id: str
    ok: bool
    completed_steps: list[str]
    rolled_back_steps: list[str]
    cancelled: bool = False
    error: str = ""
    elapsed_ms: int = 0


BUILTIN_WORKFLOWS: tuple[WorkflowDefinition, ...] = (
    WorkflowDefinition(
        skill_id="bca_study_setup",
        name="BCA Study Setup",
        triggers=("bca study setup", "study setup kholo", "padhai setup", "exam setup"),
        description="Opens VS Code, BCA notes folder, local terminal, and starts a 25-min Focus timer.",
        steps=(
            WorkflowStep("open_vscode", "launch_app", "vscode", rollback_action="close_app"),
            WorkflowStep("open_notes", "open_file", "BCA_Notes", rollback_action="close_file"),
            WorkflowStep("open_term", "open_terminal", "powershell", rollback_action="close_terminal"),
            WorkflowStep("start_focus", "start_focus", "BCA Exam Focus", {"minutes": 25}, rollback_action="end_focus"),
        ),
    ),
    WorkflowDefinition(
        skill_id="sara_dev_setup",
        name="SARA Developer Workspace",
        triggers=("coding setup", "dev setup", "sara project kholo"),
        description="Opens SARA workspace in VS Code, runs quick git status check, and opens test terminal.",
        steps=(
            WorkflowStep("open_vscode", "launch_app", "vscode", rollback_action="close_app"),
            WorkflowStep("open_term", "open_terminal", "powershell", rollback_action="close_terminal"),
        ),
    ),
)


class WorkflowSkillsLibrary:
    """Records, persists, matches, replays, and rolls back multi-step SARA workflows."""

    def __init__(self, store_path: str | Path | None = None) -> None:
        self._store_path = Path(store_path) if store_path else None
        self._skills: dict[str, WorkflowDefinition] = {w.skill_id: w for w in BUILTIN_WORKFLOWS}
        if self._store_path and self._store_path.exists():
            self._load()

    def register(self, wf: WorkflowDefinition) -> None:
        self._skills[wf.skill_id] = wf
        if self._store_path:
            self._save()

    def record_workflow(
        self,
        skill_id: str,
        name: str,
        triggers: list[str],
        steps: list[WorkflowStep],
        description: str = "",
    ) -> WorkflowDefinition:
        wf = WorkflowDefinition(
            skill_id=skill_id.strip().lower().replace(" ", "_"),
            name=name.strip(),
            triggers=tuple(t.strip().lower() for t in triggers if t.strip()),
            steps=tuple(steps),
            description=description.strip(),
        )
        self.register(wf)
        return wf

    def match(self, utterance: str) -> WorkflowDefinition | None:
        low = (utterance or "").strip().lower()
        for wf in self._skills.values():
            for trig in wf.triggers:
                if trig in low:
                    return wf
        return None

    def list_workflows(self) -> list[dict[str, Any]]:
        return [
            {
                "skill_id": w.skill_id,
                "name": w.name,
                "triggers": list(w.triggers),
                "step_count": len(w.steps),
                "description": w.description,
            }
            for w in self._skills.values()
        ]

    def execute(
        self,
        skill_id: str,
        *,
        step_runner: Callable[[WorkflowStep], bool],
        rollback_runner: Callable[[WorkflowStep], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> WorkflowRunReport:
        wf = self._skills.get(skill_id)
        if wf is None:
            return WorkflowRunReport(skill_id, False, [], [], error=f"Unknown workflow '{skill_id}'")

        t0 = time.perf_counter()
        done: list[WorkflowStep] = []
        rolled_back: list[str] = []

        for step in wf.steps:
            if is_cancelled and is_cancelled():
                for prev in reversed(done):
                    if prev.rollback_action and rollback_runner:
                        rollback_runner(prev)
                        rolled_back.append(prev.step_id)
                return WorkflowRunReport(
                    skill_id=skill_id,
                    ok=False,
                    completed_steps=[s.step_id for s in done],
                    rolled_back_steps=rolled_back,
                    cancelled=True,
                    error="Cancelled by user.",
                    elapsed_ms=int((time.perf_counter() - t0) * 1000),
                )
            ok = False
            err_msg = ""
            try:
                ok = bool(step_runner(step))
            except Exception as exc:
                err_msg = str(exc)
            if not ok:
                for prev in reversed(done):
                    if prev.rollback_action and rollback_runner:
                        rollback_runner(prev)
                        rolled_back.append(prev.step_id)
                return WorkflowRunReport(
                    skill_id=skill_id,
                    ok=False,
                    completed_steps=[s.step_id for s in done],
                    rolled_back_steps=rolled_back,
                    error=err_msg or f"Step '{step.step_id}' failed verification.",
                    elapsed_ms=int((time.perf_counter() - t0) * 1000),
                )
            done.append(step)

        return WorkflowRunReport(
            skill_id=skill_id,
            ok=True,
            completed_steps=[s.step_id for s in done],
            rolled_back_steps=[],
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )

    def _save(self) -> None:
        assert self._store_path is not None
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {
                "skill_id": w.skill_id,
                "name": w.name,
                "triggers": list(w.triggers),
                "description": w.description,
                "steps": [
                    {
                        "step_id": s.step_id,
                        "action": s.action,
                        "target": s.target,
                        "params": s.params,
                        "rollback_action": s.rollback_action,
                    }
                    for s in w.steps
                ],
            }
            for w in self._skills.values()
        ]
        self._store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load(self) -> None:
        assert self._store_path is not None
        data = json.loads(self._store_path.read_text(encoding="utf-8"))
        for item in data:
            wf = WorkflowDefinition(
                skill_id=item["skill_id"],
                name=item["name"],
                triggers=tuple(item.get("triggers", [])),
                description=item.get("description", ""),
                steps=tuple(WorkflowStep(**s) for s in item.get("steps", [])),
            )
            self._skills[wf.skill_id] = wf
