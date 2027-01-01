"""Managed child-process registry with ownership tracking and safe termination."""
from __future__ import annotations

import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .job_object import WindowsJobObject
from .logging import get_logger

logger = get_logger("sara.process_manager")


@dataclass
class ManagedProcess:
    name: str
    proc: subprocess.Popen[Any]
    started_at: float = field(default_factory=time.monotonic)


class ProcessManager:
    """Tracks only SARA-spawned child processes and cleans them up without touching unrelated apps."""

    def __init__(self, job_object: WindowsJobObject | None = None) -> None:
        self._lock = threading.Lock()
        self._processes: dict[int, ManagedProcess] = {}
        self.job_object = job_object or WindowsJobObject()

    def spawn(self, name: str, args: list[str], **kwargs: Any) -> subprocess.Popen[Any]:
        proc = subprocess.Popen(args, **kwargs)
        self.register(name, proc)
        return proc

    def register(self, name: str, proc: subprocess.Popen[Any]) -> None:
        with self._lock:
            self._processes[proc.pid] = ManagedProcess(name=name, proc=proc)
        self.job_object.assign_process(proc)

    def active_processes(self) -> list[dict[str, Any]]:
        with self._lock:
            result = []
            for pid, mp in list(self._processes.items()):
                if mp.proc.poll() is None:
                    result.append({"pid": pid, "name": mp.name, "uptime_s": round(time.monotonic() - mp.started_at, 2)})
                else:
                    self._processes.pop(pid, None)
            return result

    def terminate_all(self, timeout_s: float = 1.2) -> dict[str, list[int]]:
        """Gracefully terminate all managed SARA child processes, escalating only for SARA PIDs."""
        terminated: list[int] = []
        killed: list[int] = []
        with self._lock:
            items = list(self._processes.items())

        for pid, mp in items:
            if mp.proc.poll() is not None:
                continue
            try:
                mp.proc.terminate()
            except Exception as exc:
                logger.warning("Terminate failed for %s (%s): %s", mp.name, pid, exc)

        deadline = time.monotonic() + max(0.1, timeout_s)
        for pid, mp in items:
            remaining = max(0.0, deadline - time.monotonic())
            if mp.proc.poll() is None:
                try:
                    mp.proc.wait(timeout=remaining)
                    terminated.append(pid)
                except subprocess.TimeoutExpired:
                    try:
                        mp.proc.kill()
                        mp.proc.wait(timeout=0.3)
                        killed.append(pid)
                    except Exception as exc:
                        logger.warning("Force kill failed for %s (%s): %s", mp.name, pid, exc)
            else:
                terminated.append(pid)

        with self._lock:
            self._processes.clear()
        self.job_object.close()
        return {"terminated": terminated, "killed": killed}
