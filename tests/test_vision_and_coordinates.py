"""Tests for DPI coordinate mapping, change-gated screenshots, and hybrid grounding."""
from __future__ import annotations

import unittest
from PIL import Image, ImageDraw

from vision.change_detection import ChangeDetector
from vision.coordinate_mapper import CropRect, FrameTransform, MonitorRect, map_image_to_screen
from vision.element_detection import SetOfMarkOverlay, UIElement
from vision.screen_capture import ScreenCapturer
from vision.screen_grounding import GroundingEngine, GroundingTarget


class TestVisionAndCoordinates(unittest.TestCase):
    def test_dpi_scales_single_and_multi_monitor_negative_offsets(self) -> None:
        for scale in (1.0, 1.25, 1.5, 1.75):
            mon = MonitorRect(left=0, top=0, width=1920, height=1080, dpi_scale=scale)
            sx, sy = map_image_to_screen(640, 360, 1280, 720, mon)
            self.assertAlmostEqual(sx, 961, delta=2)
            self.assertAlmostEqual(sy, 541, delta=2)

        # Left secondary monitor with negative X offset
        left_mon = MonitorRect(left=-1920, top=0, width=1920, height=1080, dpi_scale=1.25)
        sx, sy = map_image_to_screen(0, 0, 1280, 720, left_mon)
        self.assertGreaterEqual(sx, -1920)
        self.assertLess(sx, -1900)
        self.assertGreaterEqual(sy, 0)

        # Cropped region mapping
        crop = CropRect(left=200, top=100, width=800, height=600)
        cx, cy = map_image_to_screen(400, 300, 800, 600, MonitorRect(0, 0, 1920, 1080), crop_rect=crop)
        self.assertAlmostEqual(cx, 600, delta=2)
        self.assertAlmostEqual(cy, 400, delta=2)

        # 90-degree rotated monitor
        rot_mon = MonitorRect(0, 0, 1080, 1920, rotation_deg=90)
        rx, ry = map_image_to_screen(0, 0, 100, 100, rot_mon)
        self.assertTrue(0 <= rx < 1080 and 0 <= ry < 1920)

    def test_change_gated_screenshot_capture(self) -> None:
        img1 = Image.new("RGB", (640, 360), (20, 20, 30))
        img2 = img1.copy()
        img3 = img1.copy()
        ImageDraw.Draw(img3).rectangle([50, 50, 400, 300], fill=(240, 80, 40))

        frames = iter([
            (img1, MonitorRect(0, 0, 1920, 1080)),
            (img2, MonitorRect(0, 0, 1920, 1080)),
            (img3, MonitorRect(0, 0, 1920, 1080)),
        ])
        cap = ScreenCapturer(min_interval_ms=0, frame_provider=lambda: next(frames))
        r1 = cap.capture_if_changed()
        r2 = cap.capture_if_changed()
        r3 = cap.capture_if_changed()

        self.assertIsNotNone(r1)
        self.assertIsNone(r2, "Identical frame must be skipped by change gate")
        self.assertIsNotNone(r3, "Significantly changed frame must be captured")
        self.assertEqual(len(cap.history.all_records()), 2)

    def test_hybrid_grounding_priority_and_destructive_refusal(self) -> None:
        elements = [
            UIElement(1, "Save", "Button", 100, 200, 80, 30, source="uia", confidence=0.98),
            UIElement(2, "Save", "Button", 105, 205, 80, 30, source="som", confidence=0.90),
        ]
        engine = GroundingEngine()
        res = engine.resolve(GroundingTarget(label="Save"), elements)
        self.assertTrue(res.ok)
        self.assertEqual(res.strategy, "uia")
        self.assertEqual((res.screen_x, res.screen_y), (140, 215))

        # Destructive raw pixel click without UIA verification must be refused
        tf = FrameTransform(1280, 720, MonitorRect(0, 0, 1920, 1080))
        refused = engine.resolve(GroundingTarget(image_x=500, image_y=300, destructive=True), [], transform=tf)
        self.assertFalse(refused.ok)
        self.assertEqual(refused.strategy, "refused")

        # Set-of-Mark overlay renders cleanly
        base = Image.new("RGB", (400, 300), (30, 30, 30))
        annotated = SetOfMarkOverlay.annotate(base, elements)
        self.assertEqual(annotated.size, (400, 300))
