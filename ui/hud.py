"""Centralized singleton floating HUD manager with click-through automation support."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable


class HudState(str, Enum):
    IDLE = "Idle"
    LISTENING = "Listening"
    THINKING = "Thinking"
    PLANNING = "Planning"
    EXECUTING = "Executing"
    VERIFYING = "Verifying"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    ERROR = "Error"


@dataclass
class HudSnapshot:
    state: HudState
    message: str
    visible: bool
    click_through: bool
    progress: float | None = None
    updated_at: float = field(default_factory=time.time)


class HudManager:
    """Ensures only ONE floating SARA HUD exists, never spawns duplicate windows or error popups."""

    _instance_lock = threading.Lock()
    _instance: "HudManager | None" = None

    def __new__(cls) -> "HudManager":
        with cls._instance_lock:
            if cls._instance is None:
                inst = super().__new__(cls)
                inst._initialized = False
                cls._instance = inst
            return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._lock = threading.Lock()
        self._state = HudState.IDLE
        self._message = "Ready"
        self._visible = False
        self._click_through = False
        self._progress: float | None = None
        self._listeners: list[Callable[[HudSnapshot], None]] = []
        self._history: list[HudSnapshot] = []
        self._initialized = True

    @classmethod
    def reset_singleton(cls) -> None:
        with cls._instance_lock:
            cls._instance = None

    def subscribe(self, listener: Callable[[HudSnapshot], None]) -> None:
        with self._lock:
            self._listeners.append(listener)

    def show(self) -> HudSnapshot:
        with self._lock:
            self._visible = True
            return self._emit_locked()

    def hide(self) -> HudSnapshot:
        with self._lock:
            self._visible = False
            self._click_through = False
            return self._emit_locked()

    def set_state(
        self,
        state: HudState,
        message: str = "",
        progress: float | None = None,
        click_through: bool | None = None,
    ) -> HudSnapshot:
        """Update HUD status inline; automatically enables click-through during active execution."""
        with self._lock:
            self._state = state
            self._message = message or state.value
            self._progress = progress
            self._visible = True
            if click_through is not None:
                self._click_through = click_through
            else:
                self._click_through = state in (HudState.EXECUTING, HudState.VERIFYING)
            return self._emit_locked()

    def snapshot(self) -> HudSnapshot:
        with self._lock:
            return HudSnapshot(
                state=self._state,
                message=self._message,
                visible=self._visible,
                click_through=self._click_through,
                progress=self._progress,
            )

    def destroy(self) -> None:
        with self._lock:
            self._visible = False
            self._click_through = False
            self._state = HudState.IDLE
            self._message = "Stopped"
            self._listeners.clear()

    def _emit_locked(self) -> HudSnapshot:
        snap = HudSnapshot(
            state=self._state,
            message=self._message,
            visible=self._visible,
            click_through=self._click_through,
            progress=self._progress,
        )
        self._history.append(snap)
        if len(self._history) > 100:
            self._history = self._history[-100:]
        listeners = list(self._listeners)
        for fn in listeners:
            try:
                fn(snap)
            except Exception:
                pass
        return snap


def get_hud_manager() -> HudManager:
    return HudManager()
