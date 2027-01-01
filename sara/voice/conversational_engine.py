"""SARA v8.0 Next-Level Voice & Conversational Feel:
1. Adaptive Tone & Frustration-Aware Pacing
2. Custom Phonetic & Personal Vocabulary Dictionary (Hinglish + Technical terms)
3. Voice-Only Hands-Free Mode (Screen-Off / Distance Control)
4. Spatial Micro-Soundscape & Media Ducking Mixer
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ToneProfile:
    style: str  # crisp_morning | balanced_day | soft_night | direct_debug
    tts_speed: float
    max_sentences: int
    system_hint: str


class AdaptiveToneEngine:
    """Adjusts SARA's pacing and conciseness by time-of-day and user frustration cues."""

    _FRUSTRATION_RE = re.compile(r"\b(again|still failing|not working|phir se|bekar|stuck|error hi aa raha|wtf|yaar)\b", re.I)

    def select_tone(self, user_text: str, *, local_hour: int = 12) -> ToneProfile:
        if self._FRUSTRATION_RE.search(user_text or ""):
            return ToneProfile(
                style="direct_debug",
                tts_speed=1.02,
                max_sentences=3,
                system_hint="Skip pleasantries; give the exact direct fix first.",
            )
        if local_hour >= 23 or local_hour < 6:
            return ToneProfile(
                style="soft_night",
                tts_speed=0.92,
                max_sentences=2,
                system_hint="Keep tone calm, soft, and concise for late-night focus.",
            )
        if 6 <= local_hour < 11:
            return ToneProfile(
                style="crisp_morning",
                tts_speed=1.05,
                max_sentences=3,
                system_hint="Crisp, energetic, structured morning briefing style.",
            )
        return ToneProfile(
            style="balanced_day",
            tts_speed=1.0,
            max_sentences=4,
            system_hint="Warm, concise Hinglish/English peer tone.",
        )


class PersonalVocabularyDictionary:
    """Editable phonetic correction table so STT preserves Hinglish & technical terms accurately."""

    DEFAULT_CORRECTIONS: dict[str, str] = {
        "jay dee bee see": "JDBC",
        "j d b c": "JDBC",
        "bee see a": "BCA",
        "b c a": "BCA",
        "var cell": "Vercel",
        "ver sell": "Vercel",
        "vs coat": "VS Code",
        "kolo": "kholo",
        "chalo": "chalao",
        "sarah": "SARA",
    }

    def __init__(self, store_path: str | Path | None = None) -> None:
        self._store_path = Path(store_path) if store_path else None
        self._map: dict[str, str] = dict(self.DEFAULT_CORRECTIONS)
        if self._store_path and self._store_path.exists():
            self._map.update(json.loads(self._store_path.read_text(encoding="utf-8")))

    def add_term(self, heard_variant: str, canonical: str) -> None:
        k = (heard_variant or "").strip().lower()
        v = (canonical or "").strip()
        if not k or not v:
            raise ValueError("Both heard_variant and canonical term are required.")
        self._map[k] = v
        if self._store_path:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            self._store_path.write_text(json.dumps(self._map, indent=2, ensure_ascii=False), encoding="utf-8")

    def normalize(self, transcript: str) -> str:
        out = transcript or ""
        for heard, canonical in sorted(self._map.items(), key=lambda kv: len(kv[0]), reverse=True):
            out = re.sub(rf"(?i)\b{re.escape(heard)}\b", canonical, out)
        return out


class HandsFreeVoiceController:
    """Screen-off / distance voice mode that handles media, volume, timers without opening overlays."""

    def __init__(self) -> None:
        self.enabled = False
        self.active_timers: list[dict[str, Any]] = []

    def handle_command(self, utterance: str) -> dict[str, Any]:
        low = (utterance or "").strip().lower()
        if any(k in low for k in ("pause music", "gaana roko", "pause")):
            return {"handled": True, "action": "media.pause", "overlay_suppressed": True, "spoken": "Music paused."}
        if any(k in low for k in ("next song", "agla gaana", "next track")):
            return {"handled": True, "action": "media.next", "overlay_suppressed": True, "spoken": "Next track."}
        m_vol = re.search(r"volume\s+(\d{1,3})", low)
        if m_vol:
            lvl = max(0, min(100, int(m_vol.group(1))))
            return {"handled": True, "action": "volume.set", "level": lvl, "overlay_suppressed": True, "spoken": f"Volume {lvl}%."}
        m_timer = re.search(r"timer\s+(?:for\s+)?(\d{1,3})\s*(min|minute|sec|second)", low)
        if m_timer:
            qty = int(m_timer.group(1))
            unit = "minutes" if m_timer.group(2).startswith("min") else "seconds"
            self.active_timers.append({"qty": qty, "unit": unit})
            return {"handled": True, "action": "timer.set", "qty": qty, "unit": unit, "overlay_suppressed": True, "spoken": f"{qty} {unit} ka timer set kar diya."}
        return {"handled": False, "overlay_suppressed": self.enabled}


class SpatialSoundscapeMixer:
    """Volume-normalized micro-soundscape with gentle media ducking during SARA cues."""

    CUE_PROFILES: dict[str, dict[str, Any]] = {
        "wake": {"wav": "wake.wav", "gain": 0.45, "duck_media_to": 0.35},
        "thinking": {"wav": "tick.wav", "gain": 0.25, "duck_media_to": 0.6},
        "approval": {"wav": "warn.wav", "gain": 0.55, "duck_media_to": 0.25},
        "verified": {"wav": "done.wav", "gain": 0.48, "duck_media_to": 0.4},
        "error": {"wav": "error.wav", "gain": 0.52, "duck_media_to": 0.3},
    }

    def __init__(self) -> None:
        self.media_volume_scale = 1.0

    def plan_cue(self, state: str, *, quiet_mode: bool = False) -> dict[str, Any]:
        if quiet_mode:
            return {"play": False, "reason": "quiet_mode", "media_volume_scale": 1.0}
        prof = self.CUE_PROFILES.get(state, self.CUE_PROFILES["wake"])
        self.media_volume_scale = prof["duck_media_to"]
        return {"play": True, **prof, "restore_media_to": 1.0}

    def restore_media_volume(self) -> float:
        self.media_volume_scale = 1.0
        return self.media_volume_scale
