"""Tests for heavy-task orchestrator (5-step, 20-step, recovery, resume, multitasking), profiles, voice, doctor, and latency benchmarks."""
from __future__ import annotations

import statistics
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from automation.task_manager import TaskManager
from automation.task_state import TaskStateStore
from automation.workflow_engine import WorkflowEngine, WorkflowStep
from brain.fast_router import FastRouter
from config.settings import load_settings
from executor.cancellation import CancellationController
from executor.command_dispatcher import CommandDispatcher
from executor.command_parser import CommandRecord
from integrations.application_profiles import APPLICATION_PROFILES, get_profile
from system.diagnostics import format_doctor_report, run_doctor
from ui.hud import HudManager, HudState
from vision.change_detection import ChangeDetector
from voice.voice_session import VoiceSession


class TestOrchestratorAndProfiles(unittest.TestCase):
    def test_five_step_and_twenty_step_workflows(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = TaskStateStore(Path(td) / "tasks.db")
            engine = WorkflowEngine(store)

            res5 = engine.run_workflow("5-step workflow", [WorkflowStep(f"s{i}", lambda: (True, "ok")) for i in range(5)])
            self.assertTrue(res5.ok)
            self.assertEqual(res5.completed_steps, 5)

            res20 = engine.run_workflow("20-step workflow", [WorkflowStep(f"s{i}", lambda: (True, "ok")) for i in range(20)])
            self.assertTrue(res20.ok)
            self.assertEqual(res20.completed_steps, 20)

    def test_retry_recovery_and_non_repeating_destructive_resume(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = TaskStateStore(Path(td) / "tasks.db")
            cancel = CancellationController()
            engine = WorkflowEngine(store, cancellation=cancel)

            destructive_runs = 0
            flaky_attempts = 0

            def _destructive() -> tuple[bool, str]:
                nonlocal destructive_runs
                destructive_runs += 1
                return True, "created output"

            def _flaky_then_cancel() -> tuple[bool, str]:
                nonlocal flaky_attempts
                flaky_attempts += 1
                if flaky_attempts == 1:
                    return False, "transient network hiccup"
                return True, "recovered"

            steps = [
                WorkflowStep("destructive_step", _destructive, destructive=True),
                WorkflowStep("flaky_step", _flaky_then_cancel, max_retries=2),
            ]
            # Simulate interruption after step 1 by pre-completing via first run with step 2 failing once
            r1 = engine.run_workflow("recoverable task", steps, task_id="tid-resume")
            self.assertTrue(r1.ok)
            self.assertEqual(destructive_runs, 1)
            self.assertEqual(flaky_attempts, 2)

            # Re-running the same task_id must NOT re-execute the already-completed destructive step
            r2 = engine.run_workflow("recoverable task", steps, task_id="tid-resume")
            self.assertTrue(r2.ok)
            self.assertEqual(destructive_runs, 1, "Completed destructive step must never be repeated on resume")

    def test_multitasking_desktop_lock(self) -> None:
        tm = TaskManager(max_workers=4)
        try:
            def _desktop_job() -> str:
                time.sleep(0.03)
                return "done"
            futs = [tm.submit(_desktop_job, requires_desktop=True) for _ in range(4)]
            results = [f.result(timeout=3.0) for f in futs]
            self.assertEqual(results, ["done"] * 4)
            self.assertEqual(tm.peak_desktop_concurrency, 1)
        finally:
            tm.shutdown()

    def test_application_profiles_and_voice_and_doctor(self) -> None:
        self.assertGreaterEqual(len(APPLICATION_PROFILES), 24)
        for key in ("chrome", "edge", "firefox", "word", "excel", "powerpoint", "notepad", "vscode", "paint", "photoshop", "gimp", "krita", "canva", "capcut", "premiere", "resolve", "settings", "explorer", "calculator", "terminal"):
            self.assertIsNotNone(get_profile(key), f"Missing profile: {key}")

        vs = VoiceSession(load_settings(env={}))
        woke, cmd = vs.handle_transcript("Hey SARA open Chrome")
        self.assertTrue(woke)
        self.assertEqual(cmd, "open Chrome")
        woke2, cmd2 = vs.handle_transcript("Hey Sarah volume up")
        self.assertTrue(woke2)
        self.assertEqual(cmd2, "volume up")

        rep = run_doctor()
        text = format_doctor_report(rep)
        self.assertIn("SARA SYSTEM DIAGNOSTICS", text)
        self.assertEqual(rep.failures, 0)

    def test_performance_targets_benchmarks(self) -> None:
        router = FastRouter()
        disp = CommandDispatcher()
        hud = HudManager()
        det = ChangeDetector()
        img_a = Image.new("RGB", (1280, 720), (30, 30, 30))
        img_b = img_a.copy()
        ImageDraw.Draw(img_b).rectangle([100, 100, 600, 400], fill=(200, 100, 50))

        fast_ms, disp_ms, hud_ms, diff_ms = [], [], [], []
        for i in range(30):
            t0 = time.perf_counter()
            router.route("Volume up")
            fast_ms.append((time.perf_counter() - t0) * 1000.0)

            t0 = time.perf_counter()
            disp.dispatch(CommandRecord("press", {"key": "VOLUME_UP"}))
            disp_ms.append((time.perf_counter() - t0) * 1000.0)

            t0 = time.perf_counter()
            hud.set_state(HudState.EXECUTING, f"Step {i}")
            hud_ms.append((time.perf_counter() - t0) * 1000.0)

            t0 = time.perf_counter()
            det.compare(img_a if i % 2 == 0 else img_b)
            diff_ms.append((time.perf_counter() - t0) * 1000.0)

        self.assertLess(statistics.median(fast_ms), 100.0)
        self.assertLess(statistics.median(disp_ms), 150.0)
        self.assertLess(statistics.median(hud_ms), 100.0)
        self.assertLess(statistics.median(diff_ms), 100.0)
