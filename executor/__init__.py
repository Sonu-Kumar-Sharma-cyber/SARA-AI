"""SARA executor: validated streaming commands, permissions, cancellation, input, window control, launcher."""
from .permissions import ActionCategory, PermissionDecision, PermissionGate
from .cancellation import CancellationController, InterruptReason
from .command_parser import CommandRecord, StreamingCommandParser, ALLOWED_COMMANDS
from .windows_input import WindowsInputBackend, SARA_SYNTHETIC_MAGIC
from .window_manager import WindowManager, WindowTargetResult
from .app_launcher import AppLauncher, open_app, LaunchResult
from .verification import ActionVerifier, VerificationResult
from .command_dispatcher import CommandDispatcher, DispatchResult
from .engine import ExecutionEngine

__all__ = [
    "ActionCategory",
    "PermissionDecision",
    "PermissionGate",
    "CancellationController",
    "InterruptReason",
    "CommandRecord",
    "StreamingCommandParser",
    "ALLOWED_COMMANDS",
    "WindowsInputBackend",
    "SARA_SYNTHETIC_MAGIC",
    "WindowManager",
    "WindowTargetResult",
    "AppLauncher",
    "open_app",
    "LaunchResult",
    "ActionVerifier",
    "VerificationResult",
    "CommandDispatcher",
    "DispatchResult",
    "ExecutionEngine",
]
