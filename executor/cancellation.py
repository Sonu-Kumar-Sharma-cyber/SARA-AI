"""Emergency interrupt, Esc-Esc abort, physical input pause, and cancellation tokens."""
from __future__ import annotations

import threading
import time
from enum import Enum
from typing import Callable


class InterruptReason(str, Enum):
    NONE = "none"
    DOUBLE_ESC = "double_esc"
    EMERGENCY_HOTKEY = "emergency_hotkey"
    PHYSICAL_INPUT = "physical_input"
    UI_STOP = "ui_stop"
    UI_CANCEL = "ui_cancel"
    UI_PAUSE = "ui_pause"
    SHUTDOWN = "shutdown"


class CancellationController:
    """High-priority user-control and emergency-interrupt coordinator."""

    def __init__(self, esc_interval_ms: int = 600) -> None:
        self.esc_interval_ms = max(150, esc_interval_ms)
        self._lock = threading.Lock()
        self._cancelled = threading.Event()
        self._paused = threading.Event()
        self._last_esc_ts: float = 0.0
        self._reason = InterruptReason.NONE
        self._release_callbacks: list[Callable[[], None]] = []
        self._synthetic_guard_until: float = 0.0

    def register_release_callback(self, cb: Callable[[], None]) -> None:
        with self._lock:
            self._release_callbacks.append(cb)

    def mark_synthetic_input(self, duration_ms: float = 80.0) -> None:
        """Mark an active window for SARA's own synthetic input so it never triggers physical-input pause."""
        with self._lock:
            self._synthetic_guard_until = max(self._synthetic_guard_until, time.monotonic() + duration_ms / 1000.0)

    def on_key_event(self, key: str, is_synthetic: bool = False) -> InterruptReason:
        """Process a keyboard event; Esc twice within esc_interval_ms aborts immediately."""
        if is_synthetic:
            return InterruptReason.NONE
        with self._lock:
            if time.monotonic() < self._synthetic_guard_until:
                return InterruptReason.NONE
        k = key.strip().upper()
        if k in ("ESC", "ESCAPE"):
            now = time.monotonic()
            with self._lock:
                delta_ms = (now - self._last_esc_ts) * 1000.0
                self._last_esc_ts = now
            if 0 < delta_ms <= self.esc_interval_ms:
                self.abort(InterruptReason.DOUBLE_ESC)
                return InterruptReason.DOUBLE_ESC
            return InterruptReason.NONE
        # Any other physical keyboard input pauses active Drive Mode
        self.pause(InterruptReason.PHYSICAL_INPUT)
        return InterruptReason.PHYSICAL_INPUT

    def on_mouse_move(self, is_synthetic: bool = False) -> InterruptReason:
        """Pause Drive Mode on genuine physical mouse movement, ignoring SARA's synthetic moves."""
        if is_synthetic:
            return InterruptReason.NONE
        with self._lock:
            if time.monotonic() < self._synthetic_guard_until:
                return InterruptReason.NONE
        self.pause(InterruptReason.PHYSICAL_INPUT)
        return InterruptReason.PHYSICAL_INPUT

    def trigger_emergency_hotkey(self) -> None:
        self.abort(InterruptReason.EMERGENCY_HOTKEY)

    def pause(self, reason: InterruptReason = InterruptReason.UI_PAUSE) -> None:
        with self._lock:
            self._reason = reason
            self._paused.set()

    def resume(self) -> None:
        with self._lock:
            self._paused.clear()
            if not self._cancelled.is_set():
                self._reason = InterruptReason.NONE

    def abort(self, reason: InterruptReason = InterruptReason.UI_CANCEL) -> None:
        with self._lock:
            self._reason = reason
            self._cancelled.set()
            self._paused.clear()
            callbacks = list(self._release_callbacks)
        for cb in callbacks:
            try:
                cb()
            except Exception:
                pass

    def reset(self) -> None:
        with self._lock:
            self._cancelled.clear()
            self._paused.clear()
            self._reason = InterruptReason.NONE
            self._last_esc_ts = 0.0

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    @property
    def is_paused(self) -> bool:
        return self._paused.is_set()

    @property
    def reason(self) -> InterruptReason:
        with self._lock:
            return self._reason

    def wait_if_paused(self, poll_s: float = 0.02) -> bool:
        """Block while paused; returns False if cancelled, True if safe to continue."""
        while self._paused.is_set():
            if self._cancelled.is_set():
                return False
            time.sleep(poll_s)
        return not self._cancelled.is_set()
