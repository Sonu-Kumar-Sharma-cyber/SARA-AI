"""Smart Windows targeting with UIA -> Foreground Win32 SendInput fallback and elevation detection."""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    process_name: str
    uia_supported: bool = True
    is_elevated: bool = False


@dataclass(frozen=True)
class WindowTargetResult:
    ok: bool
    strategy: str  # uia | foreground_sendinput | elevation_blocked | not_found | ask_user
    window: WindowInfo | None
    message: str
    requires_elevation_restart: bool = False


class WindowManager:
    """Replaces fatal 'Unsupported window target' with a full UIA -> Foreground -> Retry pipeline."""

    def __init__(
        self,
        window_finder: Callable[[str], WindowInfo | None] | None = None,
        is_current_process_elevated: bool | None = None,
    ) -> None:
        self._window_finder = window_finder
        self._current_elevated = is_current_process_elevated

    def is_sara_elevated(self) -> bool:
        if self._current_elevated is not None:
            return self._current_elevated
        if sys.platform != "win32":
            return False
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def find_window(self, query: str) -> WindowInfo | None:
        if self._window_finder is not None:
            return self._window_finder(query)
        if sys.platform != "win32":
            return None
        needle = query.strip().lower()
        found: list[WindowInfo] = []
        user32 = ctypes.windll.user32

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if needle in title.lower():
                found.append(WindowInfo(hwnd=int(hwnd), title=title, process_name=""))
                return False
            return True

        user32.EnumWindows(_enum_cb, 0)
        return found[0] if found else None

    def bring_to_foreground(self, window: WindowInfo) -> bool:
        if sys.platform != "win32" or window.hwnd <= 0:
            return True
        try:
            user32 = ctypes.windll.user32
            user32.ShowWindow(window.hwnd, 9)  # SW_RESTORE
            return bool(user32.SetForegroundWindow(window.hwnd))
        except Exception:
            return False

    def execute_on_target(
        self,
        query: str,
        uia_action: Callable[[WindowInfo], bool] | None = None,
        foreground_action: Callable[[WindowInfo], bool] | None = None,
        verify_fn: Callable[[WindowInfo], bool] | None = None,
        max_retries: int = 1,
    ) -> WindowTargetResult:
        """Execute UIA when supported; fall back cleanly to foreground Win32 SendInput + verify."""
        win = self.find_window(query)
        if win is None:
            return WindowTargetResult(
                ok=False,
                strategy="not_found",
                window=None,
                message=f"No open window matching '{query}' was found.",
            )

        # Elevation / integrity-level guard: never bypass UAC or pretend input worked
        if win.is_elevated and not self.is_sara_elevated():
            return WindowTargetResult(
                ok=False,
                strategy="elevation_blocked",
                window=win,
                message=(
                    f"'{win.title}' is running as Administrator, while SARA is running at standard privilege. "
                    "Windows blocks input to elevated windows. Restart SARA as Administrator if you want to control it."
                ),
                requires_elevation_restart=True,
            )

        # Path 1: UI Automation when supported
        if win.uia_supported and uia_action is not None:
            try:
                if uia_action(win):
                    if verify_fn is None or verify_fn(win):
                        return WindowTargetResult(True, "uia", win, f"Executed via UIA on '{win.title}'")
            except Exception:
                # Failed UIA never terminates the task fatally — fall through to foreground SendInput
                pass

        # Path 2: Foreground + Win32 SendInput + Verify + Retry
        for attempt in range(max_retries + 1):
            self.bring_to_foreground(win)
            if foreground_action is not None:
                try:
                    acted = foreground_action(win)
                    if acted and (verify_fn is None or verify_fn(win)):
                        return WindowTargetResult(
                            True,
                            "foreground_sendinput",
                            win,
                            f"Executed via foreground Win32 SendInput on '{win.title}' (attempt {attempt + 1})",
                        )
                except Exception:
                    continue

        return WindowTargetResult(
            ok=False,
            strategy="ask_user",
            window=win,
            message=f"Could not verify action on '{win.title}' after foreground fallback and retry. Please check the window.",
        )
