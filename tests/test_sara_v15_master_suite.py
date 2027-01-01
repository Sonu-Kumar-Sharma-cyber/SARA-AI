"""Comprehensive SARA v15.0 Master Autonomous AI Test Suite."""

import tempfile
import unittest
from pathlib import Path

from sara.agents.sara_multi_agent_system import SaraMultiAgentHub, sanitize_user_text
from sara.core.sara_diagnostics import SaraDiagnosticsEngine
from sara.core.sara_hardware_profiler import SaraHardwareProfiler
from sara.core.sara_master_orchestrator import SaraMasterOrchestrator, SaraModelRouter


class TestSaraV15MasterSuite(unittest.TestCase):
    def test_hardware_profiler_adaptive_tiers(self):
        profiler = SaraHardwareProfiler()
        low = profiler.detect(override_ram_gb=8.0, override_cores=4, override_dedicated_gpu=False)
        self.assertEqual(low.profile_name, "LOW_END")
        self.assertFalse(low.has_dedicated_gpu)
        self.assertEqual(low.ffmpeg_threads, 2)

        high = profiler.detect(override_ram_gb=32.0, override_cores=16, override_dedicated_gpu=True)
        self.assertEqual(high.profile_name, "HIGH_PERFORMANCE")
        self.assertTrue(high.hw_accel_available)

        live = profiler.detect()
        self.assertIn(live.profile_name, ("LOW_END", "BALANCED", "HIGH_PERFORMANCE"))

    def test_self_diagnostics_all_subsystems_healthy(self):
        with tempfile.TemporaryDirectory() as td:
            eng = SaraDiagnosticsEngine(log_path=Path(td) / "diag.jsonl")
            res = eng.run_full_check()
            self.assertEqual(res["total_count"], 6)
            # Hardware may be ok or degraded on busy host, never error
            for chk in res["checks"]:
                self.assertNotEqual(chk["status"], "error", f"Failed check: {chk}")
            self.assertTrue((Path(td) / "diag.jsonl").exists())

    def test_six_agent_hub_and_reversible_file_organization(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "undo.json"
            work = root / "downloads"
            work.mkdir()
            (work / "report.pdf").write_text("hello pdf", encoding="utf-8")
            (work / "photo.png").write_bytes(b"pngbytes")
            (work / "photo_copy.png").write_bytes(b"pngbytes")

            hub = SaraMultiAgentHub(journal_path=journal)
            self.assertEqual(len(hub.list_agents()), 6)

            # Browser safety
            self.assertTrue(hub.browser.validate_url("https://github.com").ok)
            self.assertFalse(hub.browser.validate_url("javascript:alert(1)").ok)

            # Multilingual computer commands
            self.assertTrue(hub.computer.interpret("क्रोम kholo").ok)
            self.assertTrue(hub.computer.interpret("awaz kam karo").ok)
            self.assertTrue(hub.computer.interpret("open ms paint").ok)

            # Duplicate detection (read-only)
            dups = hub.files.find_duplicates(work)
            self.assertTrue(dups.ok)
            self.assertEqual(len(dups.data["duplicate_groups"]), 1)

            # Reversible organize + full undo
            org = hub.files.execute_organize(work)
            self.assertTrue(org.ok)
            self.assertEqual(org.data["moved_count"], 3)
            self.assertTrue((work / "Documents" / "report.pdf").exists())
            self.assertTrue((work / "Images" / "photo.png").exists())

            undone = hub.files.undo_last_organize()
            self.assertTrue(undone.ok)
            self.assertEqual(undone.data["restored_count"], 3)
            self.assertTrue((work / "report.pdf").exists())
            self.assertTrue((work / "photo.png").exists())

    def test_research_sanitizer_strips_reasoning_and_secrets(self):
        raw = "<think>secret chain of thought</think>Summary with key AIzaSyD1234567890123456789012345"
        clean = sanitize_user_text(raw)
        self.assertNotIn("<think>", clean)
        self.assertNotIn("AIzaSyD", clean)
        self.assertIn("[REDACTED_CREDENTIAL]", clean)

    def test_master_orchestrator_cycle_approval_and_resume(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "tasks.db"
            orch = SaraMasterOrchestrator(db_path=db)

            # Ordinary task completes autonomously
            ok_res = orch.run_cycle("open chrome")
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["status"], "completed")
            self.assertEqual(ok_res["model_route"]["tier"], "local_fast")

            # Sensitive task pauses for user approval and persists as unfinished
            sens = orch.run_cycle("delete permanently old backups")
            self.assertFalse(sens["ok"])
            self.assertEqual(sens["status"], "awaiting_approval")
            self.assertTrue(sens["requires_approval"])

            unfinished = orch.list_unfinished_tasks()
            self.assertTrue(any(t["task_id"] == sens["task_id"] for t in unfinished))

            # Explicit approval resumes and completes
            resumed = orch.approve_and_resume(sens["task_id"])
            self.assertTrue(resumed["ok"])
            self.assertEqual(resumed["status"], "completed")

            # Ambient clipboard secret guard
            clip = orch.inspect_clipboard_safety("my key is sk-1234567890abcdefghij")
            self.assertTrue(clip["contains_secret"])
            self.assertFalse(clip["safe_to_store"])

    def test_model_router_circuit_breaker_for_invalid_keys(self):
        router = SaraModelRouter()
        router.mark_invalid_credential("gemini", "401 Unauthorized")
        dec = router.route("Explain quantum computing in simple Hinglish")
        self.assertEqual(dec.provider, "openai")
        self.assertIn("gemini", dec.circuit_open_providers)


if __name__ == "__main__":
    unittest.main()
