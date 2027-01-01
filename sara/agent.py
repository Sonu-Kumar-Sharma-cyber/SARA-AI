"""SARA v2.5 — Smart Autonomous Responsive Assistant unified application facade."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from automation.powershell import ControlledShellExecutor
from automation.system_updates import WingetManager
from automation.task_manager import TaskManager
from automation.task_state import TaskStateStore
from automation.workflow_engine import WorkflowEngine
from brain.fast_router import FastRouter
from brain.planner import PlanResult, StreamingPlanner
from brain.providers.failover import FailoverRouter
from brain.providers.registry import ProviderRegistry
from config.settings import SaraSettings, load_settings
from executor.app_launcher import AppLauncher
from executor.cancellation import CancellationController
from executor.command_dispatcher import CommandDispatcher, DispatchResult
from executor.permissions import PermissionGate
from executor.window_manager import WindowManager
from executor.windows_input import WindowsInputBackend
from system.diagnostics import DoctorReport, run_doctor
from system.lifecycle import LifecycleManager, ShutdownReport
from system.logging import get_logger
from system.single_instance import SingleInstanceManager
from ui.hud import HudManager, HudState, get_hud_manager
from ui.main_window import MainWindowController
from vision.coordinate_mapper import configure_dpi_awareness
from vision.element_detection import WindowsUIAScanner
from voice.voice_session import VoiceSession


def resolve_user_media_path(raw_path: str, extra_search_dirs: list[Path] | None = None) -> Path:
    """Resolve exact or relative filenames across CWD, Desktop, Downloads, Videos, and Pictures."""
    p = Path(raw_path)
    if p.exists():
        return p
    home = Path.home()
    search_dirs = [Path.cwd(), home / "Desktop", home / "Downloads", home / "Videos", home / "Pictures", *(extra_search_dirs or [])]
    matches = [d / raw_path for d in search_dirs if (d / raw_path).exists()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError(f"Multiple files named '{raw_path}' found: {', '.join(str(m) for m in matches)}. Specify full path.")
    return p


class SaraAgent:
    """Unified SARA v2.5 Desktop AI Agent with full live wiring across all tools."""

    def __init__(
        self,
        settings: SaraSettings | None = None,
        dry_run: bool = False,
        on_status_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        configure_dpi_awareness()
        self.settings = settings or load_settings()
        self.logger = get_logger("sara", level=self.settings.log_level)
        self.hud: HudManager = get_hud_manager()
        self._on_status_event = on_status_event
        if on_status_event is not None:
            self.hud.subscribe(lambda snap: on_status_event({
                "type": "event",
                "state": snap.state.value,
                "message": snap.message,
                "progress": snap.progress,
            }))

        self.main_window = MainWindowController(self.hud)
        self.cancellation = CancellationController(esc_interval_ms=self.settings.esc_abort_interval_ms)
        self.permissions = PermissionGate()
        self.input_backend = WindowsInputBackend(dry_run=dry_run or self.settings.execution_mode == "dry-run")
        self.launcher = AppLauncher(dry_run=dry_run or self.settings.execution_mode == "dry-run")
        self.window_manager = WindowManager()
        self._drawing = None
        self._images = None
        self._videos = None
        self._browser = None
        self._multi_cursor = None
        self._streaming_voice = None
        self._downloads_watcher = None
        self._clipboard_watcher = None
        self._connectors = None
        self._guardian_ledger = None
        self._daily_planner = None
        self._screen_copilot = None
        self._semantic_memory = None
        self._workflow_library = None
        self._study_engine = None
        self._git_assistant = None
        self._smart_router = None
        self._voice_wizard = None
        self.updates = WingetManager(permissions=self.permissions)
        self.shell = ControlledShellExecutor(self.permissions)
        self.voice = VoiceSession(self.settings)
        self.uia_scanner = WindowsUIAScanner()

        self.task_store = TaskStateStore(self.settings.data_dir / "sara_tasks.db")
        self.workflow_engine = WorkflowEngine(self.task_store, self.cancellation, self.hud)
        self.task_manager = TaskManager()
        self.single_instance = SingleInstanceManager(on_focus=lambda _m: self.main_window.focus())
        self.lifecycle = LifecycleManager(
            single_instance=self.single_instance,
            watchdog_timeout_s=self.settings.shutdown_timeout_s,
        )
        self._wire_shutdown_hooks()

        self.registry = ProviderRegistry(self.settings)
        chain = [self.registry.get(self.settings.provider)]
        for fb in self.settings.fallback_providers:
            if fb != self.settings.provider and fb in self.registry.available_names():
                chain.append(self.registry.get(fb))
        self.failover = FailoverRouter(chain, max_retries_per_provider=self.settings.max_retries)

        self.dispatcher = CommandDispatcher(
            input_backend=self.input_backend,
            launcher=self.launcher,
            permissions=self.permissions,
            cancellation=self.cancellation,
            shell_handler=self._handle_shell,
            media_handler=self._handle_media,
            draw_handler=self._handle_draw,
            browser_handler=self._handle_browser,
            update_handler=self._handle_system_update,
            say_handler=lambda txt: self.voice.tts.speak(txt),
        )
        self.planner = StreamingPlanner(
            dispatcher=self.dispatcher,
            fast_router=FastRouter(self.launcher),
            failover_router=self.failover,
            uia_scanner=self.uia_scanner,
        )


    @property
    def drawing(self):
        if self._drawing is None:
            from media.drawing_engine import DrawingEngine
            self._drawing = DrawingEngine(self.input_backend, self.cancellation)
        return self._drawing

    @property
    def images(self):
        if self._images is None:
            from media.image_engine import ImageEngine
            self._images = ImageEngine()
        return self._images

    @property
    def videos(self):
        if self._videos is None:
            from media.video_engine import VideoEngine
            self._videos = VideoEngine()
        return self._videos

    @property
    def browser(self):
        if self._browser is None:
            from integrations.browser import BrowserController
            self._browser = BrowserController()
        return self._browser

    def _wire_shutdown_hooks(self) -> None:
        self.lifecycle.register_hook("cancel_tasks", lambda: (self.cancellation.abort(), self.videos.ff.cancel_active()))
        self.lifecycle.register_hook("release_inputs", self.input_backend.release_all_inputs)
        self.lifecycle.register_hook("stop_microphone", self.voice.mic.stop)
        self.lifecycle.register_hook("stop_speech", self.voice.tts.stop)
        self.lifecycle.register_hook("close_connections", self.browser.close)
        self.lifecycle.register_hook("stop_workers", lambda: self.task_manager.shutdown(wait=False))
        self.lifecycle.register_hook("destroy_ui", self.hud.destroy)

    def _handle_shell(self, args: dict[str, Any]) -> DispatchResult:
        argv = args.get("argv") or str(args.get("cmd", "")).split()
        res = self.shell.run([str(x) for x in argv], cwd=args.get("cwd"), timeout_s=float(args.get("timeout_s", 15.0)))
        return DispatchResult(res.ok, "shell", res.stdout.strip() or res.stderr.strip() or res.blocked_reason, elapsed_ms=res.elapsed_ms)

    def _handle_media(self, args: dict[str, Any]) -> DispatchResult:
        op = str(args.get("operation", "")).strip().lower()
        args = dict(args)
        if "src" not in args and "input" in args:
            args["src"] = args["input"]
        if "dst" not in args and "output" in args:
            args["dst"] = args["output"]
        try:
            # Video operations
            if op == "trim":
                src = resolve_user_media_path(str(args["src"]))
                probe = self.videos.trim(src, float(args.get("start_s", 0)), float(args["duration_s"]), args["dst"])
                return DispatchResult(True, "media_edit", f"Trimmed video to {probe.path} ({probe.duration_s:.2f}s)", data={"path": probe.path})
            if op == "merge":
                clips = [resolve_user_media_path(str(c)) for c in args["clips"]]
                probe = self.videos.merge(clips, args["dst"])
                return DispatchResult(True, "media_edit", f"Merged {len(clips)} clips to {probe.path}", data={"path": probe.path})
            if op == "compress":
                src = resolve_user_media_path(str(args["src"]))
                probe = self.videos.compress(src, args["dst"], crf=int(args.get("crf", 28)))
                return DispatchResult(True, "media_edit", f"Compressed video to {probe.path}", data={"path": probe.path})
            if op in ("export_9_16", "export_16_9"):
                src = resolve_user_media_path(str(args["src"]))
                aspect = "9:16" if op == "export_9_16" else "16:9"
                probe = self.videos.export_aspect(src, args["dst"], aspect=aspect)
                return DispatchResult(True, "media_edit", f"Exported {aspect} video to {probe.path} ({probe.width}x{probe.height})", data={"path": probe.path})
            if op == "extract_audio":
                src = resolve_user_media_path(str(args["src"]))
                probe = self.videos.extract_audio(src, args["dst"])
                return DispatchResult(True, "media_edit", f"Extracted audio to {probe.path}", data={"path": probe.path})
            if op == "extract_thumbnail":
                src = resolve_user_media_path(str(args["src"]))
                out = self.videos.extract_thumbnail(src, args["dst"], at_s=float(args.get("at_s", 0.5)))
                return DispatchResult(True, "media_edit", f"Extracted thumbnail to {out}", data={"path": str(out)})
            if op == "burn_subtitles":
                src = resolve_user_media_path(str(args["src"]))
                srt = resolve_user_media_path(str(args["srt"]))
                probe = self.videos.burn_subtitles(src, srt, args["dst"])
                return DispatchResult(True, "media_edit", f"Burned subtitles into {probe.path}", data={"path": probe.path})

            # Image operations
            if op == "resize":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.resize(src, int(args["width"]), int(args["height"]), dst=args.get("dst"), overwrite=bool(args.get("overwrite", False)))
                return DispatchResult(True, "media_edit", f"Resized image to {out}", data={"path": str(out)})
            if op == "crop":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.crop(src, int(args["left"]), int(args["top"]), int(args["right"]), int(args["bottom"]), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Cropped image to {out}", data={"path": str(out)})
            if op == "rotate":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.rotate(src, float(args["angle"]), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Rotated image to {out}", data={"path": str(out)})
            if op == "flip":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.flip(src, str(args.get("direction", "horizontal")), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Flipped image to {out}", data={"path": str(out)})
            if op == "adjust":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.adjust(
                    src,
                    brightness=float(args.get("brightness", 1.0)),
                    contrast=float(args.get("contrast", 1.0)),
                    saturation=float(args.get("saturation", 1.0)),
                    sharpness=float(args.get("sharpness", 1.0)),
                    dst=args.get("dst"),
                )
                return DispatchResult(True, "media_edit", f"Adjusted image saved to {out}", data={"path": str(out)})
            if op == "blur":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.blur(src, radius=float(args.get("radius", 2.0)), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Blurred image saved to {out}", data={"path": str(out)})
            if op == "denoise":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.denoise(src, strength=float(args.get("strength", 7.0)), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Denoised image saved to {out}", data={"path": str(out)})
            if op == "convert_format":
                src = resolve_user_media_path(str(args["src"]))
                out = self.images.convert_format(src, str(args["target_ext"]), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Converted image to {out}", data={"path": str(out)})
            if op == "text_overlay":
                src = resolve_user_media_path(str(args["src"]))
                pos = tuple(args.get("position", (20, 20)))
                out = self.images.add_text_overlay(src, str(args["text"]), position=(int(pos[0]), int(pos[1])), dst=args.get("dst"))
                return DispatchResult(True, "media_edit", f"Added text overlay to {out}", data={"path": str(out)})
            if op == "collage":
                srcs = [resolve_user_media_path(str(s)) for s in args["sources"]]
                out = self.images.collage(srcs, args["dst"], cols=int(args.get("cols", 2)))
                return DispatchResult(True, "media_edit", f"Created collage at {out}", data={"path": str(out)})
            if op == "batch_process":
                srcs = [resolve_user_media_path(str(s)) for s in args["sources"]]
                outs = self.images.batch_process(srcs, args["output_dir"], int(args["width"]), int(args["height"]), str(args.get("target_ext", ".jpg")))
                return DispatchResult(True, "media_edit", f"Batch processed {len(outs)} images", data={"paths": [str(o) for o in outs]})
            return DispatchResult(False, "media_edit", f"Unsupported media operation: {op}")
        except Exception as exc:
            return DispatchResult(False, "media_edit", f"Media edit error ({op}): {exc}")

    def _handle_browser(self, args: dict[str, Any]) -> DispatchResult:
        action = str(args.get("action", ""))
        kwargs = {k: v for k, v in args.items() if k != "action"}
        res = self.browser.execute(action, **kwargs)
        if not res.ok and res.data.get("fallback_url"):
            lr = self.launcher.open_app(str(res.data["fallback_url"]))
            return DispatchResult(lr.ok, "browser", lr.message, data={**res.data, "fallback_used": True})
        return DispatchResult(res.ok, "browser", res.message, data=res.data)

    def _handle_system_update(self, args: dict[str, Any]) -> DispatchResult:
        action = str(args.get("action", "check"))
        if action == "check":
            r = self.updates.check_updates()
        elif action == "upgrade_app":
            r = self.updates.upgrade_app(str(args.get("app_id", "")))
        elif action == "upgrade_all":
            r = self.updates.upgrade_all()
        elif action == "install":
            r = self.updates.install_app(str(args.get("query", "")))
        else:
            return DispatchResult(False, "update_software", f"Unknown update action: {action}")
        return DispatchResult(
            r.ok, "update_software", r.message,
            data={"requires_approval": r.requires_approval, "apps": [a.__dict__ for a in r.apps]},
        )

    def _handle_draw(self, rec: Any) -> DispatchResult:
        if rec.command == "draw_shape":
            dr = self.drawing.draw_shape(
                rec.args["shape_name"],
                float(rec.args["center_x"]),
                float(rec.args["center_y"]),
                float(rec.args["size"]),
            )
            return DispatchResult(dr.ok, "draw_shape", dr.message, data={"points": dr.points_drawn})
        dr = self.drawing.draw_path(rec.args["points"], duration_ms=float(rec.args.get("duration_ms", 400.0)))
        return DispatchResult(dr.ok, "draw_path", dr.message, data={"points": dr.points_drawn})


    @property
    def multi_cursor(self):
        if self._multi_cursor is None:
            from sara.execution.multi_cursor import MultiCursorSwarm
            self._multi_cursor = MultiCursorSwarm(
                input_backend=self.input_backend,
                cancellation=self.cancellation,
                on_cursor_event=self._on_status_event,
            )
        return self._multi_cursor

    @property
    def streaming_voice(self):
        if self._streaming_voice is None:
            from sara.voice.streaming_voice import StreamingVoicePipeline
            self._streaming_voice = StreamingVoicePipeline()
        return self._streaming_voice

    @property
    def downloads_watcher(self):
        if self._downloads_watcher is None:
            from sara.automation.proactive_triggers import DownloadsWatcher
            self._downloads_watcher = DownloadsWatcher()
        return self._downloads_watcher

    @property
    def clipboard_watcher(self):
        if self._clipboard_watcher is None:
            from sara.automation.proactive_triggers import ClipboardWatcher
            self._clipboard_watcher = ClipboardWatcher()
        return self._clipboard_watcher

    @property
    def connectors(self):
        if self._connectors is None:
            from sara.integrations.connectors import ConnectorHub
            self._connectors = ConnectorHub()
        return self._connectors

    @property
    def guardian_ledger(self):
        if self._guardian_ledger is None:
            from sara.security.guardian_ledger import SaraGuardianLedger
            self._guardian_ledger = SaraGuardianLedger(self.settings.data_dir / "sara_guardian.db")
        return self._guardian_ledger

    @property
    def daily_planner(self):
        if self._daily_planner is None:
            from sara.planner.daily_briefing import DailyBriefingPlanner
            self._daily_planner = DailyBriefingPlanner(self.settings.data_dir / "sara_planner.db")
        return self._daily_planner

    @property
    def screen_copilot(self):
        if self._screen_copilot is None:
            from vision.screen_copilot import ScreenCopilot
            self._screen_copilot = ScreenCopilot(scanner=self.uia_scanner)
        return self._screen_copilot

    @property
    def semantic_memory(self):
        if self._semantic_memory is None:
            from sara.memory.semantic_memory import SemanticMemoryEngine
            self._semantic_memory = SemanticMemoryEngine(self.settings.data_dir / "sara_semantic_memory.db")
        return self._semantic_memory

    @property
    def workflow_library(self):
        if self._workflow_library is None:
            from sara.skills.workflow_library import WorkflowSkillsLibrary
            self._workflow_library = WorkflowSkillsLibrary(self.settings.data_dir / "sara_workflows.json")
        return self._workflow_library

    @property
    def study_engine(self):
        if self._study_engine is None:
            from sara.skills.study_engine import StudyExamEngine
            self._study_engine = StudyExamEngine()
        return self._study_engine

    @property
    def git_assistant(self):
        if self._git_assistant is None:
            from sara.skills.git_assistant import GitDeveloperAssistant
            self._git_assistant = GitDeveloperAssistant(guardian=self.guardian_ledger)
        return self._git_assistant

    @property
    def smart_router(self):
        if self._smart_router is None:
            from sara.planner.smart_router import SmartModelRouter
            self._smart_router = SmartModelRouter(guardian=self.guardian_ledger)
        return self._smart_router

    @property
    def voice_wizard(self):
        if self._voice_wizard is None:
            from sara.voice.model_wizard import LocalVoiceModelWizard
            self._voice_wizard = LocalVoiceModelWizard()
        return self._voice_wizard

    def doctor(self) -> DoctorReport:
        return run_doctor(self.settings)

    def run_instruction(self, instruction: str) -> PlanResult:
        from datetime import datetime
        from sara.planner.sara_fastpath import match_fast_intent, play_sara_cue
        fast_intent = match_fast_intent(instruction)
        if fast_intent is not None:
            from brain.reasoning import classify_task
            if fast_intent.name == "stop":
                self.cancellation.abort()
                if self._streaming_voice is not None:
                    self._streaming_voice.interrupt()
                if self._guardian_ledger is not None:
                    self._guardian_ledger.emergency_stop("fastpath")
                play_sara_cue("dismiss")
                return PlanResult(True, True, classify_task(instruction), summary="Stopped active tasks.")
            if fast_intent.name == "time":
                play_sara_cue("heard")
                now_str = datetime.now().strftime("%I:%M %p, %A %d %b %Y")
                return PlanResult(True, True, classify_task(instruction), summary=f"Current time: {now_str}")
        if instruction.strip().lower() == "refresh apps":
            n = self.launcher.refresh_index(force=True)
            from brain.reasoning import classify_task
            return PlanResult(True, True, classify_task(instruction), summary=f"Refreshed Windows app index ({n} apps).")
        self.main_window.update_task(instruction, HudState.PLANNING, progress=0.1)
        res = self.planner.run(instruction)
        self.main_window.update_task(res.summary, HudState.COMPLETED if res.ok else HudState.ERROR, progress=1.0 if res.ok else 0.0)
        return res

    def shutdown(self, reason: str = "user_quit") -> ShutdownReport:
        return self.lifecycle.shutdown_cleanly(reason=reason)
