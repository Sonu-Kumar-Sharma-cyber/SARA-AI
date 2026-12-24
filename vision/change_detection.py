"""Fast perceptual hashing (dHash) and pixel-delta frame change detection."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Tuple

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class FrameDiffResult:
    changed: bool
    hamming_distance: int
    pixel_delta: float
    dhash: int
    elapsed_ms: float


class ChangeDetector:
    """Detects meaningful visual screen changes in <100 ms to avoid uploading identical frames."""

    def __init__(
        self,
        hamming_threshold: int = 4,
        pixel_delta_threshold: float = 0.015,
    ) -> None:
        self.hamming_threshold = hamming_threshold
        self.pixel_delta_threshold = pixel_delta_threshold
        self._last_hash: int | None = None
        self._last_thumb: np.ndarray | None = None

    @staticmethod
    def compute_dhash(image: Image.Image, hash_size: int = 8) -> int:
        gray = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
        arr = np.asarray(gray, dtype=np.int16)
        diff = arr[:, 1:] > arr[:, :-1]
        bits = 0
        for val in diff.flatten():
            bits = (bits << 1) | int(val)
        return bits

    @staticmethod
    def _thumbnail_array(image: Image.Image) -> np.ndarray:
        thumb = image.convert("L").resize((64, 36), Image.Resampling.BILINEAR)
        return np.asarray(thumb, dtype=np.float32) / 255.0

    def compare(
        self,
        image: Image.Image,
        roi: Tuple[int, int, int, int] | None = None,
        force: bool = False,
    ) -> FrameDiffResult:
        t0 = time.perf_counter()
        target = image.crop(roi) if roi else image
        cur_hash = self.compute_dhash(target)
        cur_thumb = self._thumbnail_array(target)

        if self._last_hash is None or self._last_thumb is None:
            self._last_hash = cur_hash
            self._last_thumb = cur_thumb
            elapsed = (time.perf_counter() - t0) * 1000.0
            return FrameDiffResult(True, 64, 1.0, cur_hash, round(elapsed, 3))

        hamming = (cur_hash ^ self._last_hash).bit_count()
        pixel_delta = float(np.mean(np.abs(cur_thumb - self._last_thumb)))
        changed = force or (hamming >= self.hamming_threshold) or (pixel_delta >= self.pixel_delta_threshold)

        if changed:
            self._last_hash = cur_hash
            self._last_thumb = cur_thumb

        elapsed = (time.perf_counter() - t0) * 1000.0
        return FrameDiffResult(changed, hamming, round(pixel_delta, 5), cur_hash, round(elapsed, 3))

    def reset(self) -> None:
        self._last_hash = None
        self._last_thumb = None
