"""SARA v10.0 Autonomous Intelligence Engine — Core Types, Modes & Statuses."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AutonomyMode(str, Enum):
    """Three explicit operating modes (Section 10)."""

    ASSISTANT = "assistant"                 # Mode A: individual requests, asks before consequential actions
    AUTONOMOUS = "autonomous"               # Mode B: multi-step planning, reversible decisions, routine error recovery
    DELEGATED_PROJECT = "delegated_project" # Mode C: end-to-end authorized project workflow


class TaskStatus(str, Enum):
    """Exact transparent task execution statuses (Section 15)."""

    IDLE = "IDLE"
    UNDERSTANDING = "UNDERSTANDING"
    PLANNING = "PLANNING"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    RECOVERING = "RECOVERING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class ActionOption:
    """Candidate action/tool scored across multi-criteria decision dimensions (Section 3)."""

    name: str
    worker: str
    tool: str
    relevance: float = 0.8
    reliability: float = 0.8
    speed: float = 0.8
    resource_cost: float = 0.2   # lower is better (0.0 = lightweight, 1.0 = heavy)
    monetary_cost: float = 0.0   # lower is better
    security: float = 0.9
    reversibility: float = 0.9
    success_prob: float = 0.85
    rationale: str = ""

    def score(self) -> float:
        positive = (
            self.relevance * 0.22
            + self.reliability * 0.18
            + self.speed * 0.10
            + self.security * 0.18
            + self.reversibility * 0.12
            + self.success_prob * 0.20
        )
        penalty = (self.resource_cost * 0.08) + (self.monetary_cost * 0.07)
        return round(max(0.0, positive - penalty), 4)


@dataclass
class TaskStep:
    step_id: str
    title: str
    worker: str          # computer | research | coding | memory | security | testing | communication
    action: str          # concrete worker operation
    params: Dict[str, Any] = field(default_factory=dict)
    action_category: str = "safe_read"  # checked by PermissionManager
    reversible: bool = True
    status: str = "pending"  # pending | completed | failed | waiting_approval | skipped
    attempts: int = 0
    result: Dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["params"] = {k: ("<callable>" if callable(v) else v) for k, v in (d.get("params") or {}).items()}
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskStep":
        return cls(**data)


@dataclass
class DecisionRecord:
    stage: str
    chosen: str
    score: float
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TaskRunResult:
    task_id: str
    objective: str
    mode: str
    status: str
    progress_pct: float
    current_step: str
    active_tool: str
    completed_steps: List[Dict[str, Any]] = field(default_factory=list)
    remaining_steps: List[Dict[str, Any]] = field(default_factory=list)
    files_modified: List[str] = field(default_factory=list)
    decisions: List[Dict[str, Any]] = field(default_factory=list)
    recovery_attempts: int = 0
    pending_approval: Optional[Dict[str, Any]] = None
    verification: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
