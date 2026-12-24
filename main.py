"""SARA v2.5 CLI & streaming Electron bridge entry point."""
from __future__ import annotations

import argparse
import json
import sys

from sara import SaraAgent
from system.diagnostics import format_doctor_report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sara", description="SARA v2.5 — Smart Autonomous Responsive Assistant")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("doctor", help="Run SARA system diagnostics")
    sub.add_parser("status", help="Show masked SARA configuration and status")
    run_p = sub.add_parser("run", help="Execute a natural-language instruction")
    run_p.add_argument("instruction", help="Instruction for SARA")
    run_p.add_argument("--dry-run", action="store_true", help="Do not send real OS input")
    sub.add_parser("bridge", help="Run JSON-lines streaming bridge for SARA Electron UI")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd or "doctor"

    def _emit_event(ev: dict) -> None:
        if cmd == "bridge":
            print(json.dumps(ev, ensure_ascii=False), flush=True)

    agent = SaraAgent(dry_run=getattr(args, "dry_run", False), on_status_event=_emit_event)
    try:
        if cmd == "doctor":
            print(format_doctor_report(agent.doctor()))
            return 0
        if cmd == "status":
            print(json.dumps(agent.settings.masked_summary(), indent=2))
            return 0
        if cmd == "run":
            res = agent.run_instruction(args.instruction)
            print(json.dumps({
                "ok": res.ok,
                "used_fast_path": res.used_fast_path,
                "task_type": res.classification.task_type.value,
                "summary": res.summary,
                "notices": res.notices,
            }, indent=2, ensure_ascii=False))
            return 0 if res.ok else 1
        if cmd == "bridge":
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue
                req = json.loads(line)
                action = req.get("action")
                if action == "doctor":
                    resp = agent.doctor().to_dict()
                elif action == "run":
                    r = agent.run_instruction(str(req.get("instruction", "")))
                    resp = {"ok": r.ok, "used_fast_path": r.used_fast_path, "summary": r.summary, "notices": r.notices}
                elif action == "pause":
                    agent.cancellation.pause()
                    resp = {"ok": True, "paused": True}
                elif action == "resume":
                    agent.cancellation.resume()
                    resp = {"ok": True, "paused": False}
                elif action == "abort":
                    agent.cancellation.abort()
                    agent.videos.ff.cancel_active()
                    resp = {"ok": True, "aborted": True}
                elif action == "quit":
                    print(json.dumps({"ok": True, "event": "shutdown"}), flush=True)
                    break
                else:
                    resp = {"ok": False, "error": f"Unknown bridge action: {action}"}
                print(json.dumps(resp, ensure_ascii=False), flush=True)
            return 0
        return 0
    finally:
        agent.shutdown(reason="cli_exit")


if __name__ == "__main__":
    raise SystemExit(main())
