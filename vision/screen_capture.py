"""Change-gated, downscaled screen capture with throttling and HUD exclusion."""
from __future__ import annotations

import io
import time
from typing import Callable

from PIL import Image

from .change_detection import ChangeDetector
from .coordinate_mapper import FrameTransform, MonitorRect, configure_dpi_awareness
from .screenshot_history import FrameRecord, ScreenshotHistory


class ScreenCapturer:
    """Captures downscaled frames only when the screen changes or verification is requested."""

    def __init__(
        self,
        max_width: int = 1280,
        jpeg_quality: int = 80,
        min_interval_ms: int = 200,
        exclude_hud: bool = True,
        frame_provider: Callable[[], tuple[Image.Image, MonitorRect]] | None = None,
    ) -> None:
        self.max_width = max_width
        self.jpeg_quality = max(30, min(95, jpeg_quality))
        self.min_interval_ms = max(0, min_interval_ms)
        self.exclude_hud = exclude_hud
        self._frame_provider = frame_provider
        self.detector = ChangeDetector()
        self.history = ScreenshotHistory()
        self._last_capture_ts = 0.0
        self.dpi_aware, _ = configure_dpi_awareness()

    def _capture_raw(self) -> tuple[Image.Image, MonitorRect]:
        if self._frame_provider is not None:
            return self._frame_provider()
        try:
            import mss  # type: ignore
            with mss.mss() as sct:
                mon = sct.monitors[1]
                raw = sct.grab(mon)
                img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
                rect = MonitorRect(
                    left=int(mon["left"]),
                    top=int(mon["top"]),
                    width=int(mon["width"]),
                    height=int(mon["height"]),
                )
                return img, rect
        except Exception as exc:
            raise RuntimeError(f"Live screen capture unavailable in this environment: {exc}") from exc

    def capture_if_changed(
        self,
        force: bool = False,
        reason: str = "delta",
        roi: tuple[int, int, int, int] | None = None,
    ) -> FrameRecord | None:
        now = time.monotonic()
        if not force and self.min_interval_ms > 0:
            if (now - self._last_capture_ts) * 1000.0 < self.min_interval_ms:
                return None

        img, rect = self._capture_raw()
        self._last_capture_ts = now

        if img.width > self.max_width:
            scale = self.max_width / float(img.width)
            new_h = max(1, int(round(img.height * scale)))
            img = img.resize((self.max_width, new_h), Image.Resampling.LANCZOS)

        diff = self.detector.compare(img, roi=roi, force=force)
        if not diff.changed:
            return None

        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=self.jpeg_quality, optimize=True)
        transform = FrameTransform(img_w=img.width, img_h=img.height, monitor_rect=rect)
        return self.history.push(transform=transform, dhash=diff.dhash, jpeg_bytes=buf.getvalue(), reason=reason)
