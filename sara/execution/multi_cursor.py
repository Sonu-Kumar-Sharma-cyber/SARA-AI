"""SARA v6.0 Multi-Cursor Swarm & Fast Multi-Click Execution Engine.

Combines:
- ITACHI's MIT-licensed UIA-first & protected-app security guard pattern
  (src/Itachi.Hands/Hands.cs — never clicks password managers, UAC, or anti-cheat).
- Roamies-inspired multi-cursor visual telemetry (emitting live cursor_move,
  cursor_click, and OpenAI Skydive-style action tooltip events to Electron).
- Rapid batched Win32 SendInput bursts, background UIA InvokePattern (zero
  pointer contention), and parallel Playwright multi-tab DOM clicks.

Note on OS architecture: Windows maintains a single physical OS pointer.
SARA achieves multi-cursor speed by:
  1. Invoking UIA InvokePattern targets concurrently in the background without
     moving the physical mouse.
  2. Executing Playwright multi-tab DOM clicks concurrently via asyncio.gather.
  3. Firing rapid sub-5ms Win32 SendInput coordinate bursts while animating
     multiple glowing Roamies/Skydive virtual cursors with live action labels.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable


# Ported from ITACHI (MIT License, src/Itachi.Hands/Hands.cs):
# Protected apps SARA may highlight/point at, but NEVER autonomously click.
PROTECTED_PROCESSES: frozenset[str] = frozenset({
    "consent",
    "credentialuibroker",
    "logonui",
    "1password",
    "bitwarden",
    "keepass",
    "keepassxc",
    "windowssecurity",
    "sechealthui",
    "easyanticheat",
    "beservice",
    "vgtray",
    "lockapp",
})

CURSOR_PALETTE: tuple[str, ...] = (
    "#22D3EE",  # Cyan
    "#A855F7",  # Violet
    "#34D399",  # Emerald
    "#F59E0B",  # Amber
)


@dataclass
class ClickTarget:
    """Single click/invoke action in a multi-cursor batch."""
    label: str
    x: int | None = None
    y: int | None = None
    button: str = "left"
    clicks: int = 1
    mode: str = "burst"  # "uia" | "burst" | "dom"
    uia_control: Any = None
    dom_selector: str | None = None
    process_name: str = ""
    is_password: bool = False
    cursor_id: str | None = None


@dataclass
class ClickOutcome:
    label: str
    ok: bool
    mode: str
    cursor_id: str
    elapsed_ms: float
    error: str | None = None


@dataclass
class SwarmBatchResult:
    ok: bool
    total: int
    succeeded: int
    failed: int
    aborted: bool
    total_ms: float
    outcomes: list[ClickOutcome] = field(default_factory=list)


class MultiCursorSwarm:
    """Coordinates Roamies multi-cursor overlay telemetry + fast multi-click execution."""

    def __init__(
        self,
        input_backend: Any | None = None,
        cancellation: Any | None = None,
        on_cursor_event: Callable[[dict[str, Any]], None] | None = None,
        burst_delay_ms: float = 4.0,
        max_cursors: int = 4,
    ) -> None:
        self.input_backend = input_backend
        self.cancellation = cancellation
        self.on_cursor_event = on_cursor_event
        self.burst_delay_ms = max(0.0, float(burst_delay_ms))
        self.max_cursors = max(1, min(int(max_cursors), len(CURSOR_PALETTE)))

    def _emit(self, event_type: str, cursor_id: str, **payload: Any) -> None:
        if self.on_cursor_event is None:
            return
        idx = int(cursor_id.split("-")[-1]) % len(CURSOR_PALETTE) if "-" in cursor_id else 0
        self.on_cursor_event({
            "type": event_type,
            "cursor_id": cursor_id,
            "color": CURSOR_PALETTE[idx],
            "ts": time.time(),
            **payload,
        })

    def _is_aborted(self) -> bool:
        if self.cancellation is None:
            return False
        return bool(getattr(self.cancellation, "is_cancelled", False))

    @staticmethod
    def check_safety(target: ClickTarget) -> str | None:
        """Enforce ITACHI-derived protected-process & password-field guards."""
        if target.is_password:
            return "Blocked: target is a password field; please type it yourself."
        proc = (target.process_name or "").lower().removesuffix(".exe").strip()
        if proc and proc in PROTECTED_PROCESSES:
            return f"Blocked: '{proc}' is a protected security/anti-cheat application."
        return None

    async def execute_batch(
        self,
        targets: list[ClickTarget],
        dom_executor: Callable[[ClickTarget], Awaitable[bool]] | None = None,
    ) -> SwarmBatchResult:
        """Execute a batch of targets using the fastest safe path per target."""
        t0 = time.perf_counter()
        if not targets:
            return SwarmBatchResult(ok=True, total=0, succeeded=0, failed=0, aborted=False, total_ms=0.0)

        # Assign cursor IDs round-robin across the swarm
        for i, tgt in enumerate(targets):
            if not tgt.cursor_id:
                tgt.cursor_id = f"cursor-{i % self.max_cursors}"

        # Split into concurrent background tasks (UIA / DOM) vs. rapid burst coordinate clicks
        bg_targets = [t for t in targets if t.mode in ("uia", "dom")]
        burst_targets = [t for t in targets if t.mode not in ("uia", "dom")]

        outcomes: list[ClickOutcome] = []
        aborted = False

        # 1. Run UIA InvokePattern & Playwright DOM targets concurrently
        if bg_targets:
            bg_tasks = [self._run_background_target(t, dom_executor) for t in bg_targets]
            outcomes.extend(await asyncio.gather(*bg_tasks))

        # 2. Run coordinate burst clicks with sub-5ms spacing + live multi-cursor animation
        for idx, tgt in enumerate(burst_targets):
            if self._is_aborted():
                aborted = True
                outcomes.append(
                    ClickOutcome(
                        label=tgt.label,
                        ok=False,
                        mode="burst",
                        cursor_id=tgt.cursor_id or "cursor-0",
                        elapsed_ms=0.0,
                        error="Aborted by user (Esc×2)",
                    )
                )
                continue
            outcome = self._run_burst_target(tgt)
            outcomes.append(outcome)
            if self.burst_delay_ms > 0 and idx + 1 < len(burst_targets):
                await asyncio.sleep(self.burst_delay_ms / 1000.0)

        # Clear overlay cursors after batch finishes
        seen_ids = {t.cursor_id for t in targets if t.cursor_id}
        for cid in sorted(seen_ids):
            self._emit("cursor_done", cid)

        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        succeeded = sum(1 for o in outcomes if o.ok)
        failed = len(outcomes) - succeeded
        return SwarmBatchResult(
            ok=(failed == 0 and not aborted),
            total=len(outcomes),
            succeeded=succeeded,
            failed=failed,
            aborted=aborted,
            total_ms=total_ms,
            outcomes=outcomes,
        )

    async def _run_background_target(
        self,
        tgt: ClickTarget,
        dom_executor: Callable[[ClickTarget], Awaitable[bool]] | None,
    ) -> ClickOutcome:
        cid = tgt.cursor_id or "cursor-0"
        start = time.perf_counter()
        if self._is_aborted():
            return ClickOutcome(tgt.label, False, tgt.mode, cid, 0.0, "Aborted by user (Esc×2)")
        guard_err = self.check_safety(tgt)
        if guard_err:
            self._emit("cursor_blocked", cid, label=tgt.label, reason=guard_err, x=tgt.x, y=tgt.y)
            return ClickOutcome(tgt.label, False, tgt.mode, cid, round((time.perf_counter() - start) * 1000, 2), guard_err)

        self._emit("cursor_move", cid, label=tgt.label, x=tgt.x, y=tgt.y, mode=tgt.mode)
        try:
            if tgt.mode == "uia" and tgt.uia_control is not None:
                invoke_fn = getattr(tgt.uia_control, "Invoke", None) or getattr(tgt.uia_control, "invoke", None)
                if callable(invoke_fn):
                    await asyncio.to_thread(invoke_fn)
                else:
                    raise RuntimeError("UIA control has no Invoke method")
            elif tgt.mode == "dom" and dom_executor is not None:
                res = await dom_executor(tgt)
                if not res:
                    raise RuntimeError(f"DOM click returned False for {tgt.dom_selector or tgt.label}")
            else:
                raise RuntimeError(f"No executor available for mode '{tgt.mode}'")

            self._emit("cursor_click", cid, label=tgt.label, x=tgt.x, y=tgt.y, ok=True)
            return ClickOutcome(tgt.label, True, tgt.mode, cid, round((time.perf_counter() - start) * 1000, 2))
        except Exception as exc:
            self._emit("cursor_error", cid, label=tgt.label, error=str(exc))
            return ClickOutcome(tgt.label, False, tgt.mode, cid, round((time.perf_counter() - start) * 1000, 2), str(exc))

    def _run_burst_target(self, tgt: ClickTarget) -> ClickOutcome:
        cid = tgt.cursor_id or "cursor-0"
        start = time.perf_counter()
        guard_err = self.check_safety(tgt)
        if guard_err:
            self._emit("cursor_blocked", cid, label=tgt.label, reason=guard_err, x=tgt.x, y=tgt.y)
            return ClickOutcome(tgt.label, False, "burst", cid, round((time.perf_counter() - start) * 1000, 2), guard_err)

        if tgt.x is None or tgt.y is None:
            return ClickOutcome(tgt.label, False, "burst", cid, 0.0, "Missing (x, y) coordinates for burst click")

        self._emit("cursor_move", cid, label=tgt.label, x=tgt.x, y=tgt.y, mode="burst")
        try:
            if self.input_backend is not None:
                for _ in range(max(1, tgt.clicks)):
                    self.input_backend.click(tgt.x, tgt.y, button=tgt.button)
            self._emit("cursor_click", cid, label=tgt.label, x=tgt.x, y=tgt.y, ok=True)
            return ClickOutcome(tgt.label, True, "burst", cid, round((time.perf_counter() - start) * 1000, 2))
        except Exception as exc:
            self._emit("cursor_error", cid, label=tgt.label, error=str(exc))
            return ClickOutcome(tgt.label, False, "burst", cid, round((time.perf_counter() - start) * 1000, 2), str(exc))
