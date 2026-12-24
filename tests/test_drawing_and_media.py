"""Tests for smooth drawing engine, Pillow/OpenCV image engine, and real FFmpeg video engine."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from executor.cancellation import CancellationController
from executor.windows_input import WindowsInputBackend
from media.drawing_engine import CanvasBounds, DrawingEngine, detect_canvas_bounds
from media.ffmpeg_manager import FFmpegManager
from media.image_engine import ImageEngine
from media.video_engine import VideoEngine


class TestDrawingAndMedia(unittest.TestCase):
    def test_drawing_all_shapes_canvas_bounds_and_cancellation(self) -> None:
        canvas = detect_canvas_bounds("ms_paint", 0, 0, 1280, 720)
        inp = WindowsInputBackend(dry_run=True)
        cancel = CancellationController()
        engine = DrawingEngine(input_backend=inp, cancellation=cancel, canvas=canvas)

        for shape in ("heart", "circle", "star", "arrow", "rectangle", "triangle", "spiral", "polygon", "freehand"):
            inp.history.clear()
            res = engine.draw_shape(shape, center_x=640, center_y=400, size=240, duration_ms=100)
            self.assertTrue(res.ok, f"Shape {shape} failed")
            self.assertTrue(res.mouse_released, f"Mouse not released after {shape}")
            self.assertGreater(res.points_drawn, 4)
            for ev in inp.history:
                if ev.kind == "move":
                    self.assertTrue(canvas.contains(ev.payload["x"], ev.payload["y"]), f"Out of canvas for {shape}")

        # Cancellation mid-stroke safely releases left button
        cancel.abort()
        res_cancel = engine.draw_shape("heart", 640, 400, 200)
        self.assertTrue(res_cancel.cancelled)
        self.assertTrue(res_cancel.mouse_released)

    def test_real_image_editing_operations(self) -> None:
        engine = ImageEngine()
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "sample.png"
            Image.new("RGB", (320, 240), (60, 120, 180)).save(src)
            orig_bytes = src.read_bytes()

            resized = engine.resize(src, 160, 120)
            with Image.open(resized) as _im:
                self.assertEqual(_im.size, (160, 120))

            cropped = engine.crop(src, 10, 10, 110, 110)
            with Image.open(cropped) as _im:
                self.assertEqual(_im.size, (100, 100))

            rot = engine.rotate(src, 90)
            with Image.open(rot) as _im:
                self.assertEqual(_im.size, (240, 320))

            flipped = engine.flip(src, "horizontal")
            self.assertTrue(flipped.exists())

            adj = engine.adjust(src, brightness=1.2, contrast=1.1, saturation=1.2, sharpness=1.3)
            self.assertTrue(adj.exists())

            denoised = engine.denoise(src)
            self.assertTrue(denoised.exists())

            webp = engine.convert_format(src, ".webp")
            self.assertEqual(webp.suffix, ".webp")
            self.assertTrue(webp.exists())

            txt = engine.add_text_overlay(src, "SARA")
            self.assertTrue(txt.exists())

            col = engine.collage([src, resized], d / "collage.jpg", cols=2, tile_size=(100, 80))
            with Image.open(col) as _im:
                self.assertEqual(_im.size, (200, 80))

            batch = engine.batch_process([src, resized], d / "batch_out", 80, 60, ".jpg")
            self.assertEqual(len(batch), 2)

            # Original file preserved untouched
            self.assertEqual(src.read_bytes(), orig_bytes)

    def test_real_ffmpeg_video_editing_operations(self) -> None:
        ff = FFmpegManager()
        if not ff.available:
            self.skipTest("FFmpeg not installed")
        ve = VideoEngine(ff)

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            clip1 = d / "clip1.mp4"
            clip2 = d / "clip2.mp4"
            # Generate two real 2-second test videos with audio tone
            for clip, color in ((clip1, "blue"), (clip2, "red")):
                ff.run([
                    "-f", "lavfi", "-i", f"color=c={color}:s=320x240:d=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip),
                ])

            trimmed = ve.trim(clip1, 0.2, 1.0, d / "trimmed.mp4")
            self.assertTrue(trimmed.has_video and trimmed.has_audio)
            self.assertAlmostEqual(trimmed.duration_s, 1.0, delta=0.35)

            merged = ve.merge([clip1, clip2], d / "merged.mp4")
            self.assertTrue(merged.has_video and merged.has_audio)
            self.assertGreater(merged.duration_s, 3.0)

            comp = ve.compress(clip1, d / "compressed.mp4", crf=30)
            self.assertTrue(comp.has_video and comp.has_audio)

            vert = ve.export_aspect(clip1, d / "vertical.mp4", aspect="9:16")
            self.assertEqual((vert.width, vert.height), (1080, 1920))

            audio = ve.extract_audio(clip1, d / "audio.m4a")
            self.assertTrue(audio.has_audio)
            self.assertFalse(audio.has_video)

            thumb = ve.extract_thumbnail(clip1, d / "thumb.jpg", at_s=0.5)
            self.assertTrue(thumb.exists())
            self.assertGreater(thumb.stat().st_size, 100)

            srt = d / "sub.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,500\nHello from SARA\n", encoding="utf-8")
            subbed = ve.burn_subtitles(clip1, srt, d / "subbed.mp4")
            self.assertTrue(subbed.has_video and subbed.has_audio)
