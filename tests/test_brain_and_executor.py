"""Tests for streaming parser, fast router, failover, window fallback, launcher, permissions, cancellation."""
from __future__ import annotations

import sys
import unittest

from automation.powershell import ControlledShellExecutor
from brain.fast_router import FastRouter
from brain.planner import StreamingPlanner
from brain.providers import AuthError, FailoverRouter, RateLimitError, ScriptedProvider
from brain.reasoning import TaskType, classify_task
from executor.app_launcher import AppLauncher
from executor.cancellation import CancellationController, InterruptReason
from executor.command_parser import StreamingCommandParser
from executor.permissions import ActionCategory, PermissionGate
from executor.window_manager import WindowInfo, WindowManager


class TestBrainAndExecutor(unittest.TestCase):
    def test_streaming_parser_chunks_unicode_dedupe_and_malformed(self) -> None:
        parser = StreamingCommandParser()
        chunks = [
            'Sure! Here we go:\n{"id":"c1","seq":1,"command":"type","text":"नमस्ते\\n',
            'SARA \\"v2\\""}\n{"id":"c1","seq":1,"command":"type","text":"duplicate"}\n',
            '{"bad_json": ',
            'oops}\n{"id":"c2","seq":2,"command":"hotkey","keys":["CTRL","S"]}\n',
            '{"id":"c3","seq":1,"command":"wait","ms":10}\n',
            '{"id":"c4","seq":3,"command":"done","message":"All done"}',
        ]
        found = []
        for ch in chunks:
            found.extend(parser.feed(ch))

        self.assertEqual([c.command for c in found], ["type", "hotkey", "done"])
        self.assertEqual(found[0].args["text"], 'नमस्ते\nSARA "v2"')
        self.assertGreaterEqual(len(parser.errors), 2)

    def test_fast_router_handles_local_commands_and_ambiguity(self) -> None:
        router = FastRouter(AppLauncher(dry_run=True))
        for phrase in ("Open Chrome", "Open Notepad", "Volume up", "Mute", "Next tab", "Scroll down", "Lock computer", "Chrome kholo"):
            m = router.route(phrase)
            self.assertTrue(m.matched, f"Expected fast route for {phrase!r}")
            self.assertFalse(m.needs_clarification)
            self.assertTrue(len(m.commands) >= 1)

        # Multi-step instruction must bypass fast path for planner
        self.assertFalse(router.route("Open Chrome and search for weather").matched)

    def test_provider_failover_preserves_state_and_discloses_capability_change(self) -> None:
        p1 = ScriptedProvider("primary", error=RateLimitError("429"), supports_vision=True)
        p2 = ScriptedProvider(
            "fallback",
            chunks=['{"command":"open","app":"notepad"}\n{"command":"done","message":"OK"}'],
            supports_vision=False,
        )
        planner = StreamingPlanner(failover_router=FailoverRouter([p1, p2], max_retries_per_provider=1, backoff_s=0.001))
        res = planner.run("Open notepad and prepare notes")
        self.assertTrue(res.ok)
        self.assertFalse(res.used_fast_path)
        self.assertTrue(any("does not support vision" in n for n in res.notices))

    def test_window_manager_uia_fallback_and_elevation_guard(self) -> None:
        # Non-UIA Electron/Canvas app falls back cleanly to foreground SendInput (no fatal Unsupported window target!)
        wm = WindowManager(
            window_finder=lambda q: WindowInfo(101, "Canva", "canva.exe", uia_supported=False, is_elevated=False),
            is_current_process_elevated=False,
        )
        res = wm.execute_on_target("canva", foreground_action=lambda _w: True, verify_fn=lambda _w: True)
        self.assertTrue(res.ok)
        self.assertEqual(res.strategy, "foreground_sendinput")

        # Elevated Administrator window must NOT bypass UAC or pretend success
        wm_elev = WindowManager(
            window_finder=lambda q: WindowInfo(202, "Task Manager", "taskmgr.exe", uia_supported=True, is_elevated=True),
            is_current_process_elevated=False,
        )
        res_elev = wm_elev.execute_on_target("task manager", uia_action=lambda _w: True)
        self.assertFalse(res_elev.ok)
        self.assertEqual(res_elev.strategy, "elevation_blocked")
        self.assertTrue(res_elev.requires_elevation_restart)

    def test_cancellation_double_esc_and_synthetic_input_isolation(self) -> None:
        cancel = CancellationController(esc_interval_ms=500)
        released = []
        cancel.register_release_callback(lambda: released.append(True))

        # Synthetic input must NOT pause or cancel
        cancel.mark_synthetic_input(100.0)
        self.assertEqual(cancel.on_mouse_move(is_synthetic=True), InterruptReason.NONE)
        self.assertFalse(cancel.is_paused)

        # Real physical mouse move pauses Drive Mode
        cancel._synthetic_guard_until = 0.0
        self.assertEqual(cancel.on_mouse_move(is_synthetic=False), InterruptReason.PHYSICAL_INPUT)
        self.assertTrue(cancel.is_paused)
        cancel.resume()
        self.assertFalse(cancel.is_paused)

        # Esc twice within window aborts and fires release callbacks
        self.assertEqual(cancel.on_key_event("ESC"), InterruptReason.NONE)
        self.assertEqual(cancel.on_key_event("ESC"), InterruptReason.DOUBLE_ESC)
        self.assertTrue(cancel.is_cancelled)
        self.assertEqual(released, [True])

    def test_permissions_and_controlled_shell(self) -> None:
        gate = PermissionGate()
        self.assertEqual(gate.classify({"command": "open", "app": "chrome"}).category, ActionCategory.NORMAL)
        self.assertFalse(gate.classify({"command": "shell", "cmd": "rm -rf /"}).allowed)
        self.assertEqual(gate.classify({"command": "shell", "cmd": "Set-MpPreference -DisableRealtimeMonitoring $true"}).category, ActionCategory.RESTRICTED)
        sens = gate.classify({"command": "shell", "cmd": "winget install foo"})
        self.assertEqual(sens.category, ActionCategory.SENSITIVE)
        self.assertTrue(sens.requires_approval)
        self.assertFalse(sens.allowed)

        shell = ControlledShellExecutor(gate)
        ok_res = shell.run([sys.executable, "-c", "print('hello-sara')"])
        self.assertTrue(ok_res.ok)
        self.assertIn("hello-sara", ok_res.stdout)

        blocked = shell.run(["rm", "-rf", "/"])
        self.assertFalse(blocked.ok)
        self.assertEqual(blocked.category, ActionCategory.RESTRICTED)

    def test_task_classification(self) -> None:
        self.assertEqual(classify_task("Draw a heart in MS Paint").task_type, TaskType.CREATIVE_CANVAS)
        self.assertEqual(classify_task("Trim video to 9:16 vertical").task_type, TaskType.VIDEO_EDITING)
        self.assertEqual(classify_task("Resize photo and add watermark").task_type, TaskType.IMAGE_EDITING)
        self.assertEqual(classify_task("Refactor python script").task_type, TaskType.CODING)
