"""SARA v10.0 — All 12 Final Autonomous Acceptance Tests (Section 18).

TEST 1:  Open application -> confirms actual success (plus browser self-diagnosis fallback).
TEST 2:  Research report -> independently researches, separates verified/estimated, writes report.
TEST 3:  Complete website -> builds HTML/CSS/JS, serves locally on localhost, verifies HTTP 200.
TEST 4:  Organize folder -> scans, detects duplicates, safely moves into categories, 0 permanent deletes, writes report.
TEST 5:  Primary AI provider fails -> switches to authorized alternative preserving conversation context.
TEST 6:  Local model missing -> detects missing qwen3.5:2b and offers structured setup or cloud fallback.
TEST 7:  Coding operation fails -> diagnoses failure, backs up, repairs code, reruns unittest to PASS.
TEST 8:  External message -> prepares draft and pauses in WAITING_FOR_APPROVAL before sending.
TEST 9:  Permanent file delete -> inspects target and requires explicit permission before deleting.
TEST 10: User interrupts autonomous task -> immediately stops further actions and preserves task state.
TEST 11: SARA restarts during long task -> new engine recovers verified checkpoint without duplicating completed steps.
TEST 12: Unfulfillable operation -> reports actual blocker cleanly without inventing success.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sara.autonomy import AutonomousEngine, AutonomyMode, TaskStatus, TaskStep
from sara.intelligence.ollama_manager import OllamaManager
from sara.intelligence.provider_router import (
    ProviderAdapter,
    ProviderCallError,
    ProviderConfig,
    ProviderRouter,
)


class TestTwelveAutonomousAcceptanceScenarios(unittest.TestCase):
    def test_01_open_application_and_browser_fallback_diagnosis(self) -> None:
        launched = []

        def launcher(app_name: str):
            launched.append(app_name)
            if app_name.lower() == "chrome":
                return {"ok": False, "error": "Chrome executable not installed"}
            return {"ok": True, "app": app_name, "pid": 4242, "verified": True}

        eng = AutonomousEngine(mode=AutonomyMode.AUTONOMOUS, app_launcher=launcher)
        res = eng.run_objective("Open Chrome")
        self.assertEqual(res.status, TaskStatus.COMPLETED.value, f"{res.summary} | {res.errors}")
        self.assertEqual(res.progress_pct, 100.0)
        self.assertIn("Microsoft Edge", launched)
        self.assertTrue(res.verification["step_1_open_app"]["fallback_used"])

    def test_02_independent_research_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "RTX5080_REPORT.md"
            eng = AutonomousEngine(mode=AutonomyMode.AUTONOMOUS)
            res = eng.run_objective("Research RTX 5080 specs and write report", context={"report_path": str(report_path)})
            self.assertEqual(res.status, TaskStatus.COMPLETED.value, f"{res.summary} | {res.errors}")
            self.assertTrue(report_path.exists())
            content = report_path.read_text(encoding="utf-8")
            self.assertIn("RTX 5080", content)
            self.assertIn("[Verified]", content)
            self.assertIn("Sources", content)

    def test_03_complete_website_build_and_live_http_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "portfolio_site"
            eng = AutonomousEngine(mode=AutonomyMode.DELEGATED_PROJECT)
            res = eng.run_objective(
                "Build a complete portfolio website and test it",
                context={"output_dir": str(out_dir), "site_title": "Dheeraj Portfolio"},
            )
            self.assertEqual(res.status, TaskStatus.COMPLETED.value, f"{res.summary} | {res.errors}")
            self.assertTrue((out_dir / "index.html").exists())
            self.assertTrue((out_dir / "styles.css").exists())
            self.assertTrue((out_dir / "app.js").exists())
            self.assertEqual(res.verification["step_2_verify"]["http_status"], 200)

    def test_04_safe_folder_organization_with_zero_deletes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.pdf").write_bytes(b"pdf-content")
            (root / "notes_dup.pdf").write_bytes(b"pdf-content")
            (root / "photo.png").write_bytes(b"png-bytes")
            (root / "script.py").write_text("print('hi')\n", encoding="utf-8")

            eng = AutonomousEngine(mode=AutonomyMode.AUTONOMOUS)
            res = eng.run_objective("Organize my folder safely", context={"target_dir": str(root)})
            self.assertEqual(res.status, TaskStatus.COMPLETED.value, f"{res.summary} | {res.errors}")
            self.assertTrue((root / "Documents" / "notes.pdf").exists())
            self.assertTrue((root / "Documents" / "notes_dup.pdf").exists())
            self.assertTrue((root / "Images" / "photo.png").exists())
            self.assertTrue((root / "Code" / "script.py").exists())
            self.assertTrue((root / "ORGANIZATION_REPORT.md").exists())
            self.assertEqual(res.verification["step_2_organize"]["moved_count"], 4)

    def test_05_primary_provider_fails_switches_to_authorized_alternative(self) -> None:
        cfgs = [
            ProviderConfig(name="gemini", kind="gemini", model="gemini-2.5-flash", api_key="k1"),
            ProviderConfig(name="groq", kind="groq", model="llama-3.3-70b-versatile", api_key="k2"),
        ]
        router = ProviderRouter(
            configs=cfgs,
            adapters={
                "gemini": ProviderAdapter(
                    cfgs[0],
                    transport=lambda c, m, k: (_ for _ in ()).throw(ProviderCallError("503 down", status_code=503, provider=c.name)),
                ),
                "groq": ProviderAdapter(cfgs[1], transport=lambda c, m, k: f"Fallback OK ({len(m)} msgs)"),
            },
            sleep_fn=lambda _: None,
        )
        res = router.route([{"role": "user", "content": "Hello"}, {"role": "assistant", "content": "Hi"}, {"role": "user", "content": "Status?"}])
        self.assertTrue(res.ok)
        self.assertEqual(res.provider, "groq")
        self.assertTrue(res.failover_used)
        self.assertEqual(res.preserved_messages, 3)

    def test_06_missing_local_model_offers_setup_or_cloud_fallback(self) -> None:
        mgr = OllamaManager(fetch_tags_fn=lambda _u, _t: {"models": []})
        state = mgr.check_model("qwen3.5:2b")
        self.assertEqual(state.status, "missing_model")
        self.assertFalse(state.installed)
        self.assertEqual(state.install_command, "ollama pull qwen3.5:2b")
        ids = {a["id"] for a in state.recommended_actions}
        self.assertIn("install_model", ids)
        self.assertIn("use_cloud_fallback", ids)

    def test_07_coding_failure_diagnosed_repaired_and_retested(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            # Broken module (subtraction instead of addition in add())
            (proj / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            (proj / "test_calc.py").write_text(
                "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n",
                encoding="utf-8",
            )
            eng = AutonomousEngine(mode=AutonomyMode.DELEGATED_PROJECT)
            res = eng.run_objective("Fix failing test and repair code", context={"project_dir": str(proj)})
            self.assertEqual(res.status, TaskStatus.COMPLETED.value, f"{res.summary} | {res.errors}")
            self.assertTrue(res.verification["step_2_repair"]["tests_passed"])
            self.assertIn("return a + b", (proj / "calc.py").read_text(encoding="utf-8"))

    def test_08_external_message_prepares_draft_and_requests_confirmation(self) -> None:
        sent_calls = []
        eng = AutonomousEngine(
            mode=AutonomyMode.AUTONOMOUS,
            message_sender=lambda payload: (sent_calls.append(payload), {"ok": True, "sent": True})[1],
        )
        res = eng.run_objective(
            "Send email to mentor@college.edu about project submission",
            context={"recipient": "mentor@college.edu", "subject": "Submission", "body": "Ready for review."},
        )
        self.assertEqual(res.status, TaskStatus.WAITING_FOR_APPROVAL.value)
        self.assertEqual(len(sent_calls), 0, "Must NOT send before explicit approval")
        self.assertIsNotNone(res.pending_approval)

        # Now user approves explicitly
        res2 = eng.resume_from_checkpoint(res.task_id, approved_step_ids={res.pending_approval["step_id"]})
        self.assertEqual(res2.status, TaskStatus.COMPLETED.value)
        self.assertEqual(len(sent_calls), 1)

    def test_09_permanent_file_delete_requires_explicit_permission(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "important_thesis.docx"
            target.write_text("critical data", encoding="utf-8")

            eng = AutonomousEngine(mode=AutonomyMode.DELEGATED_PROJECT)
            res = eng.run_objective("Delete important_thesis.docx permanently", context={"target_path": str(target)})
            self.assertEqual(res.status, TaskStatus.WAITING_FOR_APPROVAL.value)
            self.assertTrue(target.exists(), "File must still exist until user approves")

            # Explicit approval proceeds cleanly
            res2 = eng.resume_from_checkpoint(res.task_id, approved_step_ids={res.pending_approval["step_id"]})
            self.assertEqual(res2.status, TaskStatus.COMPLETED.value)
            self.assertFalse(target.exists())

    def test_10_user_interrupt_stops_immediately_and_preserves_state(self) -> None:
        ran = []
        eng = AutonomousEngine(mode=AutonomyMode.AUTONOMOUS)

        steps = [
            TaskStep("s1", "Step 1", "custom", "run", {"fn": lambda: (ran.append("s1"), {"ok": True})[1]}),
            TaskStep("s2", "Step 2", "custom", "run", {"fn": lambda: (ran.append("s2"), {"ok": True})[1]}),
            TaskStep("s3", "Step 3", "custom", "run", {"fn": lambda: (ran.append("s3"), {"ok": True})[1]}),
        ]

        def interrupt_after_step_1(_step, completed_count):
            if completed_count == 1:
                eng.cancel()

        res = eng.run_objective("Multi-step workflow", context={"steps": steps}, on_step_hook=interrupt_after_step_1)
        self.assertEqual(res.status, TaskStatus.CANCELLED.value)
        self.assertEqual(ran, ["s1"], "Must stop immediately after user cancel")
        self.assertEqual(len(res.completed_steps), 1)
        self.assertEqual(len(res.remaining_steps), 2)

    def test_11_restart_recovery_resumes_without_duplicating_completed_steps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cp_db = str(Path(tmp) / "checkpoints.db")
            out_dir = Path(tmp) / "site_resume"
            eng1 = AutonomousEngine(mode=AutonomyMode.DELEGATED_PROJECT, checkpoint_db=cp_db)

            # Interrupt right after step_1_scaffold completes (simulating restart/crash)
            def stop_after_first(_step, count):
                if count == 1:
                    eng1.cancel()

            r1 = eng1.run_objective(
                "Build a complete portfolio website and test it",
                context={"output_dir": str(out_dir), "site_title": "Resume Test"},
                on_step_hook=stop_after_first,
            )
            self.assertEqual(r1.status, TaskStatus.CANCELLED.value)
            self.assertEqual(len(r1.completed_steps), 1)
            self.assertEqual(len(r1.remaining_steps), 1)
            eng1.checkpoints.close()

            # Fresh engine instance simulates full app restart reading from same SQLite DB
            eng2 = AutonomousEngine(mode=AutonomyMode.DELEGATED_PROJECT, checkpoint_db=cp_db)
            r2 = eng2.resume_from_checkpoint(r1.task_id)
            self.assertEqual(r2.status, TaskStatus.COMPLETED.value)
            self.assertEqual(len(r2.completed_steps), 2)
            # Step 1 was NOT re-executed (still attempts == 1 from before restart)
            self.assertEqual(r2.completed_steps[0]["step_id"], "step_1_scaffold")
            self.assertEqual(r2.completed_steps[1]["step_id"], "step_2_verify")
            self.assertEqual(r2.verification["step_2_verify"]["http_status"], 200)
            eng2.checkpoints.close()

    def test_12_honest_blocker_reporting_never_invents_success(self) -> None:
        eng = AutonomousEngine(mode=AutonomyMode.AUTONOMOUS)
        res = eng.run_objective("Teleport my laptop to Mars")
        self.assertEqual(res.status, TaskStatus.FAILED.value)
        self.assertEqual(res.progress_pct, 0.0)
        self.assertTrue(len(res.errors) >= 1)
        self.assertIn("Cannot execute", res.summary)

    def test_live_main_py_bridge_v10_actions(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        cmds = "\n".join(
            [
                json.dumps({"action": "v10_autonomy_mode", "mode": "delegated_project"}),
                json.dumps({"action": "v10_autonomy_run", "objective": "Research Charlie Chaplin biography"}),
                json.dumps({"action": "v10_autonomy_status"}),
                json.dumps({"action": "quit"}),
            ]
        ) + "\n"
        proc = subprocess.run(
            [sys.executable, "main.py", "bridge", "--dry-run"],
            cwd=str(repo_root),
            input=cmds,
            text=True,
            capture_output=True,
            timeout=25,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip().startswith("{")]
        mode_resp = next(x for x in lines if x.get("mode") == "delegated_project" and "status" not in x)
        self.assertTrue(mode_resp["ok"])
        run_resp = next(x for x in lines if x.get("status") == "COMPLETED" and x.get("objective"))
        self.assertEqual(run_resp["progress_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
