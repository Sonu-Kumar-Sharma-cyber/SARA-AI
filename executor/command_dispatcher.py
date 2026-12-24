"""Dispatches validated CommandRecords with #element_id UIA grounding, permissions, cancellation, and all tool handlers."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from vision.element_detection import UIElement
from vision.screen_grounding import GroundingEngine, GroundingTarget
from .app_launcher import AppLauncher
from .cancellation import CancellationController
from .command_parser import CommandRecord
from .permissions import PermissionGate
from .verification import ActionVerifier
from .windows_input import WindowsInputBackend


@dataclass
class DispatchResult:
    ok: bool
    command: str
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    elapsed_ms: float = 0.0


class CommandDispatcher:
    def __init__(
        self,
        input_backend: WindowsInputBackend | None = None,
        launcher: AppLauncher | None = None,
        permissions: PermissionGate | None = None,
        cancellation: CancellationController | None = None,
        verifier: ActionVerifier | None = None,
        grounding: GroundingEngine | None = None,
        shell_handler: Callable[[dict[str, Any]], DispatchResult] | None = None,
        media_handler: Callable[[dict[str, Any]], DispatchResult] | None = None,
        draw_handler: Callable[[CommandRecord], DispatchResult] | None = None,
        browser_handler: Callable[[dict[str, Any]], DispatchResult] | None = None,
        update_handler: Callable[[dict[str, Any]], DispatchResult] | None = None,
        say_handler: Callable[[str], None] | None = None,
    ) -> None:
        self.input = input_backend or WindowsInputBackend(dry_run=True)
        self.launcher = launcher or AppLauncher(dry_run=True)
        self.permissions = permissions or PermissionGate()
        self.cancellation = cancellation or CancellationController()
        self.verifier = verifier or ActionVerifier()
        self.grounding = grounding or GroundingEngine()
        self._active_elements: list[UIElement] = []
        self._shell_handler = shell_handler
        self._media_handler = media_handler
        self._draw_handler = draw_handler
        self._browser_handler = browser_handler
        self._update_handler = update_handler
        self._say_handler = say_handler
        self.cancellation.register_release_callback(self.input.release_all_inputs)

    def set_active_elements(self, elements: Sequence[UIElement]) -> None:
        self._active_elements = list(elements)

    def _resolve_xy(self, args: dict[str, Any]) -> tuple[int, int] | None:
        if "element_id" in args or "target" in args:
            gt = GroundingTarget(
                label=str(args.get("target", "")),
                element_id=int(args["element_id"]) if args.get("element_id") is not None else None,
                destructive=bool(args.get("destructive", False)),
            )
            gr = self.grounding.resolve(gt, self._active_elements)
            if gr.ok and gr.screen_x is not None and gr.screen_y is not None:
                return gr.screen_x, gr.screen_y
            return None
        if "x" in args and "y" in args:
            return int(args["x"]), int(args["y"])
        return None

    def dispatch(self, rec: CommandRecord) -> DispatchResult:
        t0 = time.perf_counter()
        if not self.cancellation.wait_if_paused():
            return DispatchResult(False, rec.command, f"Cancelled ({self.cancellation.reason.value})", elapsed_ms=0.0)

        decision = self.permissions.classify({"command": rec.command, **rec.args})
        if not decision.allowed:
            return DispatchResult(
                False,
                rec.command,
                decision.reason,
                data={"category": decision.category.value, "requires_approval": decision.requires_approval},
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        cmd = rec.command
        args = rec.args
        self.cancellation.mark_synthetic_input(60.0)

        try:
            if cmd == "move":
                xy = self._resolve_xy(args)
                if not xy:
                    res = DispatchResult(False, cmd, "Could not resolve target coordinates or element_id")
                else:
                    self.input.move(*xy)
                    res = DispatchResult(True, cmd, f"Moved cursor to {xy}")
            elif cmd == "click":
                xy = self._resolve_xy(args)
                if not xy:
                    res = DispatchResult(False, cmd, "Target element could not be grounded safely")
                else:
                    self.input.click(xy[0], xy[1], str(args.get("button", "left")))
                    res = DispatchResult(True, cmd, f"Clicked {xy}", data={"screen_xy": xy})
            elif cmd == "double":
                xy = self._resolve_xy(args)
                if not xy:
                    res = DispatchResult(False, cmd, "Target element could not be grounded safely")
                else:
                    self.input.double_click(xy[0], xy[1])
                    res = DispatchResult(True, cmd, f"Double-clicked {xy}", data={"screen_xy": xy})
            elif cmd == "right_click":
                xy = self._resolve_xy(args)
                if not xy:
                    res = DispatchResult(False, cmd, "Target element could not be grounded safely")
                else:
                    self.input.click(xy[0], xy[1], "right")
                    res = DispatchResult(True, cmd, f"Right-clicked {xy}", data={"screen_xy": xy})
            elif cmd == "drag":
                self.input.move(int(args["x1"]), int(args["y1"]))
                self.input.mouse_down("left")
                self.input.move(int(args["x2"]), int(args["y2"]))
                self.input.mouse_up("left")
                res = DispatchResult(True, cmd, "Drag completed")
            elif cmd in ("draw_path", "draw_shape"):
                res = self._draw_handler(rec) if self._draw_handler else DispatchResult(False, cmd, "Drawing engine handler not wired")
            elif cmd == "scroll":
                self.input.scroll(int(args.get("dx", 0)), int(args.get("dy", 0)))
                res = DispatchResult(True, cmd, f"Scrolled dx={args.get('dx', 0)}, dy={args.get('dy', 0)}")
            elif cmd == "type":
                if "element_id" in args or "target" in args:
                    xy = self._resolve_xy(args)
                    if not xy:
                        res = DispatchResult(False, cmd, "Target input element could not be grounded")
                    else:
                        self.input.click(xy[0], xy[1], "left")
                        self.input.type_text(str(args["text"]))
                        res = DispatchResult(True, cmd, f"Typed text into element at {xy}", data={"screen_xy": xy})
                else:
                    self.input.type_text(str(args["text"]))
                    res = DispatchResult(True, cmd, "Typed text")
            elif cmd == "press":
                self.input.press(str(args["key"]))
                res = DispatchResult(True, cmd, f"Pressed {args['key']}")
            elif cmd == "hotkey":
                self.input.hotkey([str(k) for k in args["keys"]])
                res = DispatchResult(True, cmd, f"Hotkey {'+'.join(args['keys'])}")
            elif cmd == "wait":
                ms = float(args.get("ms", 0))
                time.sleep(min(ms, 5000.0) / 1000.0)
                res = DispatchResult(True, cmd, f"Waited {ms:.0f} ms")
            elif cmd == "open":
                target = str(args.get("app") or args.get("target") or args.get("url"))
                lr = self.launcher.open_app(target)
                res = DispatchResult(lr.ok, cmd, lr.message, data={"target": lr.target, "kind": lr.kind, "window_verified": lr.window_verified})
            elif cmd == "shell":
                res = self._shell_handler(args) if self._shell_handler else DispatchResult(False, cmd, "Controlled shell handler not wired")
            elif cmd == "media_edit":
                res = self._media_handler(args) if self._media_handler else DispatchResult(False, cmd, "Media engine handler not wired")
            elif cmd == "browser":
                res = self._browser_handler(args) if self._browser_handler else DispatchResult(False, cmd, "Browser handler not wired")
            elif cmd == "update_software":
                res = self._update_handler(args) if self._update_handler else DispatchResult(False, cmd, "Software update handler not wired")
            elif cmd == "say":
                text = str(args["text"])
                if self._say_handler:
                    self._say_handler(text)
                res = DispatchResult(True, cmd, text)
            elif cmd == "verify":
                vr = self.verifier.verify(str(args["target"]))
                res = DispatchResult(vr.verified, cmd, vr.detail)
            elif cmd == "done":
                res = DispatchResult(True, cmd, str(args.get("message", "Task completed")))
            else:
                res = DispatchResult(False, cmd, f"Unhandled command: {cmd}")
        except Exception as exc:
            self.input.release_all_inputs()
            res = DispatchResult(False, cmd, f"Execution error: {exc}")

        res.elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return res
