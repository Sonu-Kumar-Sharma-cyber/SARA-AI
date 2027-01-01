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
    bridge_p = sub.add_parser("bridge", help="Run JSON-lines streaming bridge for SARA Electron UI")
    bridge_p.add_argument("--dry-run", action="store_true", help="Do not send real OS input")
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
                elif action == "guardian_evaluate":
                    from sara.security.guardian_ledger import ActionOrigin, ActionRequest
                    r_obj = ActionRequest(
                        capability=str(req.get("capability", "")),
                        args=req.get("args", {}),
                        origin=ActionOrigin(str(req.get("origin", "model")).lower()),
                        trigger=str(req.get("trigger", "bridge")),
                        objective=str(req.get("objective", "")),
                        tainted=bool(req.get("tainted", False)),
                    )
                    dec = agent.guardian_ledger.evaluate(r_obj, approval_id=req.get("approval_id"))
                    resp = {"ok": True, "verdict": dec.verdict.value, "reason": dec.reason, "approval_id": dec.approval_id}
                elif action == "guardian_verify":
                    broken = agent.guardian_ledger.verify_ledger()
                    resp = {"ok": broken is None, "intact": broken is None, "broken_seq": broken}
                elif action == "guardian_emergency_stop":
                    cancelled = agent.guardian_ledger.emergency_stop(str(req.get("how", "bridge")))
                    agent.cancellation.abort()
                    resp = {"ok": True, "halted": True, "cancelled_approvals": cancelled}
                elif action == "daily_briefing":
                    resp = {"ok": True, **agent.daily_planner.to_dict()}
                elif action == "add_task":
                    t = agent.daily_planner.add_task(
                        str(req.get("title", "")),
                        category=str(req.get("category", "general")),
                        due_iso=req.get("due_iso"),
                        priority=int(req.get("priority", 2)),
                    )
                    resp = {"ok": True, "task_id": t.id, "title": t.title}
                elif action == "focus_start":
                    fs = agent.daily_planner.start_focus(int(req.get("minutes", 25)), str(req.get("label", "Deep Focus")))
                    resp = {"ok": True, "active": fs.active, "label": fs.label, "remaining_minutes": fs.remaining_minutes}
                elif action == "screen_copilot":
                    ins = agent.screen_copilot.analyze(
                        window_title=str(req.get("window_title", "")),
                        process_name=str(req.get("process_name", "")),
                        accessible_text=str(req.get("accessible_text", "")),
                        user_query=str(req.get("query", "")),
                    )
                    resp = {"ok": True, "app_context": ins.app_context, "privacy_quiet": ins.privacy_quiet, "spatial_mark": ins.to_spatial_mark()}
                elif action == "v8_status":
                    from sara.system_pro.ecosystem import MultiProfileManager, SelfHealingDoctor
                    from sara.voice.model_wizard import LocalVoiceModelWizard
                    from sara.security.trust_suite import WeeklySecurityDigest
                    if not hasattr(agent, "_v8_profiles"):
                        agent._v8_profiles = MultiProfileManager("personal")
                    resp = {
                        "ok": True,
                        "version": "8.0.0",
                        "profile": agent._v8_profiles.active_profile,
                        "autonomy": getattr(getattr(agent.guardian_ledger, "mode", None), "value", "balanced"),
                        "digest": WeeklySecurityDigest.generate(agent.guardian_ledger),
                        "doctor": SelfHealingDoctor().diagnose(),
                        "voice_bundle": LocalVoiceModelWizard().recommend(),
                    }
                elif action == "v8_file_search":
                    from pathlib import Path as _P
                    from sara.tools.file_indexer import InstantFileIndexer
                    q = str(req.get("query", "")).strip()
                    home = _P.home()
                    folders = [d for d in (home / "Desktop", home / "Documents", home / "Downloads") if d.exists()]
                    idx = InstantFileIndexer(":memory:")
                    try:
                        total = idx.index_folders(folders, max_files=2000)
                        hits, ms = idx.search(q or "sara", limit=8)
                        resp = {
                            "ok": True,
                            "indexed": total,
                            "elapsed_ms": round(ms, 2),
                            "hits": [{"name": h.name, "path": h.path, "ext": h.ext} for h in hits],
                        }
                    finally:
                        idx.close()
                elif action == "v8_study_flashcards":
                    from sara.skills.study_engine import StudyExamEngine
                    text = str(req.get("text", "")).strip() or "Normalization: Organizing DB tables to reduce redundancy. JDBC: Java Database Connectivity API for SQL."
                    cards = [c.__dict__ if hasattr(c, '__dict__') else c for c in StudyExamEngine().generate_flashcards(text)]
                    resp = {"ok": True, "cards": cards}
                elif action == "v8_study_solve":
                    from sara.skills.study_engine import StudyExamEngine
                    expr = str(req.get("expression", "(12 + 8) * 5 / 2")).strip()
                    resp = {"ok": True, **StudyExamEngine().solve_numerical(expr)}
                elif action == "v8_coding_mentor":
                    from sara.skills.career_mentor import InteractiveCodingMentor
                    topic = str(req.get("topic", "jdbc")).strip()
                    resp = {
                        "ok": True,
                        "dry_run": InteractiveCodingMentor.dry_run_for_loop(1, 5, 1, accumulator="sum"),
                        "viva": InteractiveCodingMentor.viva_questions(topic),
                    }
                elif action == "v8_workflow_list":
                    from sara.skills.workflow_library import WorkflowSkillsLibrary
                    lib = WorkflowSkillsLibrary()
                    resp = {"ok": True, "workflows": [w.name if hasattr(w, 'name') else str(w) for w in lib.list_workflows()]}
                elif action == "v8_profile_switch":
                    from sara.system_pro.ecosystem import MultiProfileManager
                    if not hasattr(agent, "_v8_profiles"):
                        agent._v8_profiles = MultiProfileManager("personal")
                    resp = {"ok": True, **agent._v8_profiles.switch(str(req.get("profile", "personal")))}
                elif action == "v8_security_digest":
                    from sara.security.trust_suite import WeeklySecurityDigest
                    resp = {"ok": True, **WeeklySecurityDigest.generate(agent.guardian_ledger)}
                elif action == "v8_where_was_i":
                    from sara.ambient.ambient_intelligence import ContextSwitchResume
                    if not hasattr(agent, "_v8_resume"):
                        agent._v8_resume = ContextSwitchResume(":memory:")
                        agent._v8_resume.checkpoint(
                            app="SARA Studio",
                            active_file="Main.java",
                            line_num=14,
                            pending_error="NullPointerException check",
                            next_task="Continue BCA study setup",
                        )
                    resp = {"ok": True, **agent._v8_resume.where_was_i()}
                elif action == "v8_resource_check":
                    from sara.ambient.ambient_intelligence import ResourceThermalGuardian
                    resp = {"ok": True, **ResourceThermalGuardian().evaluate(ram_used_pct=float(req.get("ram_pct", 62.0)), on_battery=bool(req.get("on_battery", False)))}
                elif action == "v9_status":
                    from sara.intelligence.provider_router import ProviderRouter
                    from sara.intelligence.ollama_manager import OllamaManager
                    from sara.diagnostics.error_center import ErrorCenter
                    if not hasattr(agent, "_v9_errors"):
                        agent._v9_errors = ErrorCenter()
                    if not hasattr(agent, "_v9_router"):
                        agent._v9_router = ProviderRouter(error_center=agent._v9_errors)
                    if not hasattr(agent, "_v9_ollama"):
                        agent._v9_ollama = OllamaManager(error_center=agent._v9_errors)
                    resp = {
                        "ok": True,
                        "version": "9.0.0",
                        "providers": agent._v9_router.status(),
                        "ollama": agent._v9_ollama.check_model(str(req.get("model", "qwen3.5:2b"))).to_dict(),
                        "diagnostics_count": len(agent._v9_errors.recent(50)),
                    }
                elif action == "v9_providers_status":
                    from sara.intelligence.provider_router import ProviderRouter
                    from sara.diagnostics.error_center import ErrorCenter
                    if not hasattr(agent, "_v9_errors"):
                        agent._v9_errors = ErrorCenter()
                    if not hasattr(agent, "_v9_router"):
                        agent._v9_router = ProviderRouter(error_center=agent._v9_errors)
                    resp = {"ok": True, **agent._v9_router.status()}
                elif action == "v9_provider_priority":
                    from sara.intelligence.provider_router import ProviderRouter
                    from sara.diagnostics.error_center import ErrorCenter
                    if not hasattr(agent, "_v9_errors"):
                        agent._v9_errors = ErrorCenter()
                    if not hasattr(agent, "_v9_router"):
                        agent._v9_router = ProviderRouter(error_center=agent._v9_errors)
                    order = req.get("priority") or []
                    new_order = agent._v9_router.set_priority(order) if isinstance(order, list) else agent._v9_router.status()["priority"]
                    resp = {"ok": True, "priority": new_order}
                elif action == "v9_ollama_status":
                    from sara.intelligence.ollama_manager import OllamaManager
                    from sara.diagnostics.error_center import ErrorCenter
                    if not hasattr(agent, "_v9_errors"):
                        agent._v9_errors = ErrorCenter()
                    if not hasattr(agent, "_v9_ollama"):
                        agent._v9_ollama = OllamaManager(error_center=agent._v9_errors)
                    model = str(req.get("model", "qwen3.5:2b"))
                    resp = {"ok": True, **agent._v9_ollama.check_model(model).to_dict()}
                elif action == "v9_research_query":
                    from sara.research.research_engine import ResearchEngine
                    q = str(req.get("query", "RTX 5080"))
                    payload = ResearchEngine().build_payload(
                        q,
                        external_facts=req.get("external_facts"),
                        sources=req.get("sources"),
                        photos=req.get("photos"),
                    )
                    resp = {"ok": True, "payload": payload.to_dict()}
                elif action == "v9_sanitize_text":
                    from sara.ui_text.sanitizer import sanitize_text
                    raw = req.get("text", "")
                    resp = {"ok": True, "text": sanitize_text(raw, is_streaming=bool(req.get("is_streaming", False)))}
                elif action == "v9_pilot_check":
                    from sara.pilot.safety_pilot import PilotAction, SafetyPilot
                    if not hasattr(agent, "_v9_pilot"):
                        agent._v9_pilot = SafetyPilot()
                    act = PilotAction(
                        kind=str(req.get("kind", "key_combo")),
                        target=str(req.get("target", "")),
                        keys=str(req.get("keys", "")),
                        command=str(req.get("command", "")),
                        app_context=str(req.get("app_context", "")),
                    )
                    resp = {"ok": True, **agent._v9_pilot.evaluate(act).to_dict()}
                elif action == "v9_diagnostics":
                    from sara.diagnostics.error_center import ErrorCenter
                    if not hasattr(agent, "_v9_errors"):
                        agent._v9_errors = ErrorCenter()
                    resp = {"ok": True, "entries": agent._v9_errors.recent(int(req.get("limit", 30)))}
                elif action.startswith(("v10_", "v13_")):
                    from sara.autonomy.engine import AutonomousEngine
                    if not hasattr(agent, "_v10_engine"):
                        agent._v10_engine = AutonomousEngine()
                    eng = agent._v10_engine
                    if action == "v10_autonomy_status":
                        resp = eng.dashboard_status()
                    elif action == "v10_autonomy_mode":
                        resp = eng.set_mode(str(req.get("mode", "autonomous")))
                    elif action == "v10_autonomy_run":
                        obj = str(req.get("objective", "")).strip()
                        ctx = req.get("context") if isinstance(req.get("context"), dict) else {}
                        approved = set(req.get("approved_step_ids") or [])
                        res = eng.run_objective(obj, context=ctx, approved_step_ids=approved)
                        resp = {"ok": res.status in ("COMPLETED", "WAITING_FOR_APPROVAL"), **res.to_dict()}
                    elif action == "v10_autonomy_approve":
                        tid = str(req.get("task_id", "")).strip()
                        sid = str(req.get("step_id", "")).strip()
                        res = eng.resume_from_checkpoint(tid, approved_step_ids={sid} if sid else set())
                        resp = {"ok": res.status in ("COMPLETED", "WAITING_FOR_APPROVAL"), **res.to_dict()}
                    elif action == "v10_autonomy_pause":
                        resp = eng.pause()
                    elif action == "v10_autonomy_resume":
                        resp = eng.resume()
                    elif action == "v10_autonomy_cancel":
                        resp = eng.cancel()
                    elif action == "v10_autonomy_checkpoints":
                        resp = {"ok": True, "checkpoints": eng.checkpoints.list_recent(int(req.get("limit", 15)))}
                    elif action == "v10_proactive_scan":
                        resp = eng.proactive_opportunities(opt_in_enabled=bool(req.get("opt_in", True)))
                    elif action == "v10_memory_list":
                        resp = {"ok": True, "memories": eng.memory.retrieve(query=str(req.get("query", "")), limit=int(req.get("limit", 20)))}
                    elif action == "v13_guardian_status":
                        from sara.guardian.sara_guardian_core import SaraGuardianCore
                        if not hasattr(main, "_guardian_v13"):
                            from pathlib import Path as _GPath; db_loc = _GPath.home() / ".sara" / "sara_guardian_ledger.db"
                            db_loc.parent.mkdir(parents=True, exist_ok=True)
                            main._guardian_v13 = SaraGuardianCore(db_path=db_loc)
                        g = main._guardian_v13
                        resp = {"ok": True, "mode": g.mode.value, "halted": g.halted, "chain_valid": g.verify_chain()}
                    elif action == "v13_guardian_eval":
                        from sara.guardian.sara_guardian_core import ActionRequest, Autonomy, Origin, SaraGuardianCore
                        if not hasattr(main, "_guardian_v13"):
                            from pathlib import Path as _GPath; db_loc = _GPath.home() / ".sara" / "sara_guardian_ledger.db"
                            db_loc.parent.mkdir(parents=True, exist_ok=True)
                            main._guardian_v13 = SaraGuardianCore(db_path=db_loc)
                        g = main._guardian_v13
                        if req.get("mode"):
                            g.mode = Autonomy(str(req["mode"]).lower())
                        dec = g.evaluate(
                            ActionRequest(
                                capability=str(req.get("capability", "")),
                                args=req.get("args", {}),
                                origin=Origin(str(req.get("origin", "owner")).lower()),
                                trigger=str(req.get("trigger", "bridge")),
                                objective=str(req.get("objective", "")),
                                tainted=bool(req.get("tainted", False)),
                                named=bool(req.get("named", False)),
                            ),
                            approval_id=req.get("approval_id"),
                        )
                        resp = {"ok": True, "verdict": dec.verdict.value, "reason": dec.reason, "halted": g.halted, "chain_valid": g.verify_chain()}
                    elif action == "v13_guardian_stop":
                        from sara.guardian.sara_guardian_core import SaraGuardianCore
                        if not hasattr(main, "_guardian_v13"):
                            from pathlib import Path as _GPath; db_loc = _GPath.home() / ".sara" / "sara_guardian_ledger.db"
                            db_loc.parent.mkdir(parents=True, exist_ok=True)
                            main._guardian_v13 = SaraGuardianCore(db_path=db_loc)
                        main._guardian_v13.emergency_stop(str(req.get("how", "owner_hotkey")))
                        resp = {"ok": True, "halted": True}
                    elif action == "v13_guardian_resume":
                        from sara.guardian.sara_guardian_core import Origin, SaraGuardianCore
                        if hasattr(main, "_guardian_v13"):
                            main._guardian_v13.resume(Origin(str(req.get("by", "owner")).lower()))
                        resp = {"ok": True, "halted": False}
                    elif action == "v13_guardian_ledger":
                        from sara.guardian.sara_guardian_core import SaraGuardianCore
                        if not hasattr(main, "_guardian_v13"):
                            from pathlib import Path as _GPath; db_loc = _GPath.home() / ".sara" / "sara_guardian_ledger.db"
                            db_loc.parent.mkdir(parents=True, exist_ok=True)
                            main._guardian_v13 = SaraGuardianCore(db_path=db_loc)
                        g = main._guardian_v13
                        resp = {"ok": True, "chain_valid": g.verify_chain(), "entries": g.recent_ledger(int(req.get("limit", 25)))}
                    elif action == "v13_plan_day":
                        from datetime import datetime
                        from sara.planning.sara_planner import ScheduledTask, plan_day
                        raw_tasks = req.get("tasks") or []
                        tasks = [
                            ScheduledTask(
                                task_id=str(t.get("id", f"t{i}")),
                                title=str(t.get("title", "Task")),
                                duration_minutes=float(t.get("duration_minutes", 30)),
                                deadline=datetime.fromisoformat(t["deadline"]) if t.get("deadline") else None,
                            )
                            for i, t in enumerate(raw_tasks)
                        ]
                        now_dt = datetime.fromisoformat(req["now"]) if req.get("now") else datetime.now()
                        blocks = plan_day(tasks, now=now_dt)
                        resp = {
                            "ok": True,
                            "blocks": [
                                {"task_id": b.task_id, "title": b.title, "start": b.start.isoformat(), "end": b.end.isoformat(), "at_risk": b.at_risk}
                                for b in blocks
                            ],
                        }
                    elif action == "v10_paint_shape":
                        from sara.tools.live_painter import LivePainter, SUPPORTED_SHAPES
                        painter = LivePainter()
                        shape = str(req.get("shape", "house")).strip()
                        size = float(req.get("size", 0.72))
                        sw = req.get("screen_width")
                        sh = req.get("screen_height")
                        plan = painter.build_plan(
                            shape,
                            size=size,
                            screen_width=int(sw) if sw else None,
                            screen_height=int(sh) if sh else None,
                        )
                        resp = {"ok": True, "supported_shapes": list(SUPPORTED_SHAPES), **plan.to_dict()}
                    elif action == "v10_memory_delete":
                        resp = eng.memory.delete(int(req.get("mem_id", 0)))
                    else:
                        resp = {"ok": False, "error": f"Unknown v10 action: {action}"}
                elif action.startswith("v11_"):
                    from pathlib import Path as _Path
                    from sara.hyperspeed import HyperSpeedEngine
                    if not hasattr(agent, "_v11_engine"):
                        agent._v11_engine = HyperSpeedEngine(
                            trace_log_path=_Path("data") / "hyperspeed_traces.jsonl"
                        )
                    hs = agent._v11_engine
                    if action == "v11_status":
                        resp = hs.status()
                    elif action == "v11_observe_context":
                        items = hs.observe_context(
                            active_process=str(req.get("active_process", "")),
                            active_title=str(req.get("active_title", "")),
                            active_workspace=str(req.get("active_workspace", "")),
                            clipboard_text=req.get("clipboard_text"),
                        )
                        resp = {"ok": True, "predictions": items, "hud_suggestions": hs.anticipation.hud_suggestions(2)}
                    elif action == "v11_stream_utterance":
                        partials = req.get("partials") or []
                        final_txt = str(req.get("final_text", "")).strip()
                        resp = hs.process_streaming_utterance(
                            [str(p) for p in partials],
                            final_txt,
                            explicit_approval=bool(req.get("explicit_approval", False)),
                        )
                    elif action == "v11_route":
                        r = hs.router.route(str(req.get("text", "")), is_partial=bool(req.get("is_partial", False)))
                        resp = {"ok": True, "routed": r.to_dict()}
                    elif action == "v11_traces":
                        resp = {"ok": True, "traces": hs.tracer.recent(int(req.get("limit", 15))), "summary": hs.tracer.summarize().to_dict()}
                    else:
                        resp = {"ok": False, "error": f"Unknown v11 action: {action}"}
                elif action.startswith("v15_"):
                    from sara.core.sara_master_orchestrator import SaraMasterOrchestrator
                    from sara.core.sara_diagnostics import SaraDiagnosticsEngine
                    if not hasattr(agent, "_v15_master"):
                        agent._v15_master = SaraMasterOrchestrator()
                    master = agent._v15_master
                    if action == "v15_master_cycle":
                        resp = master.run_cycle(
                            str(req.get("goal", "")),
                            context=req.get("context") or {},
                            approved=bool(req.get("approved", False)),
                            needs_vision=bool(req.get("needs_vision", False)),
                        )
                    elif action == "v15_hardware_profile":
                        resp = {"ok": True, "hardware": master.hardware.detect().to_dict()}
                    elif action == "v15_diagnostics":
                        resp = SaraDiagnosticsEngine().run_full_check()
                    elif action == "v15_agents_status":
                        resp = {"ok": True, "agents": master.agents.list_agents()}
                    elif action == "v15_file_organize_preview":
                        resp = master.agents.files.preview_organize(str(req.get("folder", ""))).to_dict()
                    elif action == "v15_file_organize_execute":
                        resp = master.agents.files.execute_organize(str(req.get("folder", ""))).to_dict()
                    elif action == "v15_file_undo":
                        resp = master.agents.files.undo_last_organize().to_dict()
                    elif action == "v15_file_duplicates":
                        resp = master.agents.files.find_duplicates(str(req.get("folder", ""))).to_dict()
                    elif action == "v15_unfinished_tasks":
                        resp = {"ok": True, "tasks": master.list_unfinished_tasks()}
                    elif action == "v15_approve_resume":
                        resp = master.approve_and_resume(str(req.get("task_id", "")))
                    elif action == "v15_clipboard_safety":
                        resp = {"ok": True, **master.inspect_clipboard_safety(str(req.get("text", "")))}
                    elif action == "v15_model_route":
                        r = master.router.route(str(req.get("goal", "")), needs_vision=bool(req.get("needs_vision", False)))
                        resp = {"ok": True, "route": r.to_dict()}
                    else:
                        resp = {"ok": False, "error": f"Unknown v15 action: {action}"}
                elif action.startswith("v16_") or action.startswith("v17_"):
                    from sara.precision import (
                        SaraIdempotencyGuard,
                        compact_step_history,
                        decode_json_strings,
                        map_crop_to_original,
                        verify_visual_effect,
                        zoom_screenshot_region,
                    )
                    import base64 as _b64
                    if not hasattr(agent, "_v16_idem"):
                        agent._v16_idem = SaraIdempotencyGuard()
                    if action == "v17_noca_status":
                        from sara.noca_engine import get_sara_noca_engine
                        resp = get_sara_noca_engine().status()
                    elif action == "v17_noca_repair":
                        from sara.noca_engine import get_sara_noca_engine
                        resp = get_sara_noca_engine().repair_tool_args(req.get("args", {}), req.get("schema"))
                    elif action == "v17_noca_write_check":
                        from sara.noca_engine import get_sara_noca_engine
                        resp = get_sara_noca_engine().check_write_safety(str(req.get("path", "")))
                    elif action == "v16_precision_status":
                        resp = {
                            "ok": True,
                            "engine": "SARA Precision Engine v16.0",
                            "capabilities": [
                                "zoom_screenshot_region",
                                "map_crop_to_original",
                                "decode_json_strings",
                                "idempotency_guard",
                                "verify_visual_effect",
                                "compact_step_history",
                            ],
                        }
                    elif action == "v16_repair_args":
                        repaired, log = decode_json_strings(req.get("args", {}), req.get("schema", {}))
                        resp = {"ok": True, "args": repaired, "repaired_paths": log}
                    elif action == "v16_zoom_region":
                        img_raw = _b64.b64decode(req["image_b64"]) if req.get("image_b64") else req.get("image_path")
                        resp = zoom_screenshot_region(
                            img_raw,
                            x=float(req.get("x", 0)),
                            y=float(req.get("y", 0)),
                            width=float(req.get("width", 100)),
                            height=float(req.get("height", 100)),
                            output_width=int(req.get("output_width", 1024)),
                            coordinate_scale=req.get("coordinate_scale"),
                        )
                    elif action == "v16_map_crop_point":
                        pt = map_crop_to_original(float(req["crop_x"]), float(req["crop_y"]), req["coordinate_mapping"])
                        resp = {"ok": True, **pt}
                    elif action == "v16_verify_effect":
                        b_raw = _b64.b64decode(req["before_b64"])
                        a_raw = _b64.b64decode(req["after_b64"])
                        resp = verify_visual_effect(b_raw, a_raw, change_threshold=float(req.get("threshold", 1.2)))
                    elif action == "v16_idempotent_check":
                        resp = {"ok": True, **agent._v16_idem.check_or_record(str(req.get("key", "")), req.get("result"))}
                    elif action == "v16_compact_steps":
                        resp = {"ok": True, "steps": compact_step_history(req.get("steps") or [], keep_recent=int(req.get("keep_recent", 8)))}
                    else:
                        resp = {"ok": False, "error": f"Unknown v16 action: {action}"}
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
