"""SARA v5.0 RTX 5060 GPU Turbo Edition Verification Suite."""
from __future__ import annotations

import asyncio
import unittest
from pathlib import Path

from media.ffmpeg_manager import FFmpegManager
from sara.execution.orchestrator import AsyncTaskSpec, BoundedAsyncOrchestrator
from system.gpu_profile import detect_hardware_profile


class TestV50RTXEdition(unittest.TestCase):
    def test_rtx_5060_profile_detection_and_cpu_fallback(self) -> None:
        rtx = detect_hardware_profile(
            nvidia_probe=lambda: ("NVIDIA GeForce RTX 5060", 8192),
            nvenc_probe=lambda: True,
            cpu_count=12,
        )
        self.assertEqual(rtx.tier, "rtx_ultra")
        self.assertTrue(rtx.has_nvidia_gpu)
        self.assertTrue(rtx.has_nvenc)
        self.assertEqual(rtx.video_encoder, "h264_nvenc")
        self.assertEqual(rtx.max_heavy_workers, 6)
        self.assertEqual(rtx.whisper_device, "cuda")
        self.assertEqual(rtx.whisper_compute_type, "float16")
        self.assertEqual(rtx.cursor_fps, 60)

        low = detect_hardware_profile(
            nvidia_probe=lambda: ("", 0),
            nvenc_probe=lambda: False,
            cpu_count=4,
        )
        self.assertEqual(low.tier, "low_spec")
        self.assertEqual(low.video_encoder, "libx264")
        self.assertEqual(low.max_heavy_workers, 2)
        self.assertEqual(low.whisper_device, "cpu")

    def test_ffmpeg_nvenc_and_cpu_encode_args(self) -> None:
        ff = FFmpegManager()
        cpu_args = ff.encode_args(prefer_gpu=False, cq=22)
        self.assertIn("libx264", cpu_args)

        ff.has_nvenc = lambda: True  # type: ignore[method-assign]
        gpu_args = ff.encode_args(prefer_gpu=True, cq=22)
        self.assertIn("h264_nvenc", gpu_args)
        self.assertIn("p4", gpu_args)

    def test_rtx_orchestrator_scales_to_six_parallel_heavy_workers(self) -> None:
        rtx = detect_hardware_profile(
            nvidia_probe=lambda: ("NVIDIA GeForce RTX 5060", 8192),
            nvenc_probe=lambda: True,
            cpu_count=12,
        )
        orch = BoundedAsyncOrchestrator.for_hardware(rtx)
        self.assertEqual(orch.max_heavy_workers, 6)

        async def _run() -> None:
            async def work(_ctx):
                await asyncio.sleep(0.02)
                return True

            specs = [AsyncTaskSpec(f"t{i}", f"Task {i}", work, heavy=True) for i in range(6)]
            rep = await orch.run_dag(specs)
            self.assertTrue(rep.ok)
            self.assertGreaterEqual(rep.peak_heavy_concurrency, 4)

        asyncio.run(_run())

        repo_root = Path(__file__).resolve().parents[1]
        self.assertFalse((repo_root / "Setup RTX 5060.bat").exists())


if __name__ == "__main__":
    unittest.main()
