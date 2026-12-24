"""SARA heavy-task autonomous orchestrator: SQLite task state, workflow engine, scheduler, fs, shell, winget."""
from .task_state import TaskStateStore, TaskRecord, StepRecord
from .workflow_engine import WorkflowEngine, WorkflowStep, WorkflowResult
from .task_manager import TaskManager
from .filesystem import SafeFilesystem
from .powershell import ControlledShellExecutor, ShellResult
from .system_updates import WingetManager, OutdatedApp, UpdateOperationResult, parse_winget_upgrade_table

__all__ = [
    "TaskStateStore",
    "TaskRecord",
    "StepRecord",
    "WorkflowEngine",
    "WorkflowStep",
    "WorkflowResult",
    "TaskManager",
    "SafeFilesystem",
    "ControlledShellExecutor",
    "ShellResult",
    "WingetManager",
    "OutdatedApp",
    "UpdateOperationResult",
    "parse_winget_upgrade_table",
]
