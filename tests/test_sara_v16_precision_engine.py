"""SARA v16.0 Precision Engine Tests (NVIDIA NOCA-adapted accuracy & verification)."""

import base64
import unittest
from io import BytesIO

from PIL import Image, ImageDraw

from sara.precision import (
    SaraIdempotencyGuard,
    compact_step_history,
    decode_json_strings,
    map_crop_to_original,
    verify_visual_effect,
    zoom_screenshot_region,
)


class TestSaraV16PrecisionEngine(unittest.TestCase):
    def test_zoom_and_exact_pixel_coordinate_roundtrip(self):
        # Create a 1920x1080 synthetic desktop with a small button at exact (1450, 620)
        img = Image.new("RGB", (1920, 1080), (20, 24, 36))
        draw = ImageDraw.Draw(img)
        draw.rectangle([1440, 610, 1460, 630], fill=(57, 255, 20))

        # Zoom 400x200 region around (1250, 520) -> enlarged to 1000x500
        zoomed = zoom_screenshot_region(img, x=1250, y=520, width=400, height=200, output_width=1000)
        self.assertTrue(zoomed["ok"])
        self.assertEqual(zoomed["crop_size"], {"width": 1000, "height": 500})

        # Center of zoomed crop (500, 250) must map back to exact original (1450, 620)!
        mapped = map_crop_to_original(500, 250, zoomed["coordinate_mapping"])
        self.assertEqual(mapped, {"x": 1450, "y": 620})

    def test_zoom_normalized_1000_grid_roundtrip(self):
        img = Image.new("RGB", (1366, 768), (15, 20, 30))
        zoomed = zoom_screenshot_region(
            img, x=500, y=500, width=250, height=250, output_width=512, coordinate_scale=1000
        )
        self.assertEqual(zoomed["coordinate_mapping"]["mode"], "grid")
        mapped = map_crop_to_original(500, 500, zoomed["coordinate_mapping"])
        # Center of [500..750] grid = 625/1000 -> ~854 x 480 on 1366x768
        self.assertTrue(850 <= mapped["x"] <= 858)
        self.assertTrue(476 <= mapped["y"] <= 484)

    def test_argument_repair_decodes_stringified_json_safely(self):
        schema = {
            "type": "object",
            "properties": {
                "point": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}},
                "steps": {"type": "array", "items": {"type": "string"}},
            },
        }
        repaired, paths = decode_json_strings(
            {"point": '{"x": 450, "y": 320}', "steps": '["click", "type"]'},
            schema,
        )
        self.assertEqual(repaired["point"], {"x": 450, "y": 320})
        self.assertEqual(repaired["steps"], ["click", "type"])
        self.assertEqual(len(paths), 2)

    def test_visual_effect_verifier_detects_real_change_vs_no_change(self):
        a = Image.new("RGB", (320, 180), (10, 10, 10))
        b = Image.new("RGB", (320, 180), (10, 10, 10))
        same = verify_visual_effect(a, b)
        self.assertFalse(same["changed"])

        c = a.copy()
        ImageDraw.Draw(c).rectangle([40, 40, 280, 140], fill=(255, 190, 220))
        diff = verify_visual_effect(a, c)
        self.assertTrue(diff["changed"])
        self.assertGreater(diff["mean_pixel_delta"], 20.0)

    def test_idempotency_guard_and_context_compaction(self):
        guard = SaraIdempotencyGuard(ttl_seconds=10.0)
        first = guard.check_or_record("click:save_btn", {"clicked": True})
        self.assertFalse(first["duplicate"])
        second = guard.check_or_record("click:save_btn", {"clicked": True})
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["result"], {"clicked": True})

        steps = [{"step": i} for i in range(15)]
        compacted = compact_step_history(steps, keep_recent=5)
        self.assertEqual(len(compacted), 7)
        self.assertTrue(compacted[1]["compacted"])


if __name__ == "__main__":
    unittest.main()
