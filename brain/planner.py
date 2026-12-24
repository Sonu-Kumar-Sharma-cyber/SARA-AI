"""SARA v2.5 Streaming Planner with Observe -> Annotate (SoM UIA) -> Plan -> Execute -> Verify loop."""
from __future__ import annotations

from dataclasses import dataclass, field

from executor.command_dispatcher import CommandDispatcher, DispatchResult
from executor.engine import ExecutionEngine
from vision.element_detection import SetOfMarkOverlay, WindowsUIAScanner, format_element_table
from vision.screen_capture import ScreenCapturer
from .context import ConversationContext
from .fast_router import FastRouter
from .providers.failover import FailoverRouter
from .reasoning import TaskClassification, classify_task

SYSTEM_PROMPT = (
    "You are SARA, a Windows desktop autonomous AI agent. "
    "Emit one validated JSON command object per line using only allowed commands: "
    "move, click, double, right_click, drag, draw_path, draw_shape, scroll, type, press, "
    "hotkey, wait, open, shell, media_edit, browser, update_software, say, verify, done. "
    'When an element table is provided, prefer element_id (e.g. {"command":"click","element_id":3}) over raw pixel guessing.'
)


@dataclass
class PlanResult:
    ok: bool
    used_fast_path: bool
    classification: TaskClassification
    results: list[DispatchResult] = field(default_factory=list)
    summary: str = ""
    notices: list[str] = field(default_factory=list)
    uia_elements_count: int = 0


class StreamingPlanner:
    def __init__(
        self,
        dispatcher: CommandDispatcher | None = None,
        fast_router: FastRouter | None = None,
        failover_router: FailoverRouter | None = None,
        context: ConversationContext | None = None,
        uia_scanner: WindowsUIAScanner | None = None,
        capturer: ScreenCapturer | None = None,
    ) -> None:
        self.dispatcher = dispatcher or CommandDispatcher()
        self.engine = ExecutionEngine(self.dispatcher)
        self.fast_router = fast_router or FastRouter(self.dispatcher.launcher)
        self.failover_router = failover_router
        self.context = context or ConversationContext()
        self.uia_scanner = uia_scanner or WindowsUIAScanner()
        self.capturer = capturer

    def observe_and_annotate(self) -> tuple[int, str]:
        """Observe live UIA elements and register them on the dispatcher for #element_id grounding."""
        elements = self.uia_scanner.scan_foreground()
        self.dispatcher.set_active_elements(elements)
        table = format_element_table(elements) if elements else ""
        return len(elements), table

    def run(self, instruction: str, max_reground_retries: int = 2) -> PlanResult:
        self.context.add("user", instruction)
        classification = classify_task(instruction)

        # 1. Zero-LLM fast-path check
        fast = self.fast_router.route(instruction)
        if fast.matched:
            if fast.needs_clarification:
                return PlanResult(
                    ok=False,
                    used_fast_path=True,
                    classification=classification,
                    summary=fast.clarification_prompt,
                )
            results = [self.dispatcher.dispatch(cmd) for cmd in fast.commands]
            ok = all(r.ok for r in results)
            summary = results[-1].message if results else "Completed"
            self.context.add("assistant", summary)
            return PlanResult(ok=ok, used_fast_path=True, classification=classification, results=results, summary=summary)

        # 2. Observe UIA elements & attach element table to planner context
        el_count, el_table = self.observe_and_annotate()
        messages = self.context.as_messages()
        if el_table:
            messages = [*messages, {"role": "user", "content": f"Active window UIA elements:\n{el_table}"}]

        if self.failover_router is None:
            return PlanResult(
                ok=False,
                used_fast_path=False,
                classification=classification,
                summary="No AI provider configured for complex planning.",
                uia_elements_count=el_count,
            )

        # 3. Closed-loop Plan -> Execute -> Verify with re-ground retry on failure
        all_results: list[DispatchResult] = []
        for attempt in range(max_reground_retries + 1):
            stream = self.failover_router.stream_with_failover(SYSTEM_PROMPT, messages)
            step_results = self.engine.execute_stream(stream)
            all_results.extend(step_results)
            if step_results and all(r.ok for r in step_results):
                break
            if attempt < max_reground_retries and not self.dispatcher.cancellation.is_cancelled:
                el_count, el_table = self.observe_and_annotate()
                failed_msgs = "; ".join(r.message for r in step_results if not r.ok)
                messages = [
                    *messages,
                    {"role": "user", "content": f"Previous step failed ({failed_msgs}). Re-grounded UIA elements:\n{el_table}"},
                ]

        notices = [e.capability_notice for e in self.failover_router.events]
        ok = bool(all_results) and all_results[-1].ok
        summary = all_results[-1].message if all_results else "No executable commands returned."
        self.context.add("assistant", summary)
        return PlanResult(
            ok=ok,
            used_fast_path=False,
            classification=classification,
            results=all_results,
            summary=summary,
            notices=notices,
            uia_elements_count=el_count,
        )
