"""Layer 1 — Ultra-Low Latency Streaming Voice Primitives & Hardware Auto-Tuner.

Includes:
- PreRollRingBuffer: zero-copy fixed-capacity PCM ring buffer (300-500ms pre-roll so
  first syllable after wake word is never clipped).
- AdaptiveEndpointer: 150-250ms fast endpoint for complete short commands vs 550-800ms
  patience window for mid-clause / trailing-connector utterances.
- TokenStabilityTracker: LocalAgreement prefix locking + mid-sentence revision detection
  ("Open Chrome... nahi, Edge kholo").
- HardwareAutoTuner: detects CPU cores/RAM/CUDA and chooses optimal INT8 profile for
  i3-5005U (2C/4T, 8GB RAM, no CUDA).
"""
from __future__ import annotations

import collections
import os
import re
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple


TRAILING_INCOMPLETE_RE = re.compile(
    r"(?:\b(?:and|aur|phir|then|for|to|about|with|in|on|open|launch|search|kholo\s+aur)\s*$)",
    re.IGNORECASE,
)
REVISION_MARKER_RE = re.compile(
    r"\b(?:nahi|nahin|no|wait|actually|sorry|cancel\s+that|instead|matlab)\b",
    re.IGNORECASE,
)


class PreRollRingBuffer:
    """Fixed-capacity PCM audio frame ring buffer keeping the last N ms before wake."""

    def __init__(self, sample_rate: int = 16000, frame_ms: int = 20, preroll_ms: int = 400) -> None:
        self.sample_rate = sample_rate
        self.frame_ms = max(10, int(frame_ms))
        self.preroll_ms = max(200, int(preroll_ms))
        self.max_frames = max(1, self.preroll_ms // self.frame_ms)
        self._buf: Deque[bytes] = collections.deque(maxlen=self.max_frames)

    def push(self, pcm_frame: bytes) -> None:
        self._buf.append(pcm_frame)

    def snapshot(self) -> bytes:
        return b"".join(self._buf)

    def clear(self) -> None:
        self._buf.clear()

    @property
    def buffered_ms(self) -> int:
        return len(self._buf) * self.frame_ms


class AdaptiveEndpointer:
    """Adaptive VAD + semantic completeness endpoint detector."""

    def __init__(
        self,
        fast_endpoint_ms: int = 200,
        extended_patience_ms: int = 680,
    ) -> None:
        self.fast_endpoint_ms = max(150, min(300, int(fast_endpoint_ms)))
        self.extended_patience_ms = max(500, min(900, int(extended_patience_ms)))

    def required_silence_ms(self, partial_text: str, is_complete_tier1: bool = False) -> int:
        txt = (partial_text or "").strip()
        if not txt:
            return self.extended_patience_ms
        if TRAILING_INCOMPLETE_RE.search(txt):
            return self.extended_patience_ms
        if is_complete_tier1 and len(txt.split()) <= 5:
            return self.fast_endpoint_ms
        return 360

    def should_endpoint(self, silence_ms: float, partial_text: str, is_complete_tier1: bool = False) -> bool:
        return float(silence_ms) >= float(self.required_silence_ms(partial_text, is_complete_tier1))


@dataclass
class StabilityUpdate:
    locked_tokens: List[str]
    tentative_tokens: List[str]
    revision_detected: bool
    revised_clause: str
    stable_text: str


class TokenStabilityTracker:
    """LocalAgreement token stability window + live correction/revision detector."""

    def __init__(self, agreement_window: int = 2) -> None:
        self.agreement_window = max(2, int(agreement_window))
        self._history: List[List[str]] = []
        self._locked: List[str] = []

    def reset(self) -> None:
        self._history.clear()
        self._locked.clear()

    def update(self, partial_text: str) -> StabilityUpdate:
        raw = (partial_text or "").strip()
        # Check for mid-sentence correction ("Open Chrome... nahi, Edge kholo")
        rev_match = None
        for m in REVISION_MARKER_RE.finditer(raw):
            rev_match = m
        if rev_match is not None:
            after = raw[rev_match.end() :].strip(" ,.-!?")
            if after:
                # Reset locked prefix to the corrected clause!
                tokens = after.split()
                self._history = [tokens]
                self._locked = list(tokens)
                return StabilityUpdate(
                    locked_tokens=list(self._locked),
                    tentative_tokens=[],
                    revision_detected=True,
                    revised_clause=after,
                    stable_text=after,
                )

        tokens = raw.split()
        self._history.append(tokens)
        if len(self._history) > self.agreement_window:
            self._history = self._history[-self.agreement_window :]

        if len(self._history) >= self.agreement_window:
            # Longest common prefix across the agreement window
            min_len = min(len(h) for h in self._history)
            lcp: List[str] = []
            for i in range(min_len):
                tok = self._history[0][i]
                if all(h[i].lower() == tok.lower() for h in self._history[1:]):
                    lcp.append(tok)
                else:
                    break
            if len(lcp) >= len(self._locked):
                self._locked = lcp

        tentative = tokens[len(self._locked) :]
        return StabilityUpdate(
            locked_tokens=list(self._locked),
            tentative_tokens=tentative,
            revision_detected=False,
            revised_clause="",
            stable_text=" ".join(self._locked),
        )


@dataclass(frozen=True)
class HardwareProfile:
    cpu_cores: int
    ram_gb: float
    has_cuda: bool
    stt_engine: str
    stt_compute_type: str
    max_workers: int
    vad_mode: str
    hud_low_perf: bool

    def to_dict(self) -> Dict[str, object]:
        return {
            "cpu_cores": self.cpu_cores,
            "ram_gb": round(self.ram_gb, 2),
            "has_cuda": self.has_cuda,
            "stt_engine": self.stt_engine,
            "stt_compute_type": self.stt_compute_type,
            "max_workers": self.max_workers,
            "vad_mode": self.vad_mode,
            "hud_low_perf": self.hud_low_perf,
        }


class HardwareAutoTuner:
    """Selects safe, zero-freeze STT/VAD/concurrency profile for i3-5005U / 8GB / No-CUDA."""

    @staticmethod
    def detect(
        *,
        cpu_cores: Optional[int] = None,
        ram_gb: Optional[float] = None,
        has_cuda: bool = False,
    ) -> HardwareProfile:
        cores = int(cpu_cores or os.cpu_count() or 2)
        if ram_gb is None:
            try:
                with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                    for line in fh:
                        if line.startswith("MemTotal:"):
                            ram_gb = int(line.split()[1]) / (1024.0 * 1024.0)
                            break
            except OSError:
                ram_gb = 8.0
        ram = float(ram_gb or 8.0)

        if not has_cuda and (cores <= 4 or ram <= 8.5):
            # Target profile: Intel Core i3-5005U (2C/4T, 8 GB DDR3, Intel HD 5500)
            return HardwareProfile(
                cpu_cores=cores,
                ram_gb=ram,
                has_cuda=False,
                stt_engine="sherpa-onnx-zipformer-int8 / faster-whisper-tiny-int8",
                stt_compute_type="int8",
                max_workers=2,
                vad_mode="webrtc-lightweight",
                hud_low_perf=True,
            )
        return HardwareProfile(
            cpu_cores=cores,
            ram_gb=ram,
            has_cuda=has_cuda,
            stt_engine="faster-whisper-small",
            stt_compute_type="float16" if has_cuda else "int8",
            max_workers=min(4, max(2, cores // 2)),
            vad_mode="silero-vad",
            hud_low_perf=False,
        )
