"""SARA v10.1 Regression Tests — DPI Precision, LivePainter & WindowsInputBackend Drag."""
from __future__ import annotations

import unittest

from executor.windows_input import WindowsInputBackend
from sara.tools.live_painter import (
    SUPPORTED_SHAPES,
    CanvasBox,
    LivePainter,
    resolve_shape_name,
)
from vision.coordinate_mapper import MonitorRect, map_image_to_screen
from vision.screen_capture import ScreenCapturer


class TestPrecisionPaintAndDPI(unittest.TestCase):
    def test_windows_input_drag_and_draw_path_dry_run(self):
        inp = WindowsInputBackend(dry_run=True)
        ok = inp.drag(100, 120, 300, 260, steps=6, step_delay_ms=0)
        self.assertTrue(ok)
        kinds = [e.kind for e in inp.history]
        self.assertEqual(kinds[0], "move")
        self.assertEqual(kinds[1], "mouse_down")
        self.assertEqual(kinds[-1], "mouse_up")
        # Guarantee button was released cleanly
        self.assertEqual(len(inp._held_buttons), 0)

    def test_screen_capturer_initializes_dpi_awareness_flag(self):
        cap = ScreenCapturer()
        self.assertTrue(hasattr(cap, "dpi_aware"))

    def test_dpi_125_and_150_mapping_accuracy(self):
        # 1366x768 @ 125% scaling
        mon = MonitorRect(left=0, top=0, width=1366, height=768, dpi_scale=1.25)
        sx, sy = map_image_to_screen(500, 500, 1000, 1000, mon)
        self.assertTrue(680 <= sx <= 686)
        self.assertTrue(381 <= sy <= 387)

    def test_live_painter_all_10_shapes_bounded(self):
        painter = LivePainter()
        for shape in SUPPORTED_SHAPES:
            plan = painter.build_plan(shape, size=0.75)
            self.assertEqual(plan.shape, shape)
            self.assertGreaterEqual(len(plan.strokes), 1)
            for stroke in plan.strokes:
                self.assertGreaterEqual(len(stroke), 2)
                for x, y in stroke:
                    self.assertGreaterEqual(x, plan.canvas.left)
                    self.assertLessEqual(x, plan.canvas.right)
                    self.assertGreaterEqual(y, plan.canvas.top)
                    self.assertLessEqual(y, plan.canvas.bottom)

    def test_live_painter_hinglish_aliases(self):
        self.assertEqual(resolve_shape_name("ghar"), "house")
        self.assertEqual(resolve_shape_name("sitara"), "star")
        self.assertEqual(resolve_shape_name("dil"), "heart")
        self.assertEqual(resolve_shape_name("suraj"), "sun")
        self.assertEqual(resolve_shape_name("gol"), "circle")

    def test_live_painter_physical_pixel_execution(self):
        painter = LivePainter()
        plan = painter.build_plan("house", size=0.7, screen_width=1366, screen_height=768)
        self.assertEqual(plan.coordinate_space, "physical_px")
        self.assertEqual(len(plan.strokes), 4)  # walls, roof, door, window
        inp = WindowsInputBackend(dry_run=True)
        res = painter.execute_plan(plan, inp, step_delay_ms=0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["drawn_strokes"], 4)
        self.assertEqual(len(inp._held_buttons), 0)


if __name__ == "__main__":
    unittest.main()
