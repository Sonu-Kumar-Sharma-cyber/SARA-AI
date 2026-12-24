"""Incremental streaming JSON command parser with schema validation and deduplication."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

ALLOWED_COMMANDS = frozenset({
    "move",
    "click",
    "double",
    "right_click",
    "drag",
    "draw_path",
    "draw_shape",
    "scroll",
    "type",
    "press",
    "hotkey",
    "wait",
    "open",
    "shell",
    "media_edit",
    "browser",
    "update_software",
    "say",
    "verify",
    "done",
})


@dataclass(frozen=True)
class CommandRecord:
    command: str
    args: dict[str, Any] = field(default_factory=dict)
    cmd_id: str | None = None
    seq: int | None = None
    timeout_s: float = 15.0


def validate_command_dict(raw: dict[str, Any]) -> CommandRecord:
    """Strictly validate a parsed JSON command object against SARA's command schema."""
    if not isinstance(raw, dict):
        raise ValueError("Command must be a JSON object")
    cmd = str(raw.get("command", "")).strip().lower()
    if cmd not in ALLOWED_COMMANDS:
        raise ValueError(f"Unsupported command: {cmd!r}")

    timeout_s = float(raw.get("timeout_s", 15.0))
    if not (0.1 <= timeout_s <= 600.0):
        raise ValueError(f"Invalid timeout_s: {timeout_s}")

    cmd_id = str(raw["id"]) if raw.get("id") is not None else None
    seq = int(raw["seq"]) if raw.get("seq") is not None else None

    args = {k: v for k, v in raw.items() if k not in ("command", "id", "seq", "timeout_s")}

    # Required argument & type validation per command
    if cmd in ("move", "click", "double", "right_click"):
        if "x" in args or "y" in args:
            x, y = float(args["x"]), float(args["y"])
            if not (-10000 <= x <= 20000 and -10000 <= y <= 20000):
                raise ValueError("Coordinates out of safe bounds")
        elif "target" not in args and "element_id" not in args:
            raise ValueError(f"'{cmd}' requires (x, y), target, or element_id")
    elif cmd == "drag":
        for k in ("x1", "y1", "x2", "y2"):
            if k not in args:
                raise ValueError(f"'drag' missing required field '{k}'")
            float(args[k])
    elif cmd == "draw_path":
        pts = args.get("points")
        if not isinstance(pts, list) or len(pts) < 2:
            raise ValueError("'draw_path' requires at least 2 points")
        for p in pts:
            if not (isinstance(p, (list, tuple)) and len(p) == 2):
                raise ValueError("Each point in 'draw_path' must be [x, y]")
            float(p[0]); float(p[1])
    elif cmd == "draw_shape":
        if not isinstance(args.get("shape_name"), str) or not args["shape_name"].strip():
            raise ValueError("'draw_shape' requires 'shape_name'")
        for k in ("center_x", "center_y", "size"):
            if k not in args:
                raise ValueError(f"'draw_shape' missing '{k}'")
            float(args[k])
        if float(args["size"]) <= 0:
            raise ValueError("'draw_shape' size must be positive")
    elif cmd == "scroll":
        dy = int(args.get("dy", 0))
        dx = int(args.get("dx", 0))
        if abs(dy) > 10000 or abs(dx) > 10000:
            raise ValueError("Scroll delta out of range")
    elif cmd == "type":
        text = args.get("text")
        if not isinstance(text, str) or len(text) > 10000:
            raise ValueError("'type' requires string 'text' (<= 10000 chars)")
    elif cmd == "press":
        if not isinstance(args.get("key"), str) or not args["key"].strip():
            raise ValueError("'press' requires non-empty 'key'")
    elif cmd == "hotkey":
        keys = args.get("keys")
        if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k.strip() for k in keys):
            raise ValueError("'hotkey' requires non-empty list of key strings")
    elif cmd == "wait":
        ms = float(args.get("ms", 0))
        if not (0 <= ms <= 60000):
            raise ValueError("'wait' ms must be in [0, 60000]")
    elif cmd == "open":
        target = args.get("app") or args.get("target") or args.get("url")
        if not isinstance(target, str) or not target.strip():
            raise ValueError("'open' requires 'app', 'target', or 'url'")
    elif cmd == "shell":
        if not args.get("argv") and not args.get("cmd"):
            raise ValueError("'shell' requires 'argv' list or 'cmd'")
    elif cmd == "media_edit":
        if not isinstance(args.get("operation"), str) or not args["operation"].strip():
            raise ValueError("'media_edit' requires 'operation'")
    elif cmd == "browser":
        if not isinstance(args.get("action"), str) or not args["action"].strip():
            raise ValueError("'browser' requires 'action'")
    elif cmd == "update_software":
        if not isinstance(args.get("action"), str) or args["action"] not in ("check", "upgrade_app", "upgrade_all", "install"):
            raise ValueError("'update_software' requires action in (check, upgrade_app, upgrade_all, install)")
    elif cmd == "say":
        if not isinstance(args.get("text"), str) or not args["text"].strip():
            raise ValueError("'say' requires 'text'")
    elif cmd == "verify":
        if not isinstance(args.get("target"), str) or not args["target"].strip():
            raise ValueError("'verify' requires 'target'")
    elif cmd == "done":
        if "message" in args and not isinstance(args["message"], str):
            raise ValueError("'done' message must be a string")

    return CommandRecord(command=cmd, args=args, cmd_id=cmd_id, seq=seq, timeout_s=timeout_s)


class StreamingCommandParser:
    """Parses streamed JSON command objects incrementally across split chunks.

    Correctly handles:
    - Split network chunks & partial JSON objects
    - Newlines and escaped characters inside JSON strings
    - Unicode & Hindi (Devanagari) text
    - Duplicate command IDs and out-of-order sequence numbers
    - Prose / markdown fences around JSON objects
    """

    def __init__(self) -> None:
        self._buf: str = ""
        self._seen_ids: set[str] = set()
        self._last_seq: int = -1
        self.errors: list[str] = []

    def feed(self, chunk: str) -> list[CommandRecord]:
        if not chunk:
            return []
        self._buf += chunk
        records: list[CommandRecord] = []

        while True:
            start = self._buf.find("{")
            if start < 0:
                self._buf = ""
                break
            if start > 0:
                self._buf = self._buf[start:]

            end = self._find_balanced_object_end(self._buf)
            if end < 0:
                # Incomplete JSON object — wait for more chunks
                break

            candidate = self._buf[: end + 1]
            self._buf = self._buf[end + 1 :]

            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError as exc:
                self.errors.append(f"Malformed JSON object skipped: {exc}")
                continue

            try:
                rec = validate_command_dict(parsed)
            except ValueError as exc:
                self.errors.append(f"Invalid command skipped: {exc}")
                continue

            if rec.cmd_id is not None:
                if rec.cmd_id in self._seen_ids:
                    self.errors.append(f"Duplicate command id ignored: {rec.cmd_id}")
                    continue
                self._seen_ids.add(rec.cmd_id)

            if rec.seq is not None:
                if rec.seq <= self._last_seq:
                    self.errors.append(f"Out-of-order seq ignored: {rec.seq} <= {self._last_seq}")
                    continue
                self._last_seq = rec.seq

            records.append(rec)

        return records

    @staticmethod
    def _find_balanced_object_end(text: str) -> int:
        depth = 0
        in_str = False
        escape = False
        for i, ch in enumerate(text):
            if in_str:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return i
        return -1

    def reset(self) -> None:
        self._buf = ""
        self._seen_ids.clear()
        self._last_seq = -1
        self.errors.clear()
