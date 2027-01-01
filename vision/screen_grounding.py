"""Hybrid visual grounding following SARA's strict targeting priority and confidence gating."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .coordinate_mapper import FrameTransform, map_image_to_screen
from .element_detection import UIElement


@dataclass(frozen=True)
class GroundingTarget:
    label: str = ""
    element_id: int | None = None
    image_x: float | None = None
    image_y: float | None = None
    destructive: bool = False


@dataclass(frozen=True)
class GroundingResult:
    ok: bool
    strategy: str  # uia | app_control | som | calibrated_pixel | refused
    screen_x: int | None = None
    screen_y: int | None = None
    confidence: float = 0.0
    element: UIElement | None = None
    reason: str = ""


class GroundingEngine:
    """Resolves UI targets in order: UIA -> App control -> Set-of-Mark -> Calibrated pixels."""

    def __init__(self, min_confidence: float = 0.65, destructive_min_confidence: float = 0.85) -> None:
        self.min_confidence = min_confidence
        self.destructive_min_confidence = destructive_min_confidence

    def resolve(
        self,
        target: GroundingTarget,
        elements: Sequence[UIElement],
        transform: FrameTransform | None = None,
    ) -> GroundingResult:
        threshold = self.destructive_min_confidence if target.destructive else self.min_confidence

        # 1. Exact UIA or verified application control match by element_id or label
        if target.element_id is not None:
            for el in elements:
                if el.element_id == target.element_id and el.bounds_valid:
                    if el.confidence < threshold:
                        return GroundingResult(False, "refused", confidence=el.confidence, reason="Confidence below threshold")
                    cx, cy = el.center
                    return GroundingResult(True, el.source, cx, cy, el.confidence, el, "Matched element ID")

        if target.label:
            needle = target.label.strip().lower()
            ranked = sorted(
                (el for el in elements if el.bounds_valid and needle in el.name.lower()),
                key=lambda e: (
                    0 if e.source == "uia" else 1 if e.source == "app_control" else 2,
                    0 if e.name.lower() == needle else 1,
                    -e.confidence,
                ),
            )
            if ranked:
                best = ranked[0]
                if best.confidence < threshold:
                    return GroundingResult(
                        False, "refused", confidence=best.confidence,
                        reason=f"Target '{target.label}' confidence {best.confidence:.2f} below {threshold:.2f}",
                    )
                cx, cy = best.center
                return GroundingResult(True, best.source, cx, cy, best.confidence, best, f"Matched {best.source} element '{best.name}'")

        # 2. Fallback to calibrated image coordinates
        if target.image_x is not None and target.image_y is not None and transform is not None:
            pixel_conf = 0.75 if not target.destructive else 0.70
            if pixel_conf < threshold:
                return GroundingResult(
                    False,
                    "refused",
                    confidence=pixel_conf,
                    reason="Refusing destructive click using unverified raw pixel coordinates; confirmation required.",
                )
            sx, sy = map_image_to_screen(
                target.image_x,
                target.image_y,
                transform.img_w,
                transform.img_h,
                transform.monitor_rect,
                transform.crop_rect,
            )
            return GroundingResult(True, "calibrated_pixel", sx, sy, pixel_conf, None, "Mapped calibrated image pixel")

        return GroundingResult(False, "refused", confidence=0.0, reason="Target could not be grounded; clarification needed.")
