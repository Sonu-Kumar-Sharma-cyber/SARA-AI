"""Bounded screenshot history ring buffer with transform metadata."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from .coordinate_mapper import FrameTransform


@dataclass
class FrameRecord:
    frame_id: int
    timestamp: float
    transform: FrameTransform
    dhash: int
    jpeg_bytes: bytes
    reason: str = "delta"


class ScreenshotHistory:
    def __init__(self, maxlen: int = 20) -> None:
        self._buf: deque[FrameRecord] = deque(maxlen=max(1, maxlen))
        self._next_id = 1

    def push(
        self,
        transform: FrameTransform,
        dhash: int,
        jpeg_bytes: bytes,
        reason: str = "delta",
    ) -> FrameRecord:
        rec = FrameRecord(
            frame_id=self._next_id,
            timestamp=time.time(),
            transform=transform,
            dhash=dhash,
            jpeg_bytes=jpeg_bytes,
            reason=reason,
        )
        self._next_id += 1
        self._buf.append(rec)
        return rec

    def latest(self) -> FrameRecord | None:
        return self._buf[-1] if self._buf else None

    def all_records(self) -> list[FrameRecord]:
        return list(self._buf)

    def clear(self) -> None:
        self._buf.clear()
