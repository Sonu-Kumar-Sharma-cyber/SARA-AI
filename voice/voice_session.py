"""Voice session lifecycle coordinating wake word, barge-in interruption, and TTS stop."""
from __future__ import annotations

from config.settings import SaraSettings
from .microphone import MicrophoneManager
from .stt import SpeechToTextEngine
from .tts import TextToSpeechEngine
from .wake_word import WakeWordDetector


class VoiceSession:
    def __init__(self, settings: SaraSettings) -> None:
        self.wake = WakeWordDetector()
        self.mic = MicrophoneManager()
        self.stt = SpeechToTextEngine()
        self.tts = TextToSpeechEngine(settings)
        self.active = False

    def handle_transcript(self, text: str) -> tuple[bool, str]:
        if self.tts.is_speaking:
            self.tts.stop()
        woke, cmd = self.wake.detect(text)
        return woke, cmd

    def shutdown(self) -> None:
        self.active = False
        self.tts.stop()
        self.mic.stop()
