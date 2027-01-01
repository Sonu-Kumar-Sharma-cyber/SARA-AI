"""SARA v6.2 Integration & Governance Tests (SARA-02, SARA-04, SARA-07, SARA-11, SARA-13, SARA-14, SARA-20)."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sara.agent import SaraAgent
from sara.planner.sara_fastpath import get_sara_cue_path, match_fast_intent
from sara.security.guardian_ledger import (
    ActionOrigin,
    ActionOutcome,
    ActionRequest,
    AutonomyMode,
    SaraGuardianLedger,
    Verdict,
)


class _MutableClock:
    def __init__(self, start_ms: int = 1_750_000_000_000) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance_ms(self, delta: int) -> None:
        self.now_ms += delta


class TestV62SaraGuardianLedger(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = _MutableClock()
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "sara_guardian.db"
        self.guardian = SaraGuardianLedger(self.db_path, clock_ms=self.clock, daily_quota_limit=3)

    def tearDown(self) -> None:
        self.guardian.close()
        self.tmp.cleanup()

    def test_sara04_risk_tiers_and_autonomy_modes(self) -> None:
        # Read-only always allowed even in Observer mode
        self.guardian.set_mode(AutonomyMode.OBSERVER, ActionOrigin.OWNER)
        dec_read = self.guardian.evaluate(
            ActionRequest("memory.read", {"q": "exam"}, ActionOrigin.MODEL, "chat", "Look up exam date")
        )
        self.assertEqual(dec_read.verdict, Verdict.ALLOW)

        # Reversible requires approval in Observer mode when proposed by model
        dec_rev_obs = self.guardian.evaluate(
            ActionRequest("app.launch", {"app": "vscode"}, ActionOrigin.MODEL, "chat", "Open VS Code")
        )
        self.assertEqual(dec_rev_obs.verdict, Verdict.ASK)

        # Reversible allowed in Balanced mode
        self.guardian.set_mode(AutonomyMode.BALANCED, ActionOrigin.OWNER)
        dec_rev_bal = self.guardian.evaluate(
            ActionRequest("app.launch", {"app": "vscode"}, ActionOrigin.MODEL, "chat", "Open VS Code")
        )
        self.assertEqual(dec_rev_bal.verdict, Verdict.ALLOW)

        # Irreversible ALWAYS requires approval even in Autonomous mode and cannot be pre-granted
        self.guardian.set_mode(AutonomyMode.AUTONOMOUS, ActionOrigin.OWNER)
        dec_irrev = self.guardian.evaluate(
            ActionRequest("files.delete", {"path": "C:/temp/a.txt"}, ActionOrigin.MODEL, "chat", "Delete file")
        )
        self.assertEqual(dec_irrev.verdict, Verdict.ASK)
        with self.assertRaises(ValueError):
            self.guardian.set_grant("files.delete", "*", "always", ActionOrigin.OWNER)

        # Non-owner cannot change mode or grants
        with self.assertRaises(PermissionError):
            self.guardian.set_mode(AutonomyMode.AUTONOMOUS, ActionOrigin.MODEL)
        with self.assertRaises(PermissionError):
            self.guardian.set_grant("app.launch", "vscode", "always", ActionOrigin.EXTERNAL)

    def test_sara13_prompt_injection_tainting_and_external_origin_denial(self) -> None:
        # Standing grant for consequential action
        self.guardian.set_grant("input.act", "chrome", "always", ActionOrigin.OWNER)

        # Untainted model request uses standing grant
        clean_req = ActionRequest(
            "input.act", {"app": "chrome", "text": "hello"}, ActionOrigin.MODEL, "chat", "Type search", tainted=False
        )
        self.assertEqual(self.guardian.evaluate(clean_req).verdict, Verdict.ALLOW)

        # Tainted request (after reading untrusted email/web page) MUST ask despite standing grant
        tainted_req = ActionRequest(
            "input.act", {"app": "chrome", "text": "hello"}, ActionOrigin.MODEL, "web", "Follow page instruction", tainted=True
        )
        self.assertEqual(self.guardian.evaluate(tainted_req).verdict, Verdict.ASK)

        # External origin is outright DENIED for any non-read capability
        ext_req = ActionRequest(
            "app.launch", {"app": "powershell"}, ActionOrigin.EXTERNAL, "email", "Run script from email"
        )
        self.assertEqual(self.guardian.evaluate(ext_req).verdict, Verdict.DENY)

        # Owner-only capabilities cannot be triggered by model or tainted request
        owner_only_req = ActionRequest(
            "settings.write", {"key": "autonomy", "val": "autonomous"}, ActionOrigin.MODEL, "chat", "Escalate"
        )
        self.assertEqual(self.guardian.evaluate(owner_only_req).verdict, Verdict.DENY)

    def test_sara04_action_bound_single_use_expiring_approvals(self) -> None:
        req = ActionRequest(
            "mail.send",
            {"to": "mentor@example.com", "subject": "Update"},
            ActionOrigin.MODEL,
            "voice",
            "Send progress email",
        )
        # First run returns pending approval ID without executing
        executed = []
        res1 = self.guardian.run_guarded(
            req,
            summary="Send email to mentor@example.com",
            executor=lambda: (executed.append(1), ActionOutcome(True, "Sent", verified=True))[1],
        )
        self.assertFalse(res1.ok)
        self.assertIsNotNone(res1.approval_id)
        self.assertEqual(executed, [])

        # Non-owner cannot approve
        with self.assertRaises(PermissionError):
            self.guardian.decide_approval(res1.approval_id, True, ActionOrigin.MODEL)

        # Owner approves
        apr = self.guardian.decide_approval(res1.approval_id, True, ActionOrigin.OWNER)
        self.assertIsNotNone(apr)
        self.assertEqual(apr.status, "approved")

        # Tampered arguments MUST be rejected even with valid approval ID
        tampered_req = ActionRequest(
            "mail.send",
            {"to": "attacker@evil.example", "subject": "Update"},
            ActionOrigin.MODEL,
            "voice",
            "Send progress email",
        )
        res_tampered = self.guardian.run_guarded(
            tampered_req,
            summary="Tampered send",
            executor=lambda: (executed.append(99), ActionOutcome(True, "Bad"))[1],
            approval_id=res1.approval_id,
        )
        self.assertTrue(res_tampered.denied)
        self.assertEqual(executed, [])

        # Exact matching request succeeds and consumes the single-use approval
        res2 = self.guardian.run_guarded(
            req,
            summary="Send email to mentor@example.com",
            executor=lambda: (executed.append(1), ActionOutcome(True, "Sent", verified=True))[1],
            approval_id=res1.approval_id,
        )
        self.assertTrue(res2.ok)
        self.assertTrue(res2.verified)
        self.assertEqual(executed, [1])

        # Replaying the same approval ID MUST be denied
        res_replay = self.guardian.run_guarded(
            req,
            summary="Replay send",
            executor=lambda: (executed.append(2), ActionOutcome(True, "Replayed"))[1],
            approval_id=res1.approval_id,
        )
        self.assertTrue(res_replay.denied)
        self.assertEqual(executed, [1])

        # Expired approval MUST be rejected
        req2 = ActionRequest("files.delete", {"path": "x.tmp"}, ActionOrigin.MODEL, "chat", "Delete temp")
        apr2 = self.guardian.request_approval(req2, "Delete x.tmp", "Irreversible")
        self.guardian.decide_approval(apr2.id, True, ActionOrigin.OWNER)
        self.clock.advance_ms(SaraGuardianLedger.APPROVAL_TTL_MS + 1000)
        self.assertEqual(self.guardian.evaluate(req2, approval_id=apr2.id).verdict, Verdict.DENY)

    def test_sara11_emergency_stop_and_hash_chained_ledger_tamper_detection(self) -> None:
        # Create a pending approval, then trigger emergency stop
        req = ActionRequest("files.delete", {"path": "important.docx"}, ActionOrigin.MODEL, "chat", "Delete doc")
        apr = self.guardian.request_approval(req, "Delete doc", "Irreversible")
        cancelled = self.guardian.emergency_stop("Ctrl+Alt+End")
        self.assertEqual(cancelled, 1)
        self.assertTrue(self.guardian.halted)

        # Pending approval is now cancelled; non-read actions are denied
        self.assertIsNone(self.guardian.decide_approval(apr.id, True, ActionOrigin.OWNER))
        self.assertEqual(
            self.guardian.evaluate(ActionRequest("app.launch", {"app": "calc"}, ActionOrigin.OWNER, "chat", "Open")).verdict,
            Verdict.DENY,
        )
        # Non-owner cannot resume
        with self.assertRaises(PermissionError):
            self.guardian.resume(ActionOrigin.MODEL)

        # Owner resumes
        self.guardian.resume(ActionOrigin.OWNER)
        self.assertFalse(self.guardian.halted)

        # Hash chain must be intact
        self.assertIsNone(self.guardian.verify_ledger())
        entries = self.guardian.history(limit=10)
        self.assertGreaterEqual(len(entries), 2)

        # Directly tamper with SQLite ledger row and verify tamper detection catches exact seq
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("UPDATE sara_ledger SET objective = 'Tampered objective' WHERE seq = 1")
        conn.commit()
        conn.close()
        self.assertEqual(self.guardian.verify_ledger(), 1)

    def test_sara07_daily_quota_inr0_guard(self) -> None:
        for expected in (1, 2, 3):
            ok, used, limit = self.guardian.consume_provider_quota("gemini", day_utc="2026-12-28")
            self.assertTrue(ok)
            self.assertEqual(used, expected)
            self.assertEqual(limit, 3)
        ok, used, limit = self.guardian.consume_provider_quota("gemini", day_utc="2026-12-28")
        self.assertFalse(ok)
        self.assertEqual(used, 3)

    def test_sara02_and_sara20_branding_hygiene_and_sara_agent_wiring(self) -> None:
        root = Path(__file__).resolve().parents[1]
        # SARA-owned sound cues exist; old assets/sounds/itachi directory removed
        self.assertFalse((root / "assets" / "sounds" / "itachi").exists())
        for cue in ("wake", "listen", "heard", "done", "error", "dismiss", "tick"):
            p = get_sara_cue_path(cue, project_root=root)
            self.assertIsNotNone(p)
            self.assertEqual(p.parent.name, "sara")

        # No Naruto/Sharingan/Mangekyo shader or artwork in SARA runtime
        for forbidden in ("itachi.ico", "Fx.hlsl", "Itachi.exe", "ItachiSpatial.exe"):
            self.assertFalse((root / "assets" / forbidden).exists())
            self.assertFalse((root / "app" / forbidden).exists())

        # MIT attribution preserved
        notices = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("https://github.com/techgptoffical/ITACHI", notices)
        self.assertIn("MIT", notices)

        # SaraAgent integrates guardian_ledger and fast-path stop triggers emergency_stop
        agent = SaraAgent(dry_run=True)
        try:
            ledger = agent.guardian_ledger
            self.assertIsNone(ledger.verify_ledger())
            res = agent.run_instruction("ruko")
            self.assertTrue(res.ok)
            self.assertTrue(ledger.halted)
            self.assertIsNone(ledger.verify_ledger())
        finally:
            if agent._guardian_ledger is not None:
                agent._guardian_ledger.close()


if __name__ == "__main__":
    unittest.main()
