"""Tests for single-instance protection, singleton HUD, secret redaction, and clean shutdown."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from config.settings import load_settings, mask_secret
from system.lifecycle import LifecycleManager
from system.logging import redact_text
from system.process_manager import ProcessManager
from system.single_instance import SingleInstanceManager
from ui.hud import HudManager, HudState


class TestStabilityAndLifecycle(unittest.TestCase):
    def test_single_instance_blocks_second_and_focuses_first(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            focused = threading.Event()
            first = SingleInstanceManager(state_dir=Path(td), on_focus=lambda _m: focused.set())
            second = SingleInstanceManager(state_dir=Path(td))
            try:
                self.assertTrue(first.acquire())
                self.assertFalse(second.acquire())
                self.assertTrue(focused.wait(timeout=1.5), "Second launch should signal focus to first instance")
            finally:
                first.release()
                second.release()

            # After release, a new instance can acquire cleanly
            third = SingleInstanceManager(state_dir=Path(td))
            try:
                self.assertTrue(third.acquire())
            finally:
                third.release()

    def test_singleton_hud_and_click_through(self) -> None:
        HudManager.reset_singleton()
        h1 = HudManager()
        h2 = HudManager()
        self.assertIs(h1, h2)

        snap_exec = h1.set_state(HudState.EXECUTING, "Clicking button", progress=0.5)
        self.assertTrue(snap_exec.visible)
        self.assertTrue(snap_exec.click_through)

        snap_done = h1.set_state(HudState.COMPLETED, "Done", progress=1.0)
        self.assertFalse(snap_done.click_through)

    def test_clean_shutdown_terminates_managed_child_within_watchdog(self) -> None:
        pm = ProcessManager()
        child = pm.spawn("sleep_worker", [sys.executable, "-c", "import time; time.sleep(30)"])
        self.assertIsNone(child.poll())

        lm = LifecycleManager(process_manager=pm, watchdog_timeout_s=2.0)
        released = []
        lm.register_hook("release_inputs", lambda: released.append("inputs"))
        lm.register_hook("stop_microphone", lambda: released.append("mic"))
        lm.register_hook("stop_screenshots", lambda: released.append("screen"))

        report = lm.shutdown_cleanly(reason="test_quit")
        self.assertTrue(report.completed)
        self.assertLess(report.duration_ms, 2000.0)
        self.assertIsNotNone(child.poll(), "Managed child process must be terminated")
        self.assertEqual(released, ["inputs", "mic", "screen"])
        self.assertFalse(lm.accepting_tasks)

    def test_secret_masking_and_log_redaction(self) -> None:
        fake_key = "AIzaSyD1234567890ABCDEFGHIJKLMNOPQRST"
        masked = mask_secret(fake_key)
        self.assertNotIn("1234567890", masked)
        redacted = redact_text(f"Request failed with api_key={fake_key} and Bearer sk-1234567890abcdef12345")
        self.assertNotIn(fake_key, redacted)
        self.assertNotIn("sk-1234567890abcdef12345", redacted)

    def test_missing_key_explanation(self) -> None:
        cfg = load_settings(env={"SARA_PROVIDER": "gemini"})
        msg = cfg.missing_key_explanation()
        self.assertIsNotNone(msg)
        self.assertIn("GEMINI_API_KEY", msg or "")
