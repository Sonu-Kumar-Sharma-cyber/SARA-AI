"""SARA v6.3 Ultimate Upgrades Verification Suite (All 5 Upgrades End-to-End)."""
from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sara.planner.daily_briefing import DailyBriefingPlanner
from sara.voice.streaming_voice import EchoDuplexGate
from vision.element_detection import UIElement
from vision.screen_copilot import ScreenCopilot


def _pcm_tone(amplitude: int, samples: int = 320) -> bytes:
    return struct.pack(f"<{samples}h", *([amplitude, -amplitude] * (samples // 2)))


class TestV63UltimateUpgrades(unittest.TestCase):
    def test_upgrade1_and_3_spatial_ui_assets_present(self) -> None:
        root = Path(__file__).resolve().parents[1]
        island_css = (root / "app" / "island.css").read_text(encoding="utf-8")
        self.assertIn("SARA v6.3 TOP-EDGE SPATIAL BAR", island_css)
        self.assertIn("#80dbed", island_css.lower())

        ov_html = (root / "app" / "overlay.html").read_text(encoding="utf-8")
        ov_js = (root / "app" / "overlay.js").read_text(encoding="utf-8")
        self.assertIn("saraApprovalPill", ov_html)
        self.assertIn("saraAprAllow", ov_html)
        self.assertIn("saraAnswerCard", ov_html)
        self.assertIn("resolveSpatialApproval", ov_js)
        self.assertIn("showSpatialAnswer", ov_js)

    def test_upgrade2_echo_duplex_gate_blocks_self_echo_allows_hinglish_barge_in(self) -> None:
        gate = EchoDuplexGate(base_rms_threshold=450.0, speaking_multiplier=2.2, tail_guard_ms=350)
        now = 10_000

        # Normal idle audio accepted above 450 RMS
        self.assertTrue(gate.should_accept_audio(_pcm_tone(600), now_ms=now))

        # While SARA is speaking, moderate speaker bleed (600 RMS) is gated out (< 990 RMS)
        gate.mark_speaking_start("Namaste, aapka Java error line 14 par hai")
        self.assertFalse(gate.should_accept_audio(_pcm_tone(600), now_ms=now + 50))
        self.assertTrue(gate.should_accept_audio(_pcm_tone(1200), now_ms=now + 50))

        # Self-echo transcript is suppressed
        ok_echo, reason_echo = gate.evaluate_transcript("aapka Java error line 14 par hai", now_ms=now + 80)
        self.assertFalse(ok_echo)
        self.assertEqual(reason_echo, "self_echo")

        # Hindi / Hinglish barge-in ALWAYS cuts through immediately
        for phrase in ("ruko", "bas karo", "stop", "hey sara"):
            ok_bi, reason_bi = gate.evaluate_transcript(phrase, now_ms=now + 100)
            self.assertTrue(ok_bi, f"Failed barge-in for: {phrase}")
            self.assertEqual(reason_bi, "barge_in")

        # After speaking ends + tail guard passes, normal threshold resumes
        gate.mark_speaking_end(now_ms=now + 200)
        self.assertTrue(gate.is_guarded(now_ms=now + 400))
        self.assertFalse(gate.is_guarded(now_ms=now + 700))

    def test_upgrade4_uia_screen_copilot_zero_screenshot_and_quiet_mode(self) -> None:
        copilot = ScreenCopilot()
        # Recording/gaming automatically enables privacy quiet mode
        quiet_ins = copilot.analyze(window_title="OBS 30.2 - Recording", process_name="obs64.exe")
        self.assertTrue(quiet_ins.privacy_quiet)
        self.assertEqual(quiet_ins.app_context, "quiet")

        # Code error detected directly from accessible UI text with zero screenshot
        elements = [
            UIElement(1, "Quick Fix", "ButtonControl", 200, 120, 80, 28),
            UIElement(2, "Run", "ButtonControl", 300, 120, 60, 28),
        ]
        code_ins = copilot.analyze(
            window_title="Main.java - Visual Studio Code",
            process_name="Code.exe",
            accessible_text="Exception in thread main java.lang.NullPointerException",
            elements=elements,
        )
        self.assertFalse(code_ins.privacy_quiet)
        self.assertFalse(code_ins.requires_screenshot)
        self.assertEqual(code_ins.app_context, "vscode")
        self.assertIn("NullPointerException", code_ins.title)
        self.assertIsNotNone(code_ins.target_element)
        self.assertEqual(code_ins.target_element.name, "Quick Fix")
        mark = code_ins.to_spatial_mark()
        self.assertEqual(mark["action"], "answer")
        self.assertEqual(mark["x"], 240)
        self.assertEqual(mark["y"], 134)

    def test_upgrade5_daily_briefing_and_focus_mode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            planner = DailyBriefingPlanner(Path(td) / "sara_planner.db")
            try:
                t1 = planner.add_task("BCA Java Practical", category="study", due_iso="2026-12-29", priority=1)
                t2 = planner.add_task("Review SARA PR", category="project", priority=2)
                brief = planner.build_briefing()
                self.assertEqual(brief.open_count, 2)
                self.assertEqual(brief.high_priority[0].id, t1.id)
                self.assertIn("BCA Java Practical", brief.summary_hinglish)

                fs = planner.start_focus(25, "Exam Revision")
                self.assertTrue(fs.active)
                quiet, reason = planner.should_stay_quiet()
                self.assertTrue(quiet)
                self.assertIn("Exam Revision", reason)

                planner.end_focus()
                self.assertFalse(planner.should_stay_quiet("notepad.exe")[0])
                self.assertTrue(planner.should_stay_quiet("VALORANT-Win64-Shipping.exe")[0])

                self.assertTrue(planner.complete_task(t1.id))
                self.assertEqual(planner.build_briefing().open_count, 1)
                self.assertEqual(planner.list_tasks()[0].id, t2.id)
            finally:
                planner.close()

    def test_live_python_bridge_guardian_briefing_copilot_end_to_end(self) -> None:
        root = Path(__file__).resolve().parents[1]
        cmds = [
            {"action": "add_task", "title": "Finish BCA JDBC Lab", "category": "study", "priority": 1},
            {"action": "daily_briefing"},
            {"action": "focus_start", "minutes": 20, "label": "JDBC Study"},
            {
                "action": "screen_copilot",
                "window_title": "App.py - Visual Studio Code",
                "process_name": "Code.exe",
                "accessible_text": "SyntaxError: expected ':'",
            },
            {
                "action": "guardian_evaluate",
                "capability": "files.delete",
                "args": {"path": "C:/test.txt"},
                "origin": "model",
                "tainted": True,
            },
            {"action": "guardian_verify"},
            {"action": "quit"},
        ]
        stdin_payload = "\n".join(json.dumps(c) for c in cmds) + "\n"
        proc = subprocess.run(
            [sys.executable, "main.py", "bridge", "--dry-run"],
            cwd=str(root),
            input=stdin_payload,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(l) for l in proc.stdout.splitlines() if l.strip().startswith("{")]
        # Filter out HUD status events to inspect command responses
        responses = [l for l in lines if l.get("type") != "event"]
        self.assertEqual(len(responses), 7)
        self.assertTrue(responses[0]["ok"])  # add_task
        self.assertGreaterEqual(responses[1]["open_count"], 1)  # daily_briefing
        self.assertTrue(responses[2]["active"])  # focus_start
        self.assertIn("Syntax", responses[3]["spatial_mark"]["title"])  # screen_copilot
        self.assertEqual(responses[4]["verdict"], "ask")  # guardian_evaluate irreversible
        self.assertTrue(responses[5]["intact"])  # guardian_verify


if __name__ == "__main__":
    unittest.main()
