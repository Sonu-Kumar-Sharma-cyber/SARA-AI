"""SARA Precision Action Verifier, Idempotency Guard & Context Compactor.

Adapted from NVIDIA-Labs Open Computer Agent (NOCA, Apache-2.0) reliability patterns.
"""

from __future__ import annotations

import time
from io import BytesIO
from threading import RLock
from typing import Any, Dict, List, Optional

from PIL import Image, ImageChops, ImageStat


class SaraIdempotencyGuard:
    """Bounded in-memory guard preventing accidental duplicate desktop/file mutations."""

    def __init__(self, *, max_entries: int = 256, ttl_seconds: float = 30.0) -> None:
        self._max = max_entries
        self._ttl = ttl_seconds
        self._lock = RLock()
        self._store: Dict[str, tuple[float, Dict[str, Any]]] = {}

    def _prune(self, now: float) -> None:
        expired = [k for k, (ts, _) in self._store.items() if now - ts > self._ttl]
        for k in expired:
            self._store.pop(k, None)
        while len(self._store) > self._max:
            oldest = next(iter(self._store))
            self._store.pop(oldest, None)

    def check_or_record(self, action_key: str, result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            if action_key in self._store:
                _, cached = self._store[action_key]
                return {"duplicate": True, "replayed": True, "result": cached}
            if result is not None:
                self._store[action_key] = (now, result)
            return {"duplicate": False, "replayed": False, "result": result}


def verify_visual_effect(
    before_bytes: bytes | Image.Image,
    after_bytes: bytes | Image.Image,
    *,
    change_threshold: float = 1.2,
) -> Dict[str, Any]:
    """Compare before/after screenshots to confirm an action produced a visual change."""
    b_img = before_bytes if isinstance(before_bytes, Image.Image) else Image.open(BytesIO(before_bytes))
    a_img = after_bytes if isinstance(after_bytes, Image.Image) else Image.open(BytesIO(after_bytes))
    b_small = b_img.convert("RGB").resize((160, 90))
    a_small = a_img.convert("RGB").resize((160, 90))
    diff = ImageChops.difference(b_small, a_small)
    mean_diff = sum(ImageStat.Stat(diff).mean) / 3.0
    changed = mean_diff >= change_threshold
    return {
        "ok": True,
        "changed": changed,
        "mean_pixel_delta": round(mean_diff, 3),
        "threshold": change_threshold,
    }


def compact_step_history(steps: List[Dict[str, Any]], *, keep_recent: int = 8) -> List[Dict[str, Any]]:
    """Compact older autonomous steps while preserving the initial goal and recent turns."""
    if len(steps) <= keep_recent + 1:
        return list(steps)
    head = steps[0]
    middle = steps[1:-keep_recent]
    tail = steps[-keep_recent:]
    summary = {
        "compacted": True,
        "compacted_count": len(middle),
        "summary": f"Compacted {len(middle)} earlier completed steps to keep latency fast.",
    }
    return [head, summary, *tail]
