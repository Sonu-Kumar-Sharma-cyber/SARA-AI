"""Configurable keyboard shortcuts for SARA."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ShortcutConfig:
    talk_toggle: str = "CTRL+SPACE"
    emergency_stop: str = "CTRL+SHIFT+ESC"
    double_esc_window_ms: int = 600
    pause_resume: str = "CTRL+ALT+P"
    show_hud: str = "CTRL+ALT+S"


DEFAULT_SHORTCUTS = ShortcutConfig()
