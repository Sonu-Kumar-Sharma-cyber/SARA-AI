"""Centralized 16-step clean shutdown and bounded watchdog for SARA."""
from __future__ import annotations

import asyncio
import logging
import signal
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .logging import get_logger
from .process_manager import ProcessManager
from .single_instance import SingleInstanceManager

logger = get_logger("sara.lifecycle")


@dataclass
class ShutdownReport:
    completed: bool
    duration_ms: float
    steps_run: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    processes_cleaned: dict[str, list[int]] = field(default_factory=dict)


class LifecycleManager:
    """Coordinates graceful shutdown across all SARA subsystems within a bounded watchdog."""

    def __init__(
        self,
        single_instance: SingleInstanceManager | None = None,
        process_manager: ProcessManager | None = None,
        watchdog_timeout_s: float = 2.0,
    ) -> None:
        self.stop_event = threading.Event()
        self.accepting_tasks = True
        self.single_instance = single_instance
        self.process_manager = process_manager or ProcessManager()
        self.watchdog_timeout_s = watchdog_timeout_s
        self._lock = threading.Lock()
        self._shutting_down = False
        self._hooks: dict[str, list[Callable[[], None]]] = {
            "cancel_tasks": [],
            "release_inputs": [],
            "unhook_listeners": [],
            "stop_microphone": [],
            "stop_speech": [],
            "stop_screenshots": [],
            "close_connections": [],
            "stop_workers": [],
            "flush_state": [],
            "destroy_ui": [],
        }
        self._loop: asyncio.AbstractEventLoop | None = None

    def register_hook(self, phase: str, callback: Callable[[], None]) -> None:
        if phase not in self._hooks:
            raise ValueError(f"Unknown shutdown phase: {phase}")
        self._hooks[phase].append(callback)

    def bind_asyncio_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def install_signal_handlers(self) -> None:
        def _handler(_signum: int, _frame: object) -> None:
            self.shutdown_cleanly(reason=f"signal:{_signum}")

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handler)
            except (ValueError, OSError):
                pass

    def _run_phase(self, phase: str, steps_run: list[str], errors: list[str]) -> None:
        for cb in list(self._hooks.get(phase, [])):
            try:
                cb()
            except Exception as exc:
                errors.append(f"{phase}: {exc}")
        steps_run.append(phase)

    def shutdown_cleanly(self, reason: str = "user_quit") -> ShutdownReport:
        """Execute the ordered 16-step SARA clean shutdown sequence."""
        with self._lock:
            if self._shutting_down:
                return ShutdownReport(completed=True, duration_ms=0.0, steps_run=["already_shutting_down"])
            self._shutting_down = True

        t0 = time.perf_counter()
        steps_run: list[str] = []
        errors: list[str] = []

        # 1. Set global STOP_EVENT & 2. Reject new tasks
        self.stop_event.set()
        self.accepting_tasks = False
        steps_run.extend(["set_stop_event", "reject_new_tasks"])

        # 3-8. Cancel task, release held inputs, unhook listeners, stop mic, STT/TTS, screenshots
        for phase in (
            "cancel_tasks",
            "release_inputs",
            "unhook_listeners",
            "stop_microphone",
            "stop_speech",
            "stop_screenshots",
        ):
            self._run_phase(phase, steps_run, errors)

        # 9. Cancel asyncio tasks
        if self._loop and not self._loop.is_closed():
            try:
                def _cancel_all() -> None:
                    for task in asyncio.all_tasks(self._loop):
                        if not task.done():
                            task.cancel()
                self._loop.call_soon_threadsafe(_cancel_all)
            except Exception as exc:
                errors.append(f"cancel_asyncio: {exc}")
        steps_run.append("cancel_asyncio")

        # 10. Close HTTP/WebSocket/MCP connections
        self._run_phase("close_connections", steps_run, errors)

        # 11. Terminate managed child processes (bounded by remaining watchdog budget)
        remaining = max(0.3, self.watchdog_timeout_s - (time.perf_counter() - t0) - 0.3)
        proc_res = self.process_manager.terminate_all(timeout_s=min(1.0, remaining))
        steps_run.append("terminate_child_processes")

        # 12-14. Stop worker threads, flush logs/state, destroy HUD & main windows
        for phase in ("stop_workers", "flush_state", "destroy_ui"):
            self._run_phase(phase, steps_run, errors)

        for handler in logging.getLogger("sara").handlers:
            try:
                handler.flush()
            except Exception:
                pass
        steps_run.append("flush_logs")

        # 15. Release native handles and single-instance mutex
        if self.single_instance:
            try:
                self.single_instance.release()
            except Exception as exc:
                errors.append(f"release_mutex: {exc}")
        steps_run.append("release_handles_and_mutex")

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if duration_ms > self.watchdog_timeout_s * 1000.0:
            logger.warning("Shutdown exceeded watchdog target (%.1f ms > %.1f ms)", duration_ms, self.watchdog_timeout_s * 1000.0)
        else:
            logger.info("SARA clean shutdown (%s) completed in %.1f ms", reason, duration_ms)

        return ShutdownReport(
            completed=len(errors) == 0,
            duration_ms=duration_ms,
            steps_run=steps_run,
            errors=errors,
            processes_cleaned=proc_res,
        )


_GLOBAL_LIFECYCLE = LifecycleManager()


def shutdown_cleanly(reason: str = "user_quit") -> ShutdownReport:
    """Module-level entry point for centralized SARA shutdown."""
    return _GLOBAL_LIFECYCLE.shutdown_cleanly(reason=reason)
