"""SARA system lifecycle, single-instance, process, job object, logging, and diagnostics."""
from .logging import get_logger, redact_text
from .single_instance import SingleInstanceManager, MUTEX_NAME
from .job_object import WindowsJobObject
from .process_manager import ProcessManager
from .lifecycle import LifecycleManager, shutdown_cleanly
from .diagnostics import run_doctor, format_doctor_report

__all__ = [
    "get_logger",
    "redact_text",
    "SingleInstanceManager",
    "MUTEX_NAME",
    "WindowsJobObject",
    "ProcessManager",
    "LifecycleManager",
    "shutdown_cleanly",
    "run_doctor",
    "format_doctor_report",
]
