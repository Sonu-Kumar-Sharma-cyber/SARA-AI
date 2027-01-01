"""Independent Multi-Criteria Decision Engine & Objective Planner — SARA v10.0.

Evaluates candidate tools/approaches across relevance, reliability, speed,
resource consumption, cost, security, reversibility, and probability of success
(Section 3) before decomposing an objective into executable TaskSteps.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sara.autonomy.types import ActionOption, DecisionRecord, TaskStep


class DecisionEngine:
    """Scores candidate approaches and decomposes objectives into structured plans."""

    @staticmethod
    def evaluate_options(stage: str, options: Sequence[ActionOption]) -> Tuple[ActionOption, DecisionRecord]:
        scored = sorted(options, key=lambda o: o.score(), reverse=True)
        chosen = scored[0]
        record = DecisionRecord(
            stage=stage,
            chosen=chosen.name,
            score=chosen.score(),
            alternatives=[{"name": o.name, "score": o.score(), "tool": o.tool} for o in scored],
            reason=chosen.rationale or f"Highest multi-criteria score ({chosen.score()}) balancing reliability, security, and speed.",
        )
        return chosen, record

    def plan_objective(
        self,
        objective: str,
        *,
        context: Optional[Dict[str, Any]] = None,
    ) -> Tuple[List[TaskStep], List[DecisionRecord]]:
        ctx = dict(context or {})
        obj = (objective or "").strip()
        low = obj.lower()
        decisions: List[DecisionRecord] = []

        # 1. Permanent deletion request -> inspect first, then require explicit permission
        if re.search(r"\b(delete|remove permanently|erase|wipe)\b", low):
            target = str(ctx.get("target_path") or "")
            opt, dec = self.evaluate_options(
                "file_deletion_strategy",
                [
                    ActionOption(
                        name="inspect_then_confirm_delete",
                        worker="computer",
                        tool="safe_delete_with_approval",
                        relevance=1.0,
                        reliability=0.95,
                        security=1.0,
                        reversibility=0.9,
                        success_prob=0.95,
                        rationale="Always inspect target and require explicit approval before permanent deletion.",
                    ),
                    ActionOption(
                        name="blind_shell_rm",
                        worker="computer",
                        tool="raw_shell",
                        relevance=0.7,
                        reliability=0.6,
                        security=0.1,
                        reversibility=0.0,
                        success_prob=0.5,
                        rationale="Unsafe irreversible deletion without verification.",
                    ),
                ],
            )
            decisions.append(dec)
            return [
                TaskStep(
                    step_id="step_1_inspect",
                    title="Inspect target before deletion",
                    worker="computer",
                    action="inspect_path",
                    params={"target_path": target},
                    action_category="safe_read",
                    reversible=True,
                ),
                TaskStep(
                    step_id="step_2_delete",
                    title=f"Permanently delete target ({target or 'specified file'})",
                    worker="computer",
                    action="delete_file",
                    params={"target_path": target},
                    action_category="permanent_delete",
                    reversible=False,
                ),
            ], decisions

        # 2. Send external message / email -> draft first, then require confirmation
        if re.search(r"\b(send email|send message|whatsapp|email bhejo|message bhejo|mail bhejo)\b", low):
            opt, dec = self.evaluate_options(
                "communication_strategy",
                [
                    ActionOption(
                        name="draft_then_confirm_send",
                        worker="communication",
                        tool="prepare_and_confirm_send",
                        relevance=1.0,
                        reliability=0.95,
                        security=1.0,
                        reversibility=0.95,
                        success_prob=0.95,
                        rationale="Prepare message draft first and request explicit approval before external send.",
                    ),
                ],
            )
            decisions.append(dec)
            return [
                TaskStep(
                    step_id="step_1_draft",
                    title="Prepare external message draft",
                    worker="communication",
                    action="prepare_message",
                    params={
                        "recipient": ctx.get("recipient", "recipient@example.com"),
                        "subject": ctx.get("subject", "Update from SARA"),
                        "body": ctx.get("body", obj),
                    },
                    action_category="safe_read",
                    reversible=True,
                ),
                TaskStep(
                    step_id="step_2_send",
                    title="Send external message",
                    worker="communication",
                    action="send_message",
                    params={"recipient": ctx.get("recipient", "recipient@example.com")},
                    action_category="send_external_message",
                    reversible=False,
                ),
            ], decisions

        # 3. Complete website / portfolio / web app creation
        if re.search(r"\b(website|portfolio|web app|landing page)\b", low) and re.search(
            r"\b(build|create|bana|banani|make|develop)\b", low
        ):
            opt, dec = self.evaluate_options(
                "website_tech_stack",
                [
                    ActionOption(
                        name="semantic_html_css_js",
                        worker="coding",
                        tool="build_static_web_project",
                        relevance=0.98,
                        reliability=0.98,
                        speed=0.95,
                        resource_cost=0.1,
                        security=0.95,
                        reversibility=1.0,
                        success_prob=0.97,
                        rationale="Zero-dependency modern HTML/CSS/JS runs instantly on 8 GB RAM / Core i3 without heavy bundler overhead.",
                    ),
                    ActionOption(
                        name="heavy_nextjs_monorepo",
                        worker="coding",
                        tool="nextjs_scaffold",
                        relevance=0.85,
                        reliability=0.75,
                        speed=0.35,
                        resource_cost=0.85,
                        security=0.85,
                        reversibility=0.8,
                        success_prob=0.7,
                        rationale="High RAM/disk overhead for a standalone portfolio or landing website.",
                    ),
                ],
            )
            decisions.append(dec)
            out_dir = str(ctx.get("output_dir") or "")
            site_title = str(ctx.get("site_title") or "SARA Autonomous Portfolio")
            return [
                TaskStep(
                    step_id="step_1_scaffold",
                    title="Create project structure & write HTML/CSS/JS",
                    worker="coding",
                    action="build_website",
                    params={"output_dir": out_dir, "title": site_title, "objective": obj},
                    action_category="create_project_files",
                    reversible=True,
                ),
                TaskStep(
                    step_id="step_2_verify",
                    title="Serve locally and verify HTTP 200 + HTML/CSS/JS integrity",
                    worker="testing",
                    action="verify_website",
                    params={"output_dir": out_dir},
                    action_category="run_local_tests",
                    reversible=True,
                ),
            ], decisions

        # 4. Organize folder / PC cleanup (safe categorization, zero permanent delete)
        if re.search(r"\b(organize|clean up|sort files|folder organize|pc ko.*organize)\b", low):
            target_dir = str(ctx.get("target_dir") or "")
            opt, dec = self.evaluate_options(
                "folder_organization_strategy",
                [
                    ActionOption(
                        name="safe_categorize_and_report",
                        worker="computer",
                        tool="organize_directory_safe",
                        relevance=1.0,
                        reliability=0.97,
                        speed=0.92,
                        resource_cost=0.1,
                        security=0.98,
                        reversibility=1.0,
                        success_prob=0.97,
                        rationale="Categorize files into structured subfolders with duplicate detection and zero permanent deletion.",
                    ),
                ],
            )
            decisions.append(dec)
            return [
                TaskStep(
                    step_id="step_1_scan",
                    title="Inspect directory structure & detect duplicates",
                    worker="computer",
                    action="scan_directory",
                    params={"target_dir": target_dir},
                    action_category="safe_read",
                    reversible=True,
                ),
                TaskStep(
                    step_id="step_2_organize",
                    title="Safely organize files into categories & generate report",
                    worker="computer",
                    action="organize_directory",
                    params={"target_dir": target_dir},
                    action_category="organize_files_safe_move",
                    reversible=True,
                ),
            ], decisions

        # 5. Autonomous code debugging & repair
        if re.search(r"\b(fix code|repair code|debug|fix failing test|code error|improve project)\b", low):
            project_dir = str(ctx.get("project_dir") or "")
            opt, dec = self.evaluate_options(
                "code_repair_strategy",
                [
                    ActionOption(
                        name="backup_diagnose_patch_verify",
                        worker="coding",
                        tool="autonomous_code_repair",
                        relevance=1.0,
                        reliability=0.95,
                        speed=0.85,
                        resource_cost=0.2,
                        security=0.95,
                        reversibility=1.0,
                        success_prob=0.92,
                        rationale="Create backup, run tests, diagnose failure, apply targeted patch, and verify tests pass (rollback on failure).",
                    ),
                ],
            )
            decisions.append(dec)
            return [
                TaskStep(
                    step_id="step_1_diagnose",
                    title="Run test suite and diagnose failure",
                    worker="coding",
                    action="diagnose_code",
                    params={"project_dir": project_dir},
                    action_category="run_local_tests",
                    reversible=True,
                ),
                TaskStep(
                    step_id="step_2_repair",
                    title="Backup, repair failing module, and re-verify tests",
                    worker="coding",
                    action="repair_and_verify",
                    params={"project_dir": project_dir},
                    action_category="edit_project_code_with_backup",
                    reversible=True,
                ),
            ], decisions

        # 6. Research report generation
        if re.search(r"\b(research|report|compare|biography|specs|specifications|study)\b", low):
            out_file = str(ctx.get("report_path") or "")
            opt, dec = self.evaluate_options(
                "research_strategy",
                [
                    ActionOption(
                        name="structured_verified_research",
                        worker="research",
                        tool="research_and_report",
                        relevance=1.0,
                        reliability=0.95,
                        speed=0.9,
                        resource_cost=0.15,
                        security=0.98,
                        reversibility=1.0,
                        success_prob=0.96,
                        rationale="Classify topic, separate verified vs estimated facts, and generate structured report.",
                    ),
                ],
            )
            decisions.append(dec)
            return [
                TaskStep(
                    step_id="step_1_research",
                    title="Research and verify structured facts",
                    worker="research",
                    action="research_topic",
                    params={"query": obj},
                    action_category="research_web",
                    reversible=True,
                ),
                TaskStep(
                    step_id="step_2_report",
                    title="Generate and verify research report",
                    worker="research",
                    action="write_report",
                    params={"query": obj, "report_path": out_file},
                    action_category="create_project_files",
                    reversible=True,
                ),
            ], decisions

        # 7. Open application (with diagnosis & fallback if primary app fails)
        m_open = re.search(r"\b(?:open|launch|start|kholo|chalao)\s+([a-zA-Z0-9 ._-]+)", obj, re.I)
        if m_open:
            app_name = m_open.group(1).strip()
            opt, dec = self.evaluate_options(
                "app_launch_strategy",
                [
                    ActionOption(
                        name="direct_api_launch_with_fallback",
                        worker="computer",
                        tool="open_application",
                        relevance=1.0,
                        reliability=0.96,
                        speed=0.98,
                        resource_cost=0.05,
                        security=0.98,
                        reversibility=1.0,
                        success_prob=0.95,
                        rationale="Prefer direct OS/API launch over fragile mouse-coordinate clicking.",
                    ),
                    ActionOption(
                        name="visual_mouse_click_desktop",
                        worker="computer",
                        tool="vision_click",
                        relevance=0.7,
                        reliability=0.55,
                        speed=0.5,
                        resource_cost=0.6,
                        security=0.9,
                        reversibility=1.0,
                        success_prob=0.6,
                        rationale="Fallback only when no OS/API launch interface exists.",
                    ),
                ],
            )
            decisions.append(dec)
            return [
                TaskStep(
                    step_id="step_1_open_app",
                    title=f"Open {app_name} and verify launch",
                    worker="computer",
                    action="open_application",
                    params={"app_name": app_name},
                    action_category="open_app",
                    reversible=True,
                ),
            ], decisions

        # 8. Explicit custom steps passed in context (for complex workflows or tests)
        if isinstance(ctx.get("steps"), list) and ctx["steps"]:
            return [
                TaskStep.from_dict(s) if isinstance(s, dict) else s for s in ctx["steps"]
            ], decisions

        # 9. Honest blocker when objective cannot be executed without missing external capability
        return [
            TaskStep(
                step_id="step_1_unfulfillable",
                title="Evaluate feasibility of objective",
                worker="computer",
                action="report_blocker",
                params={"objective": obj},
                action_category="safe_read",
                reversible=True,
            )
        ], decisions
