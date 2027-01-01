"""SARA v7.0 Gemini Live Native Audio Adapter with Quota Guard & Truthful Fallback.

Supports real-time bidirectional voice sessions when a valid GEMINI_API_KEY,
network access, and daily INR 0 quota are available; transparently falls back to
the local/ElevenLabs STT->TTS chain without silent paid escalation.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable

from sara.security.guardian_ledger import SaraGuardianLedger


@dataclass(frozen=True)
class LiveVoiceConfig:
    model_id: str = "gemini-2.5-flash-native-audio-preview"
    languages: tuple[str, ...] = ("hi-IN", "en-IN", "en-US")
    barge_in_enabled: bool = True
    sample_rate_hz: int = 16000
    system_instruction: str = (
        "You are SARA, a helpful Windows desktop assistant. "
        "Converse naturally in Hindi, English, and Hinglish while preserving code identifiers and paths."
    )


@dataclass(frozen=True)
class LiveSessionStatus:
    mode: str  # "gemini_live" | "fallback_stt_tts"
    connected: bool
    provider: str
    model_id: str
    reason: str
    barge_in_ready: bool


class GeminiLiveAudioAdapter:
    """Manages Gemini Live native-audio sessions with explicit quota & fallback guarantees."""

    def __init__(
        self,
        config: LiveVoiceConfig | None = None,
        *,
        guardian: SaraGuardianLedger | None = None,
        transport_factory: Callable[[str, LiveVoiceConfig], Any] | None = None,
    ) -> None:
        self.config = config or LiveVoiceConfig(
            model_id=os.environ.get("SARA_LIVE_MODEL", LiveVoiceConfig.model_id)
        )
        self.guardian = guardian
        self._transport_factory = transport_factory
        self._session: Any = None
        self._interrupted = False

    def connect(self, *, api_key: str | None = None, online: bool = True) -> LiveSessionStatus:
        key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        if not online:
            return LiveSessionStatus(
                mode="fallback_stt_tts",
                connected=False,
                provider="local_voice",
                model_id="whisper+piper",
                reason="Offline: using local STT/TTS fallback.",
                barge_in_ready=True,
            )
        if not key or len(key) < 10:
            return LiveSessionStatus(
                mode="fallback_stt_tts",
                connected=False,
                provider="local_voice",
                model_id="whisper+piper",
                reason="GEMINI_API_KEY not configured: using local/ElevenLabs fallback.",
                barge_in_ready=True,
            )
        if self.guardian is not None:
            allowed, used, limit = self.guardian.consume_provider_quota("gemini_live")
            if not allowed:
                return LiveSessionStatus(
                    mode="fallback_stt_tts",
                    connected=False,
                    provider="local_voice",
                    model_id="whisper+piper",
                    reason=f"Daily INR 0 quota cap reached ({used}/{limit}): switched to local fallback.",
                    barge_in_ready=True,
                )

        if self._transport_factory is not None:
            try:
                self._session = self._transport_factory(key, self.config)
            except Exception as exc:
                return LiveSessionStatus(
                    mode="fallback_stt_tts",
                    connected=False,
                    provider="local_voice",
                    model_id="whisper+piper",
                    reason=f"Gemini Live transport error ({exc}): switched to fallback.",
                    barge_in_ready=True,
                )

        self._interrupted = False
        return LiveSessionStatus(
            mode="gemini_live",
            connected=True,
            provider="google_gemini_live",
            model_id=self.config.model_id,
            reason="Gemini Live native-audio session ready.",
            barge_in_ready=self.config.barge_in_enabled,
        )

    def interrupt(self) -> bool:
        """Immediately signal barge-in to stop active audio playback."""
        self._interrupted = True
        if self._session is not None and hasattr(self._session, "cancel_turn"):
            self._session.cancel_turn()
        return True

    @property
    def interrupted(self) -> bool:
        return self._interrupted

    def close(self) -> None:
        if self._session is not None and hasattr(self._session, "close"):
            self._session.close()
        self._session = None
