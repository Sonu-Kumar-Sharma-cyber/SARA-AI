"""Win32 SendInput backend with synthetic-input tagging, held-input tracking, and safe release."""
from __future__ import annotations

import ctypes
import sys
import time
from dataclasses import dataclass, field
from typing import Any

SARA_SYNTHETIC_MAGIC = 0x53415241  # 'SARA' tag for dwExtraInfo

VK_MAP: dict[str, int] = {
    "ENTER": 0x0D, "RETURN": 0x0D, "TAB": 0x09, "ESC": 0x1B, "ESCAPE": 0x1B,
    "SPACE": 0x20, "BACKSPACE": 0x08, "DELETE": 0x2E, "UP": 0x26, "DOWN": 0x28,
    "LEFT": 0x25, "RIGHT": 0x27, "HOME": 0x24, "END": 0x23, "PGUP": 0x21,
    "PGDN": 0x22, "CTRL": 0x11, "CONTROL": 0x11, "ALT": 0x12, "SHIFT": 0x10,
    "WIN": 0x5B, "META": 0x5B, "VOLUME_UP": 0xAF, "VOLUME_DOWN": 0xAE,
    "VOLUME_MUTE": 0xAD, "MEDIA_PLAY_PAUSE": 0xB3, "MEDIA_STOP": 0xB2,
    "MEDIA_NEXT": 0xB0, "MEDIA_PREV": 0xB1, "F4": 0x73, "F5": 0x74, "F11": 0x7A,
}


@dataclass
class InputEventLog:
    kind: str
    payload: dict[str, Any]
    timestamp: float = field(default_factory=time.monotonic)


class WindowsInputBackend:
    """Executes real Win32 SendInput on Windows, or records events cleanly in dry-run/test mode."""

    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run or (sys.platform != "win32")
        self.dpi_aware: bool = False
        if not self.dry_run and sys.platform == "win32":
            try:
                from vision.coordinate_mapper import configure_dpi_awareness
                ok, _ = configure_dpi_awareness()
                self.dpi_aware = bool(ok)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                    self.dpi_aware = True
                except Exception:
                    self.dpi_aware = False
        self._held_buttons: set[str] = set()
        self._held_keys: set[str] = set()
        self.history: list[InputEventLog] = []

    def _record(self, kind: str, **payload: Any) -> None:
        self.history.append(InputEventLog(kind=kind, payload=payload))

    def move(self, x: int, y: int) -> bool:
        self._record("move", x=x, y=y)
        if self.dry_run:
            return True
        ctypes.windll.user32.SetCursorPos(int(x), int(y))
        return True

    def mouse_down(self, button: str = "left") -> bool:
        self._held_buttons.add(button)
        self._record("mouse_down", button=button)
        if self.dry_run:
            return True
        flags = {"left": 0x0002, "right": 0x0008, "middle": 0x0020}.get(button, 0x0002)
        ctypes.windll.user32.mouse_event(flags, 0, 0, 0, SARA_SYNTHETIC_MAGIC)
        return True

    def mouse_up(self, button: str = "left") -> bool:
        self._held_buttons.discard(button)
        self._record("mouse_up", button=button)
        if self.dry_run:
            return True
        flags = {"left": 0x0004, "right": 0x0010, "middle": 0x0040}.get(button, 0x0004)
        ctypes.windll.user32.mouse_event(flags, 0, 0, 0, SARA_SYNTHETIC_MAGIC)
        return True

    def click(self, x: int, y: int, button: str = "left", settle_ms: int = 20) -> bool:
        self.move(x, y)
        if settle_ms > 0 and not self.dry_run:
            time.sleep(settle_ms / 1000.0)
        self.mouse_down(button)
        self.mouse_up(button)
        return True

    def double_click(self, x: int, y: int) -> bool:
        self.click(x, y, "left")
        self.click(x, y, "left", settle_ms=0)
        return True

    def scroll(self, dx: int = 0, dy: int = 0) -> bool:
        self._record("scroll", dx=dx, dy=dy)
        if self.dry_run:
            return True
        if dy:
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, int(-dy), SARA_SYNTHETIC_MAGIC)
        if dx:
            ctypes.windll.user32.mouse_event(0x1000, 0, 0, int(dx), SARA_SYNTHETIC_MAGIC)
        return True

    def key_down(self, key: str) -> bool:
        k = key.strip().upper()
        self._held_keys.add(k)
        self._record("key_down", key=k)
        if self.dry_run:
            return True
        vk = VK_MAP.get(k, ord(k[0]) if len(k) == 1 else 0)
        if vk:
            ctypes.windll.user32.keybd_event(vk, 0, 0, SARA_SYNTHETIC_MAGIC)
        return bool(vk)

    def key_up(self, key: str) -> bool:
        k = key.strip().upper()
        self._held_keys.discard(k)
        self._record("key_up", key=k)
        if self.dry_run:
            return True
        vk = VK_MAP.get(k, ord(k[0]) if len(k) == 1 else 0)
        if vk:
            ctypes.windll.user32.keybd_event(vk, 0, 0x0002, SARA_SYNTHETIC_MAGIC)
        return bool(vk)

    def press(self, key: str) -> bool:
        self.key_down(key)
        return self.key_up(key)

    def hotkey(self, keys: list[str]) -> bool:
        for k in keys:
            self.key_down(k)
        for k in reversed(keys):
            self.key_up(k)
        return True

    def type_text(self, text: str) -> bool:
        self._record("type_text", text=text)
        if self.dry_run:
            return True
        # Win32 Unicode SendInput loop for full ASCII + Hindi/Unicode support
        for ch in text:
            code = ord(ch)
            # KEYEVENTF_UNICODE = 0x0004, KEYEVENTF_KEYUP = 0x0002
            ctypes.windll.user32.keybd_event(0, code, 0x0004, SARA_SYNTHETIC_MAGIC)
            ctypes.windll.user32.keybd_event(0, code, 0x0006, SARA_SYNTHETIC_MAGIC)
        return True


    def drag(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        button: str = "left",
        steps: int = 20,
        step_delay_ms: float = 5.0,
    ) -> bool:
        """Smoothly drag from (x1, y1) to (x2, y2) in physical screen pixels."""
        n = max(2, int(steps))
        pts = [
            (
                int(round(x1 + (x2 - x1) * (i / float(n)))),
                int(round(y1 + (y2 - y1) * (i / float(n)))),
            )
            for i in range(n + 1)
        ]
        return self.draw_path(pts, button=button, step_delay_ms=step_delay_ms)

    def draw_path(
        self,
        points: list[tuple[int, int]],
        button: str = "left",
        step_delay_ms: float = 5.0,
    ) -> bool:
        """Hold mouse button and trace a multi-point stroke safely (for MS Paint / drawing)."""
        if not points or len(points) < 2:
            return False
        delay_s = max(0.0, float(step_delay_ms) / 1000.0)
        x0, y0 = int(points[0][0]), int(points[0][1])
        self.move(x0, y0)
        if not self.dry_run and delay_s > 0:
            time.sleep(0.012)
        self.mouse_down(button=button)
        try:
            for (px, py) in points[1:]:
                self.move(int(px), int(py))
                if not self.dry_run and delay_s > 0:
                    time.sleep(delay_s)
        finally:
            self.mouse_up(button=button)
            if not self.dry_run and delay_s > 0:
                time.sleep(0.01)
        return True

    def release_all_inputs(self) -> None:
        """Guarantee no mouse buttons or keys remain stuck after cancel or error."""
        for btn in list(self._held_buttons):
            self.mouse_up(btn)
        for k in list(self._held_keys):
            self.key_up(k)
