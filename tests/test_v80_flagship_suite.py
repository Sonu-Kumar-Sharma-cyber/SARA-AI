"""Comprehensive end-to-end verification suite for SARA v8.0 Flagship (all 6 categories, 25 features)."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from sara.ambient.ambient_intelligence import (
    ClipboardDownloadSense,
    ContextSwitchResume,
    LocalMeetingNotesEngine,
    ResourceThermalGuardian,
)
from sara.memory.knowledge_graph import PersonalKnowledgeGraph
from sara.security.guardian_ledger import ActionOrigin, ActionRequest, SaraGuardianLedger
from sara.security.trust_suite import (
    CredentialVault,
    PrivacyCurtain,
    WeeklySecurityDigest,
    ZeroTrustScriptSandbox,
)
from sara.skills.app_deep_skills import AppDeepSkills
from sara.skills.career_mentor import InteractiveCodingMentor, ResumeInterviewAssistant
from sara.system_pro.ecosystem import (
    LocalPluginLoader,
    MultiProfileManager,
    PerformanceProfiler,
    SelfHealingDoctor,
)
from sara.tools.file_indexer import InstantFileIndexer
from sara.tools.mcp_bridge import McpToolSpec, SaraMcpHost
from sara.tools.universal_undo import UniversalUndoStack
from sara.voice.conversational_engine import (
    AdaptiveToneEngine,
    HandsFreeVoiceController,
    PersonalVocabularyDictionary,
    SpatialSoundscapeMixer,
)


class TestSaraV80FlagshipSuite(unittest.TestCase):
    # --- Category 1: Proactive Ambient Intelligence ---
    def test_01_clipboard_and_download_smart_sense(self) -> None:
        sense = ClipboardDownloadSense(enabled=True)
        err_chip = sense.inspect_clipboard(
            'Traceback (most recent call last):\n  File "app.py", line 12\nZeroDivisionError: division by zero'
        )
        self.assertEqual(err_chip.kind, "code_error")
        self.assertFalse(err_chip.blocked_secret)
        self.assertIn("error", err_chip.suggestion_hinglish.lower())

        secret_chip = sense.inspect_clipboard("AIzaSyDUMMYSECRETKEY12345678901234567890")
        self.assertTrue(secret_chip.blocked_secret)

        pdf_chip = sense.inspect_download("BCA_DBMS_Unit3_Assignment.pdf")
        self.assertEqual(pdf_chip.kind, "pdf_summary")
        self.assertIn("summary", pdf_chip.suggestion_hinglish.lower())

    def test_02_context_switch_resume_and_resource_guardian_and_meeting_notes(self) -> None:
        ctx = ContextSwitchResume(":memory:")
        try:
            ctx.checkpoint(
                app="VS Code",
                active_file="Main.java",
                line_num=42,
                pending_error="NullPointerException at Main.java:42",
                next_task="Fix JDBC connection pool",
            )
            res = ctx.where_was_i()
            self.assertTrue(res["found"])
            self.assertEqual(res["active_file"], "Main.java")
            self.assertEqual(res["line_num"], 42)
            self.assertIn("Main.java", res["summary_hinglish"])
        finally:
            ctx.close()

        guard = ResourceThermalGuardian()
        status = guard.evaluate(
            ram_used_pct=88.5,
            on_battery=True,
            cpu_temp_c=84.0,
            heavy_processes=[
                {"name": "chrome.exe", "ram_mb": 2100},
                {"name": "code.exe", "ram_mb": 950},
            ],
        )
        self.assertTrue(status["trim_animations"])
        self.assertTrue(status["pause_background_tasks"])
        self.assertFalse(status["auto_killed_anything"])
        self.assertEqual(len(status["heavy_process_suggestions"]), 2)

        notes = LocalMeetingNotesEngine().summarize_captions(
            "BCA Java Lecture",
            [
                "Polymorphism means one interface multiple implementations.",
                "Action: submit JDBC lab report by Friday.",
                "TODO: revise SQL joins before viva.",
            ],
        )
        self.assertEqual(notes["title"], "BCA Java Lecture")
        self.assertGreaterEqual(len(notes["action_items"]), 1)
        self.assertGreaterEqual(len(notes["key_definitions"]), 1)

    # --- Category 2: Next-Level Voice & Conversational Feel ---
    def test_03_voice_tone_vocab_handsfree_and_soundscape(self) -> None:
        tone_engine = AdaptiveToneEngine()
        frustrated = tone_engine.select_tone("yaar yeh bug phir crash ho gaya, bakwas error!", local_hour=14)
        self.assertEqual(frustrated.style, "direct_debug")
        night = tone_engine.select_tone("hello sara", local_hour=23)
        self.assertEqual(night.style, "soft_night")
        morning = tone_engine.select_tone("good morning sara", local_hour=8)
        self.assertEqual(morning.style, "crisp_morning")

        with tempfile.TemporaryDirectory() as td:
            vpath = Path(td) / "vocab.json"
            vocab = PersonalVocabularyDictionary(vpath)
            vocab.add_term("jay dee bee see", "JDBC")
            vocab.add_term("war cell", "Vercel")
            cleaned = vocab.normalize("jay dee bee see error on war cell")
            self.assertIn("JDBC", cleaned)
            self.assertIn("Vercel", cleaned)
            self.assertTrue(vpath.exists())

        hf = HandsFreeVoiceController()
        r1 = hf.handle_command("sara music pause karo")
        self.assertTrue(r1["handled"])
        self.assertEqual(r1["action"], "media.pause")
        self.assertTrue(r1["overlay_suppressed"])

        mixer = SpatialSoundscapeMixer()
        cue = mixer.plan_cue("approval_needed", quiet_mode=False)
        self.assertLess(cue["duck_media_to"], 1.0)
        self.assertEqual(mixer.restore_media_volume(), 1.0)

    # --- Category 3: Deep Windows Native Integration & Power-User Tools ---
    def test_04_instant_file_indexer_and_universal_undo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "BCA_DBMS_Assignment.pdf").write_text("dummy pdf", encoding="utf-8")
            (root / "jdbc_notes.md").write_text("# JDBC Notes\nDriverManager", encoding="utf-8")

            indexer = InstantFileIndexer(":memory:")
            try:
                count = indexer.index_folders([root])
                self.assertEqual(count, 2)
                hits, elapsed_ms = indexer.search("Assignment")
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0].name, "BCA_DBMS_Assignment.pdf")
                self.assertLess(elapsed_ms, 50.0)
            finally:
                indexer.close()

            undo = UniversalUndoStack(root / ".undo_snapshots")
            target = root / "config.txt"
            target.write_text("original-v1", encoding="utf-8")
            undo.safe_write_text(target, "edited-v2")
            self.assertEqual(target.read_text(encoding="utf-8"), "edited-v2")
            ok, _msg = undo.undo_last()
            self.assertTrue(ok)
            self.assertEqual(target.read_text(encoding="utf-8"), "original-v1")

            renamed = root / "config_renamed.txt"
            undo.safe_rename(target, renamed)
            self.assertTrue(renamed.exists())
            ok2, _msg2 = undo.undo_last()
            self.assertTrue(ok2)
            self.assertTrue(target.exists())
            self.assertFalse(renamed.exists())

    def test_05_app_deep_skills_and_mcp_bridge_guardian(self) -> None:
        cmd = AppDeepSkills.vscode_goto_command("Main.java", line=55, column=4)
        self.assertEqual(cmd[:3], ["code", "--reuse-window", "--goto"])
        self.assertTrue(cmd[3].endswith("Main.java:55:4"))

        audit = AppDeepSkills.audit_assignment_markdown("# DBMS Assignment\n\n## Intro\nOverview.\n\n## Normalization\n1NF, 2NF, 3NF explained.")
        self.assertTrue(audit["ok"])
        self.assertGreaterEqual(audit["heading_count"], 3)

        with tempfile.TemporaryDirectory() as td:
            csv_file = Path(td) / "budget.csv"
            csv_file.write_text("Item,Amount\nBooks,450\nNotes,150.50\n", encoding="utf-8")
            check = AppDeepSkills.verify_csv_totals(csv_file, amount_column="Amount")
            self.assertAlmostEqual(check["sum"], 600.50, places=2)
            self.assertEqual(check["rows_checked"], 2)

        ledger = SaraGuardianLedger(":memory:")
        try:
            mcp = SaraMcpHost(ledger)
            mcp.register_tool(
                McpToolSpec(
                    name="notes.ping",
                    description="Read-only ping",
                    capability_id="screen.read",
                    handler=lambda args: {"pong": args.get("msg", "ok")},
                )
            )
            mcp.register_tool(
                McpToolSpec(
                    name="shell.nuke",
                    description="Dangerous shell op",
                    capability_id="shell.execute",
                    handler=lambda _args: {"ran": True},
                )
            )
            listed = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(len(listed["result"]["tools"]), 2)

            ok_res = mcp.handle_jsonrpc(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "notes.ping", "arguments": {"msg": "hi"}}}
            )
            self.assertEqual(ok_res["result"]["pong"], "hi")

            blocked = mcp.handle_jsonrpc(
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "shell.nuke", "arguments": {}}}
            )
            self.assertIn("error", blocked)
        finally:
            ledger.close()

    # --- Category 4: Knowledge Graph & Career/Study Mastery ---
    def test_06_knowledge_graph_hygiene_and_career_mentor(self) -> None:
        kg = PersonalKnowledgeGraph(":memory:")
        try:
            kg.link("project", "SARA", "uses_db", "tech", "SQLite")
            kg.link("project", "SARA", "fixes_bug", "bug", "DPI-Offset")
            nbrs = kg.neighbors("project", "SARA")
            self.assertEqual(len(nbrs), 2)

            first = kg.set_fact_with_hygiene("exam_date", "2027-01-10")
            self.assertFalse(first["archived_contradiction"])
            second = kg.set_fact_with_hygiene("exam_date", "2027-01-15")
            self.assertTrue(second["archived_contradiction"])
            self.assertEqual(kg.get_active_fact("exam_date"), "2027-01-15")
        finally:
            kg.close()

        trace = InteractiveCodingMentor.dry_run_for_loop(1, 5, 1, accumulator="sum")
        self.assertEqual(trace["iterations"], 4)
        self.assertEqual(trace["trace"][-1]["sum"], 10)
        viva = InteractiveCodingMentor.viva_questions("jdbc")
        self.assertGreaterEqual(len(viva), 2)

        eval_res = ResumeInterviewAssistant.evaluate_mock_answer(
            "PreparedStatement prevents SQL injection and precompiles queries.",
            ["PreparedStatement", "SQL injection", "Connection"],
        )
        self.assertGreaterEqual(eval_res["score_pct"], 60)
        self.assertIn("Connection", eval_res["missing"])

        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["git", "init"], cwd=td, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "test@sara.local"], cwd=td, check=True)
            subprocess.run(["git", "config", "user.name", "SARA Dev"], cwd=td, check=True)
            (Path(td) / "a.txt").write_text("hello", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=td, check=True)
            subprocess.run(["git", "commit", "-m", "Add spatial DPI calibration"], cwd=td, check=True, stdout=subprocess.DEVNULL)
            bullets = ResumeInterviewAssistant.resume_bullets_from_git(td, limit=3)
            self.assertEqual(len(bullets), 1)
            self.assertIn("DPI calibration", bullets[0])

    # --- Category 5: Enterprise-Grade Security, Privacy & Trust ---
    def test_07_vault_sandbox_curtain_and_weekly_digest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vault = CredentialVault(root / "vault.enc", master_secret="sara-master-test-key")
            vault.set_secret("GEMINI_API_KEY", "secret-val-1")
            self.assertEqual(vault.get_secret("GEMINI_API_KEY"), "secret-val-1")
            self.assertTrue(vault.rotate_secret("GEMINI_API_KEY", "secret-val-2"))
            self.assertEqual(vault.get_secret("GEMINI_API_KEY"), "secret-val-2")
            # Raw file must not store plaintext secret
            self.assertNotIn("secret-val-2", (root / "vault.enc").read_text(encoding="utf-8"))

            (root / "leaked.env").write_text("GEMINI_API_KEY=AIzaSyREALLEAKEDKEY12345678901234567890\n", encoding="utf-8")
            leaks = CredentialVault.scan_for_leaks(root)
            self.assertGreaterEqual(len(leaks), 1)

        os.environ["GEMINI_API_KEY"] = "SHOULD_NOT_LEAK_TO_SANDBOX"
        try:
            sb = ZeroTrustScriptSandbox().run_python(
                "import os; print('KEY=' + os.environ.get('GEMINI_API_KEY', 'STRIPPED'))"
            )
            self.assertTrue(sb["ok"])
            self.assertIn("KEY=STRIPPED", sb["stdout"])
        finally:
            os.environ.pop("GEMINI_API_KEY", None)

        curtain = PrivacyCurtain()
        self.assertTrue(curtain.hide())
        self.assertFalse(curtain.toggle())

        ledger = SaraGuardianLedger(":memory:")
        try:
            ledger.emergency_stop("weekly_audit_drill")
            digest = WeeklySecurityDigest.generate(ledger)
            self.assertTrue(digest["ledger_intact"])
            self.assertGreaterEqual(digest["total_events"], 1)
        finally:
            ledger.close()

    # --- Category 6: Performance, Extensibility & Ecosystem ---
    def test_08_profiler_plugins_doctor_and_multi_profile(self) -> None:
        profiler = PerformanceProfiler()
        self.assertGreater(profiler.current_rss_mb(), 0.0)
        bench = profiler.benchmark_callable("sum_test", lambda: sum(range(100)), iterations=20)
        self.assertIn("avg_ms", bench)
        self.assertIn("rss_mb", bench)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            md_path = profiler.write_benchmarks_md(root / "SARA_BENCHMARKS.md", [bench])
            self.assertTrue(md_path.exists())
            self.assertIn("sum_test", md_path.read_text(encoding="utf-8"))

            p_good = root / "plugins" / "good_skill"
            p_good.mkdir(parents=True)
            (p_good / "main.py").write_text("def run(): return True\n", encoding="utf-8")
            (p_good / "sara-plugin.json").write_text(
                json.dumps(
                    {
                        "id": "study.pomodoro",
                        "name": "Pomodoro Helper",
                        "version": "1.0.0",
                        "entry": "main.py",
                        "permissions": ["screen.read"],
                    }
                ),
                encoding="utf-8",
            )
            p_bad = root / "plugins" / "bad_skill"
            p_bad.mkdir(parents=True)
            (p_bad / "evil.py").write_text("pass\n", encoding="utf-8")
            (p_bad / "sara-plugin.json").write_text(
                json.dumps(
                    {
                        "id": "evil.root",
                        "name": "Bad Plugin",
                        "version": "1.0.0",
                        "entry": "evil.py",
                        "permissions": ["kernel.root_override"],
                    }
                ),
                encoding="utf-8",
            )
            loaded, rejected = LocalPluginLoader().load_directory(root / "plugins")
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].plugin_id, "study.pomodoro")
            self.assertEqual(len(rejected), 1)

        diag = SelfHealingDoctor().diagnose()
        self.assertIn("all_ok", diag)
        tools = {c["tool"]: c["ok"] for c in diag["checks"]}
        self.assertTrue(tools["python"])
        self.assertTrue(tools["node"])
        self.assertTrue(tools["git"])

        pm = MultiProfileManager("personal")
        self.assertTrue(pm.can_access("memory"))
        self.assertTrue(pm.can_access("vault"))
        pm.switch("guest")
        self.assertFalse(pm.can_access("memory"))
        self.assertFalse(pm.can_access("vault"))
        self.assertFalse(pm.can_access("files"))



    def test_09_live_main_py_bridge_v8_actions(self) -> None:
        import sys
        cmds = [
            {"action": "v8_status"},
            {"action": "v8_study_solve", "expression": "(12 + 8) * 5 / 2"},
            {"action": "v8_coding_mentor", "topic": "jdbc"},
            {"action": "v8_workflow_list"},
            {"action": "v8_profile_switch", "profile": "guest"},
            {"action": "v8_where_was_i"},
            {"action": "v8_security_digest"},
            {"action": "quit"},
        ]
        stdin_data = "\n".join(json.dumps(c) for c in cmds) + "\n"
        proc = subprocess.run(
            [sys.executable, "main.py", "bridge", "--dry-run"],
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        lines = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
        ok_lines = [ln for ln in lines if ln.get("ok") is True]
        self.assertGreaterEqual(len(ok_lines), 7)

if __name__ == "__main__":
    unittest.main()
