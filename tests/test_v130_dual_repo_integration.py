import json
import subprocess
import sys
import unittest
from datetime import datetime, time
from pathlib import Path

from sara.guardian.sara_guardian_core import (
    ActionRequest,
    Autonomy,
    Origin,
    SaraGuardianCore,
    Verdict,
)
from sara.planning.sara_planner import SaraRoutine, ScheduledTask, SaraWorkTime, TimeSpan, plan_day


class TestSaraV130DualRepoIntegration(unittest.TestCase):
    def test_guardian_risk_taint_approval_and_hash_chain(self) -> None:
        g = SaraGuardianCore(db_path=":memory:", mode=Autonomy.BALANCED)
        # 1. External prompt injection MUST be denied for non-read actions
        ext_dec = g.evaluate(ActionRequest("files.delete", {"path": "C:/important"}, origin=Origin.EXTERNAL))
        self.assertEqual(ext_dec.verdict, Verdict.DENY)

        # 2. Tainted consequential action MUST ask owner even in autonomous mode
        g.mode = Autonomy.AUTONOMOUS
        tainted_dec = g.evaluate(ActionRequest("files.write", {"path": "a.txt"}, origin=Origin.MODEL, tainted=True))
        self.assertEqual(tainted_dec.verdict, Verdict.ASK)

        # 3. Irreversible action requires single-use argument-bound approval
        req = ActionRequest("mail.send", {"to": "boss@example.com", "body": "Hi"}, origin=Origin.MODEL)
        self.assertEqual(g.evaluate(req).verdict, Verdict.ASK)
        apr = g.request_approval(req, "Send email", "Irreversible")
        self.assertTrue(g.decide_approval(apr.id, True, by=Origin.OWNER))
        # Wrong arguments cannot redeem approval
        wrong = ActionRequest("mail.send", {"to": "attacker@example.com", "body": "Hi"}, origin=Origin.MODEL)
        self.assertEqual(g.evaluate(wrong, approval_id=apr.id).verdict, Verdict.DENY)
        # Exact arguments redeem once, second replay fails
        self.assertEqual(g.evaluate(req, approval_id=apr.id).verdict, Verdict.ALLOW)
        self.assertEqual(g.evaluate(req, approval_id=apr.id).verdict, Verdict.DENY)

        # 4. Emergency stop blocks non-read and requires owner to resume
        g.emergency_stop("Esc")
        self.assertEqual(g.evaluate(ActionRequest("app.launch", {"app": "notepad"}, origin=Origin.OWNER)).verdict, Verdict.DENY)
        self.assertEqual(g.evaluate(ActionRequest("memory.read", {}, origin=Origin.OWNER)).verdict, Verdict.ALLOW)
        with self.assertRaises(PermissionError):
            g.resume(Origin.MODEL)
        g.resume(Origin.OWNER)
        self.assertEqual(g.evaluate(ActionRequest("app.launch", {"app": "notepad"}, origin=Origin.OWNER)).verdict, Verdict.ALLOW)

        # 5. Hash-chained audit ledger integrity verified
        self.assertTrue(g.verify_chain())
        g.close()

    def test_planner_worktime_back_scheduler(self) -> None:
        routine = SaraRoutine(home=time(13, 0), work_start=time(15, 0), work_end=time(21, 0))
        busy = [TimeSpan(datetime(2026, 12, 30, 17, 0), datetime(2026, 12, 30, 18, 0))]
        wt = SaraWorkTime(routine, busy)
        spans = wt.day_free_spans(datetime(2026, 12, 30).date())
        self.assertEqual(len(spans), 2)
        self.assertEqual(spans[0].minutes, 120.0)
        self.assertEqual(spans[1].minutes, 180.0)

        blocks = plan_day(
            [
                ScheduledTask("t1", "Finish SARA UI", 90, deadline=datetime(2026, 12, 30, 19, 0)),
                ScheduledTask("t2", "Record demo", 60, deadline=datetime(2026, 12, 30, 21, 0)),
            ],
            now=datetime(2026, 12, 30, 15, 0),
            routine=routine,
            busy=busy,
        )
        self.assertEqual(len(blocks), 2)
        self.assertFalse(blocks[0].at_risk)
        self.assertFalse(blocks[1].at_risk)

    def test_main_py_bridge_v13_guardian_and_planner(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            [sys.executable, str(repo_root / "main.py"), "bridge"],
            input=(
                json.dumps({"action": "v13_guardian_eval", "capability": "files.delete", "origin": "external"}) + "\n"
                + json.dumps({"action": "v13_plan_day", "now": "2026-12-30T15:00:00", "tasks": [{"id": "1", "title": "Ship SARA", "duration_minutes": 45}]}) + "\n"
                + json.dumps({"action": "quit"}) + "\n"
            ),
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip().startswith("{")]
        self.assertGreaterEqual(len(lines), 2)
        self.assertEqual(lines[0]["verdict"], "deny")
        self.assertTrue(lines[0]["chain_valid"])
        self.assertTrue(lines[1]["ok"])
        self.assertEqual(len(lines[1]["blocks"]), 1)


if __name__ == "__main__":
    unittest.main()
