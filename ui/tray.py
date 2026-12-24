"""System tray controller wiring Show/Hide, Pause/Resume, and Quit SARA."""
from __future__ import annotations

from typing import Callable


class TrayController:
    def __init__(
        self,
        on_show: Callable[[], None] | None = None,
        on_pause: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self._on_show = on_show
        self._on_pause = on_pause
        self._on_quit = on_quit
        self.active = False

    def start(self) -> None:
        self.active = True

    def trigger_show(self) -> None:
        if self._on_show:
            self._on_show()

    def trigger_pause(self) -> None:
        if self._on_pause:
            self._on_pause()

    def trigger_quit(self) -> None:
        self.active = False
        if self._on_quit:
            self._on_quit()
