"""Main window state controller synchronized with Electron UI or headless CLI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .hud import HudManager, HudState, get_hud_manager
from .notifications import NotificationCenter


@dataclass
class ActivityEntry:
    summary: str
    status: str


class MainWindowController:
    def __init__(self, hud: HudManager | None = None) -> None:
        self.hud = hud or get_hud_manager()
        self.notifications = NotificationCenter()
        self.provider: str = "gemini"
        self.model: str = "gemini-2.5-flash"
        self.voice_listening: bool = False
        self.current_task: str = ""
        self.progress: float = 0.0
        self.paused: bool = False
        self.focused: bool = True
        self.history: list[ActivityEntry] = field(default_factory=list) if False else []

    def focus(self) -> None:
        self.focused = True

    def update_task(self, task: str, state: HudState, progress: float = 0.0) -> None:
        self.current_task = task
        self.progress = max(0.0, min(1.0, progress))
        self.hud.set_state(state, message=task, progress=self.progress)
        self.history.append(ActivityEntry(summary=task, status=state.value))
        if len(self.history) > 50:
            self.history = self.history[-50:]

    def state_payload(self) -> dict[str, Any]:
        snap = self.hud.snapshot()
        return {
            "provider": self.provider,
            "model": self.model,
            "voice_listening": self.voice_listening,
            "current_task": self.current_task,
            "progress": self.progress,
            "paused": self.paused,
            "hud": {
                "state": snap.state.value,
                "message": snap.message,
                "visible": snap.visible,
                "click_through": snap.click_through,
            },
            "history": [{"summary": h.summary, "status": h.status} for h in self.history[-10:]],
        }
