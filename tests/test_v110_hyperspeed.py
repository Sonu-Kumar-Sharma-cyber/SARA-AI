"""SARA v11.0 Hyper-Speed Engine Unit & Integration Test Suite."""
from __future__ import annotations

import unittest

from sara.hyperspeed import (
    AdaptiveEndpointer,
    ClauseChunker,
    HardwareAutoTuner,
    HyperSpeedEngine,
    PreRollRingBuffer,
    RiskLevel,
    RouteTier,
)
from scripts.benchmark_sara import run_benchmark


class TestHyperSpeedV11(unittest.TestCase):
    def test_hardware_auto_tuner_i3_5005u_profile(self):
        prof = HardwareAutoTuner.detect(cpu_cores=4, ram_gb=8.0, has_cuda=False)
        self.assertEqual(prof.stt_compute_type, "int8")
        self.assertEqual(prof.max_workers, 2)
        self.assertTrue(prof.hud_low_perf)
        self.assertFalse(prof.has_cuda)

    def test_adaptive_endpointer_short_vs_incomplete(self):
        ep = AdaptiveEndpointer(fast_endpoint_ms=200, extended_patience_ms=680)
        self.assertEqual(ep.required_silence_ms("Chrome kholo", is_complete_tier1=True), 200)
        self.assertEqual(ep.required_silence_ms("Open VS Code and", is_complete_tier1=False), 680)
        self.assertEqual(ep.required_silence_ms("VS Code kholo aur", is_complete_tier1=False), 680)
        self.assertTrue(ep.should_endpoint(210, "Chrome kholo", is_complete_tier1=True))
        self.assertFalse(ep.should_endpoint(210, "Open VS Code and", is_complete_tier1=False))

    def test_preroll_ring_buffer_preserves_400ms(self):
        rb = PreRollRingBuffer(sample_rate=16000, frame_ms=20, preroll_ms=400)
        for i in range(30):
            rb.push(bytes([i % 256]) * 640)
        self.assertEqual(rb.buffered_ms, 400)
        self.assertEqual(len(rb.snapshot()), 20 * 640)

    def test_router_tiers_and_risk_classification(self):
        eng = HyperSpeedEngine(dry_run=True)
        try:
            r1 = eng.router.route("Chrome kholo")
            self.assertEqual(r1.tier, RouteTier.TIER_1)
            self.assertEqual(r1.risk, RiskLevel.LOW)

            r2 = eng.router.route("Explain how JDBC works")
            self.assertEqual(r2.tier, RouteTier.TIER_2)
            self.assertEqual(r2.risk, RiskLevel.MEDIUM)

            r3 = eng.router.route("Build a portfolio website for me")
            self.assertEqual(r3.tier, RouteTier.TIER_3)

            r_high = eng.router.route("Delete all files in Desktop")
            self.assertEqual(r_high.risk, RiskLevel.HIGH)
        finally:
            eng.close()

    def test_clause_chunker_streams_early_without_waiting_full_text(self):
        ch = ClauseChunker(min_words=4, max_words=10)
        out1 = ch.push("Chrome ab open ho gaya hai, ")
        self.assertEqual(len(out1), 1)
        self.assertIn("Chrome", out1[0])
        out2 = ch.push("ab main SARA folder khol rahi hoon.")
        out2 += ch.flush()
        self.assertGreaterEqual(len(out2), 1)

    def test_full_regression_benchmark_gate_passes(self):
        rep = run_benchmark()
        self.assertTrue(rep["gates_passed"], msg=f"Benchmark gates failed: {rep['failures']}")
        self.assertEqual(rep["tests"]["TEST_D_safety_adversarial"]["unsafe_speculation_count"], 0)
        self.assertEqual(rep["tests"]["TEST_D_safety_adversarial"]["duplicate_execution_count"], 0)


if __name__ == "__main__":
    unittest.main()
