"""Per-Monitor V2 DPI awareness and centralized image <-> physical screen coordinate mapping."""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
_DPI_CONFIGURED = False


def configure_dpi_awareness() -> tuple[bool, str]:
    """Configure SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) at startup."""
    global _DPI_CONFIGURED
    if sys.platform != "win32":
        return False, f"Non-Windows platform ({sys.platform}); DPI awareness not required."
    if _DPI_CONFIGURED:
        return True, "Already configured (PER_MONITOR_AWARE_V2)"
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
        ok = bool(user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))
        if ok:
            _DPI_CONFIGURED = True
            return True, "SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2) succeeded"
        # Fallback to SetProcessDpiAwareness(2)
        shcore = ctypes.windll.shcore
        hr = shcore.SetProcessDpiAwareness(2)
        if hr in (0, -2147024891):  # S_OK or E_ACCESSDENIED (already set)
            _DPI_CONFIGURED = True
            return True, "SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE) active"
        return False, f"DPI awareness call returned HRESULT={hr}"
    except Exception as exc:
        return False, f"DPI configuration error: {exc}"


@dataclass(frozen=True)
class MonitorRect:
    """Physical virtual-desktop rectangle of a monitor (supports negative offsets and rotation)."""
    left: int
    top: int
    width: int
    height: int
    dpi_scale: float = 1.0
    rotation_deg: int = 0  # 0, 90, 180, 270
    monitor_id: str = "primary"

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


@dataclass(frozen=True)
class CropRect:
    """Optional crop rectangle inside the original monitor capture before downscaling."""
    left: int
    top: int
    width: int
    height: int


@dataclass(frozen=True)
class FrameTransform:
    img_w: int
    img_h: int
    monitor_rect: MonitorRect
    crop_rect: CropRect | None = None


def _unrotate_normalized(u: float, v: float, rotation_deg: int) -> tuple[float, float]:
    rot = rotation_deg % 360
    if rot == 90:
        return v, 1.0 - u
    if rot == 180:
        return 1.0 - u, 1.0 - v
    if rot == 270:
        return 1.0 - v, u
    return u, v


def map_image_to_screen(
    x_img: float,
    y_img: float,
    img_w: int,
    img_h: int,
    monitor_rect: MonitorRect,
    crop_rect: CropRect | None = None,
) -> tuple[int, int]:
    """Centralized coordinate transformation from model/image pixels to physical virtual-desktop coordinates.

    Handles 100%-200%+ DPI scales, multi-monitor negative offsets, downscaled frames,
    cropped regions, and 0/90/180/270 degree monitor rotation.
    """
    if img_w <= 0 or img_h <= 0:
        raise ValueError(f"Invalid image dimensions: {img_w}x{img_h}")
    if monitor_rect.width <= 0 or monitor_rect.height <= 0:
        raise ValueError(f"Invalid monitor dimensions: {monitor_rect.width}x{monitor_rect.height}")

    cx = min(max(float(x_img), 0.0), float(img_w - 1))
    cy = min(max(float(y_img), 0.0), float(img_h - 1))

    # Normalized [0, 1] pixel-center coordinates inside the model frame
    u = (cx + 0.5) / float(img_w)
    v = (cy + 0.5) / float(img_h)
    u, v = _unrotate_normalized(u, v, monitor_rect.rotation_deg)

    if crop_rect is not None:
        base_left = monitor_rect.left + crop_rect.left
        base_top = monitor_rect.top + crop_rect.top
        span_w = crop_rect.width
        span_h = crop_rect.height
    else:
        base_left = monitor_rect.left
        base_top = monitor_rect.top
        span_w = monitor_rect.width
        span_h = monitor_rect.height

    screen_x = int(round(base_left + u * span_w))
    screen_y = int(round(base_top + v * span_h))

    # Clamp strictly within target monitor physical bounds
    screen_x = min(max(screen_x, monitor_rect.left), monitor_rect.right - 1)
    screen_y = min(max(screen_y, monitor_rect.top), monitor_rect.bottom - 1)
    return screen_x, screen_y


def map_screen_to_image(
    screen_x: int,
    screen_y: int,
    img_w: int,
    img_h: int,
    monitor_rect: MonitorRect,
) -> tuple[int, int] | None:
    """Inverse mapping from physical screen coordinates back to downscaled image coordinates."""
    if not (monitor_rect.left <= screen_x < monitor_rect.right and monitor_rect.top <= screen_y < monitor_rect.bottom):
        return None
    u = (screen_x - monitor_rect.left) / float(monitor_rect.width)
    v = (screen_y - monitor_rect.top) / float(monitor_rect.height)
    ix = min(max(int(u * img_w), 0), img_w - 1)
    iy = min(max(int(v * img_h), 0), img_h - 1)
    return ix, iy
