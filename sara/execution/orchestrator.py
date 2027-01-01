"""SARA v3.0 Bounded Async Multitasking Orchestrator (tuned for 8GB RAM / Core i3-5005U)."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable


@dataclass
class AsyncTaskSpec:
    task_id: str
    name: str
    fn: Callable[[dict[str, Any]], Awaitable[Any]]
    depends_on: tuple[str, ...] = ()
    heavy: bool = False
    priority: int = 10
    timeout_s: float = 30.0
    max_retries: int = 1


@dataclass
class AsyncTaskOutcome:
    task_id: str
    name: str
    ok: bool
    result: Any = None
    error: str = ""
    attempts: int = 0
    elapsed_ms: float = 0.0


@dataclass
class OrchestratorReport:
    ok: bool
    outcomes: dict[str, AsyncTaskOutcome] = field(default_factory=dict)
    cancelled: bool = False
    peak_heavy_concurrency: int = 0
    total_elapsed_ms: float = 0.0


class BoundedAsyncOrchestrator:
    """DAG-aware async worker pool capped to 2-3 heavy workers for low-spec Windows 10 laptops."""

    def __init__(
        self,
        max_heavy_workers: int = 2,
        max_light_workers: int = 4,
        on_progress: Callable[[str, str, float], None] | None = None,
    ) -> None:
        self.max_heavy_workers = max(1, min(max_heavy_workers, 6))
        self.max_light_workers = max(1, min(max_light_workers, 16))
        self.on_progress = on_progress
        self._cancel_event = asyncio.Event()

    @classmethod
    def for_hardware(cls, profile=None, on_progress=None) -> "BoundedAsyncOrchestrator":
        from system.gpu_profile import detect_hardware_profile
        prof = profile or detect_hardware_profile()
        return cls(max_heavy_workers=prof.max_heavy_workers, max_light_workers=prof.max_light_workers, on_progress=on_progress)

    def cancel_all(self) -> None:
        self._cancel_event.set()

    def reset_cancel(self) -> None:
        self._cancel_event.clear()

    async def run_dag(self, specs: list[AsyncTaskSpec]) -> OrchestratorReport:
        self.reset_cancel()
        t0 = time.perf_counter()
        heavy_sem = asyncio.Semaphore(self.max_heavy_workers)
        light_sem = asyncio.Semaphore(self.max_light_workers)

        by_id = {s.task_id: s for s in specs}
        outcomes: dict[str, AsyncTaskOutcome] = {}
        active_heavy = 0
        peak_heavy = 0
        total = max(1, len(specs))

        async def _execute_one(spec: AsyncTaskSpec) -> AsyncTaskOutcome:
            nonlocal active_heavy, peak_heavy
            if self._cancel_event.is_set():
                return AsyncTaskOutcome(spec.task_id, spec.name, False, error="Cancelled")
            # Fail fast if any dependency failed
            for dep in spec.depends_on:
                dep_out = outcomes.get(dep)
                if dep_out is None or not dep_out.ok:
                    return AsyncTaskOutcome(spec.task_id, spec.name, False, error=f"Blocked by failed dependency '{dep}'")

            sem = heavy_sem if spec.heavy else light_sem
            async with sem:
                if spec.heavy:
                    active_heavy += 1
                    peak_heavy = max(peak_heavy, active_heavy)
                try:
                    ctx = {d: outcomes[d].result for d in spec.depends_on if d in outcomes}
                    start = time.perf_counter()
                    last_err = ""
                    for attempt in range(1, spec.max_retries + 2):
                        if self._cancel_event.is_set():
                            return AsyncTaskOutcome(spec.task_id, spec.name, False, error="Cancelled", attempts=attempt)
                        try:
                            val = await asyncio.wait_for(spec.fn(ctx), timeout=spec.timeout_s)
                            elapsed = (time.perf_counter() - start) * 1000.0
                            return AsyncTaskOutcome(spec.task_id, spec.name, True, result=val, attempts=attempt, elapsed_ms=elapsed)
                        except Exception as exc:
                            last_err = f"{type(exc).__name__}: {exc}"
                    elapsed = (time.perf_counter() - start) * 1000.0
                    return AsyncTaskOutcome(spec.task_id, spec.name, False, error=last_err, attempts=spec.max_retries + 1, elapsed_ms=elapsed)
                finally:
                    if spec.heavy:
                        active_heavy -= 1

        pending = set(by_id.keys())
        while pending:
            if self._cancel_event.is_set():
                for tid in list(pending):
                    s = by_id[tid]
                    outcomes[tid] = AsyncTaskOutcome(tid, s.name, False, error="Cancelled")
                break
            ready = [
                by_id[tid]
                for tid in pending
                if all(d in outcomes for d in by_id[tid].depends_on)
            ]
            if not ready:
                for tid in list(pending):
                    s = by_id[tid]
                    outcomes[tid] = AsyncTaskOutcome(tid, s.name, False, error="Unresolvable cyclic dependency")
                break
            ready.sort(key=lambda s: s.priority)
            batch_results = await asyncio.gather(*(_execute_one(s) for s in ready))
            for out in batch_results:
                outcomes[out.task_id] = out
                pending.discard(out.task_id)
                if self.on_progress:
                    self.on_progress(out.task_id, "ok" if out.ok else f"error: {out.error}", len(outcomes) / total)

        total_ms = (time.perf_counter() - t0) * 1000.0
        all_ok = all(o.ok for o in outcomes.values()) and not self._cancel_event.is_set()
        return OrchestratorReport(
            ok=all_ok,
            outcomes=outcomes,
            cancelled=self._cancel_event.is_set(),
            peak_heavy_concurrency=peak_heavy,
            total_elapsed_ms=total_ms,
        )
