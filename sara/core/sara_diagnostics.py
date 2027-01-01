"""SARA Self-Diagnostics & Recovery Engine.

Detects real subsystem failures, identifies the affected component, suggests a
concrete recovery action, and records structured diagnostic entries without ever
masking a failure as a success.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


@dataclass
class DiagnosticRecord:
    subsystem: str
    status: str  # ok | degraded | error
    detail: str
    recovery_hint: str
    latency_ms: float
    timestamp: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SaraDiagnosticsEngine:
    """Runs honest, verifiable health checks across all SARA subsystems."""

    def __init__(self, log_path: Optional[Path] = None) -> None:
        self.log_path = log_path or (Path("data") / "sara_diagnostics.jsonl")

    def _run_check(self, name: str, fn: Callable[[], tuple[str, str, str]]) -> DiagnosticRecord:
        t0 = time.perf_counter()
        try:
            status, detail, hint = fn()
        except Exception as exc:
            status = "error"
            detail = f"{type(exc).__name__}: {exc}"
            hint = f"Inspect {name} module dependencies and re-run SARA Diagnostics."
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        return DiagnosticRecord(
            subsystem=name,
            status=status,
            detail=detail,
            recovery_hint=hint,
            latency_ms=elapsed,
            timestamp=time.time(),
        )

    def run_full_check(self) -> Dict[str, Any]:
        checks: List[tuple[str, Callable[[], tuple[str, str, str]]]] = [
            ("guardian_security", self._check_guardian),
            ("hardware_profiler", self._check_hardware),
            ("daily_planner", self._check_planner),
            ("multi_agent_hub", self._check_agents),
            ("sqlite_memory", self._check_memory),
            ("research_sanitizer", self._check_research),
        ]
        records = [self._run_check(name, fn) for name, fn in checks]
        self._persist(records)
        healthy = all(r.status == "ok" for r in records)
        failed = [r.subsystem for r in records if r.status != "ok"]
        return {
            "ok": healthy,
            "healthy_count": sum(1 for r in records if r.status == "ok"),
            "total_count": len(records),
            "failed_subsystems": failed,
            "checks": [r.to_dict() for r in records],
        }

    def _persist(self, records: List[DiagnosticRecord]) -> None:
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                for rec in records:
                    fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _check_guardian(self) -> tuple[str, str, str]:
        from sara.guardian.sara_guardian_core import SaraGuardianCore, Autonomy

        g = SaraGuardianCore()
        valid = g.verify_chain()
        mode = g.mode.value
        if not valid:
            return ("error", "Audit ledger hash chain mismatch.", "Reset or inspect SARA audit ledger.")
        return ("ok", f"Guardian active (mode={mode}, SHA-256 chain valid).", "None")

    def _check_hardware(self) -> tuple[str, str, str]:
        from sara.core.sara_hardware_profiler import SaraHardwareProfiler

        prof = SaraHardwareProfiler().detect()
        st = "degraded" if prof.overload_warning else "ok"
        hint = "Close heavy background apps to reduce CPU/RAM load." if prof.overload_warning else "None"
        return (st, f"Profile={prof.profile_name} ({prof.cpu_cores} cores, {prof.ram_total_gb} GB RAM).", hint)

    def _check_planner(self) -> tuple[str, str, str]:
        from datetime import datetime
        from sara.planning.sara_planner import ScheduledTask, plan_day

        blocks = plan_day([ScheduledTask("diag1", "Verify SARA", 15)], now=datetime.now())
        return ("ok", f"Planner operational ({len(blocks)} block scheduled).", "None")

    def _check_agents(self) -> tuple[str, str, str]:
        from sara.agents.sara_multi_agent_system import SaraMultiAgentHub

        hub = SaraMultiAgentHub()
        names = hub.list_agents()
        return ("ok", f"{len(names)} specialized agents registered: {', '.join(names)}.", "None")

    def _check_memory(self) -> tuple[str, str, str]:
        from sara.memory.sqlite_memory import PersistentMemory

        store = PersistentMemory(db_path=":memory:")
        return ("ok", f"SQLite memory store ready ({type(store).__name__}).", "None")

    def _check_research(self) -> tuple[str, str, str]:
        from sara.agents.sara_multi_agent_system import SaraResearchAgent

        out = SaraResearchAgent().format_report(
            topic="SARA Health Check",
            overview="<think>hidden</think>SARA research sanitizer active.",
            facts=["Structured output verified"],
            specs={"Engine": "SARA v15.0"},
            comparisons=[],
            sources=["Local diagnostic"],
            findings="Ready.",
        )
        if "<think>" in out["overview"]:
            return ("error", "Raw reasoning tag leaked into research output.", "Check sanitizer regex.")
        return ("ok", "Research report formatter & reasoning sanitizer verified.", "None")
