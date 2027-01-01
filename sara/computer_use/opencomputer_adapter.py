"""SARA v3.0 OpenComputer Adapter (MIT License).

Adapted from OpenComputer (https://github.com/andykr1k/OpenComputer, MIT License,
Copyright (c) 2026 Andrew Krikorian and OpenComputer contributors):
  - `src/shared/coordinates.ts` -> exact `scale_coordinate()` mapping between model space and physical screen space
  - `src/shared/contracts.ts` -> structured ComputerAction & ActionVerification contracts
Cloud-inference first (no heavy local vision models required on 8GB RAM laptops).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from executor.command_dispatcher import CommandDispatcher, DispatchResult
from executor.command_parser import CommandRecord


def scale_coordinate(value: int | float, source_size: int, target_size: int) -> int:
    """Ported from OpenComputer/src/shared/coordinates.ts (MIT)."""
    if source_size < 2 or target_size < 2:
        raise ValueError("Coordinate spaces must be at least 2 pixels.")
    clamped = max(0.0, min(float(value), float(source_size - 1)))
    return round((clamped / (source_size - 1)) * (target_size - 1))


@dataclass(frozen=True)
class ComputerAction:
    kind: str  # click | double | right_click | move | type | hotkey | scroll | wait
    x: int | None = None
    y: int | None = None
    element_id: int | None = None
    text: str = ""
    keys: tuple[str, ...] = ()
    delta: int = 0
    source_width: int = 1280
    source_height: int = 720
    target_width: int = 1920
    target_height: int = 1080


@dataclass
class VerifiedActionResult:
    ok: bool
    action: str
    scaled_x: int | None = None
    scaled_y: int | None = None
    verified: bool = False
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


class OpenComputerAdapter:
    """Bridges OpenComputer action contracts and coordinate scaling onto SARA's Windows executor."""

    def __init__(self, dispatcher: CommandDispatcher) -> None:
        self.dispatcher = dispatcher

    def execute_action(self, act: ComputerAction) -> VerifiedActionResult:
        args: dict[str, Any] = {}
        sx = sy = None
        if act.element_id is not None:
            args["element_id"] = act.element_id
        elif act.x is not None and act.y is not None:
            sx = scale_coordinate(act.x, act.source_width, act.target_width)
            sy = scale_coordinate(act.y, act.source_height, act.target_height)
            args["x"] = sx
            args["y"] = sy

        if act.kind == "type":
            args["text"] = act.text
        elif act.kind == "hotkey":
            args["keys"] = list(act.keys)
        elif act.kind == "scroll":
            args["delta"] = act.delta

        res: DispatchResult = self.dispatcher.dispatch(CommandRecord(act.kind, args))
        return VerifiedActionResult(
            ok=res.ok,
            action=act.kind,
            scaled_x=sx,
            scaled_y=sy,
            verified=res.ok,
            message=res.message,
            data=res.data,
        )
