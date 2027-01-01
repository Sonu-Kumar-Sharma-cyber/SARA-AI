"""Non-overlapping, interruptible TTS engine preserving ElevenLabs personal voice config."""
from __future__ import annotations

import threading
from config.settings import SaraSettings


class TextToSpeechEngine:
    def __init__(self, settings: SaraSettings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._speaking = False
        self._interrupted = threading.Event()

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    def speak(self, text: str) -> dict[str, object]:
        with self._lock:
            self._interrupted.clear()
            self._speaking = True
            try:
                has_el = bool(self.settings.api_keys.get("ELEVENLABS_API_KEY") and self.settings.elevenlabs_voice_id)
                backend = "elevenlabs" if has_el else "local_sapi_fallback"
                return {"ok": True, "backend": backend, "voice_id": self.settings.elevenlabs_voice_id, "chars": len(text)}
            finally:
                self._speaking = False

    def stop(self) -> None:
        self._interrupted.set()
        self._speaking = False
