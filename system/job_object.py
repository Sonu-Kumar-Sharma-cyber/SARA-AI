"""Windows Job Object manager using JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE."""
from __future__ import annotations

import sys
from typing import Any

from .logging import get_logger

logger = get_logger("sara.job_object")

JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectExtendedLimitInformation = 9
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001


class WindowsJobObject:
    """Assigns SARA-managed child processes to a Windows Job Object so closing SARA cleans them up."""

    def __init__(self, name: str | None = None) -> None:
        self.name = name
        self._handle: int | None = None
        self._assigned_pids: set[int] = set()
        self._available = False
        self._init_error: str | None = None
        if sys.platform == "win32":
            self._create_win32_job()
        else:
            self._init_error = f"Windows Job Objects are Windows-only (current platform: {sys.platform})"

    @property
    def available(self) -> bool:
        return self._available

    @property
    def init_error(self) -> str | None:
        return self._init_error

    @property
    def assigned_pids(self) -> set[int]:
        return set(self._assigned_pids)

    def _create_win32_job(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [(n, ctypes.c_uint64) for n in (
                    "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                    "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
                )]

            class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                    ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            k32 = ctypes.windll.kernel32
            hjob = k32.CreateJobObjectW(None, self.name)
            if not hjob:
                self._init_error = f"CreateJobObjectW failed: {k32.GetLastError()}"
                return

            info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            ok = k32.SetInformationJobObject(
                hjob,
                JobObjectExtendedLimitInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not ok:
                self._init_error = f"SetInformationJobObject failed: {k32.GetLastError()}"
                k32.CloseHandle(hjob)
                return

            self._handle = int(hjob)
            self._available = True
        except Exception as exc:
            self._init_error = str(exc)

    def assign_process(self, proc: Any) -> bool:
        """Assign a subprocess.Popen object (or PID) to the Job Object safely."""
        pid = getattr(proc, "pid", proc)
        if not isinstance(pid, int) or pid <= 0:
            return False
        self._assigned_pids.add(pid)
        if sys.platform != "win32" or not self._handle:
            return False
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            hproc = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
            if not hproc:
                return False
            try:
                ok = bool(k32.AssignProcessToJobObject(self._handle, hproc))
                return ok
            finally:
                k32.CloseHandle(hproc)
        except Exception as exc:
            logger.warning("Could not assign PID %s to Windows Job Object: %s", pid, exc)
            return False

    def close(self) -> None:
        """Close the Job Object handle (terminating assigned SARA child processes on Windows)."""
        if sys.platform == "win32" and self._handle:
            try:
                import ctypes
                ctypes.windll.kernel32.CloseHandle(self._handle)
            except Exception as exc:
                logger.warning("Error closing Windows Job Object: %s", exc)
        self._handle = None
        self._available = False
        self._assigned_pids.clear()
