"""Configurable STT adapter checking actual installed local engines (Parakeet, Faster-Whisper, Whisper)."""
from __future__ import annotations

import importlib.util


class SpeechToTextEngine:
    def available_local_engines(self) -> list[str]:
        engines = []
        if importlib.util.find_spec("onnx_asr") is not None:
            engines.append("parakeet")
        if importlib.util.find_spec("faster_whisper") is not None:
            engines.append("faster-whisper")
        if importlib.util.find_spec("whisper") is not None:
            engines.append("whisper")
        return engines

    def status(self) -> dict[str, object]:
        avail = self.available_local_engines()
        return {
            "languages": ["hi", "en", "hinglish"],
            "local_engines_installed": avail,
            "ready": bool(avail),
        }
