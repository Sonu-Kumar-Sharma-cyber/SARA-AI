"""SARA vision: DPI coordinate mapping, change-gated capture, UIA scanner, SoM grounding, and history."""
from .coordinate_mapper import (
    MonitorRect,
    CropRect,
    FrameTransform,
    configure_dpi_awareness,
    map_image_to_screen,
    map_screen_to_image,
)
from .change_detection import ChangeDetector, FrameDiffResult
from .screenshot_history import ScreenshotHistory, FrameRecord
from .screen_capture import ScreenCapturer
from .element_detection import UIElement, SetOfMarkOverlay, WindowsUIAScanner, format_element_table
from .screen_grounding import GroundingEngine, GroundingTarget, GroundingResult

__all__ = [
    "MonitorRect",
    "CropRect",
    "FrameTransform",
    "configure_dpi_awareness",
    "map_image_to_screen",
    "map_screen_to_image",
    "ChangeDetector",
    "FrameDiffResult",
    "ScreenshotHistory",
    "FrameRecord",
    "ScreenCapturer",
    "UIElement",
    "SetOfMarkOverlay",
    "WindowsUIAScanner",
    "format_element_table",
    "GroundingEngine",
    "GroundingTarget",
    "GroundingResult",
]
