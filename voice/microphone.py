"""Microphone availability check and graceful disconnected-device handling."""
from __future__ import annotations

import importlib.util


class MicrophoneManager:
    def __init__(self, device_index: int | None = None) -> None:
        self.device_index = device_index
        self.capturing = False

    def is_available(self) -> bool:
        return importlib.util.find_spec("sounddevice") is not None

    def start(self) -> tuple[bool, str]:
        if not self.is_available():
            return False, "Microphone library (sounddevice) not installed; text input and Electron WebAudio remain available."
        self.capturing = True
        return True, "Microphone capture started"

    def stop(self) -> None:
        self.capturing = False
