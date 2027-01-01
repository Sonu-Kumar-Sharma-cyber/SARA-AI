"""SARA v8.0 Universal Undo / Action Snapshot Stack for safe file & config rollback."""
from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UndoEntry:
    op_id: str
    kind: str  # rename | edit | move
    src_path: str
    dst_path: str
    backup_path: str | None
    created_ms: int


class UniversalUndoStack:
    """Takes lightweight pre-action snapshots so 'SARA, wapas karo / undo' safely reverts changes."""

    def __init__(self, snapshot_dir: str | Path) -> None:
        self._dir = Path(snapshot_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._stack: list[UndoEntry] = []

    def safe_write_text(self, target: str | Path, new_content: str) -> UndoEntry:
        p = Path(target)
        op_id = f"undo_{int(time.time() * 1000)}_{len(self._stack)}"
        backup: str | None = None
        if p.exists():
            bk = self._dir / f"{op_id}_{p.name}.bak"
            shutil.copy2(p, bk)
            backup = str(bk)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(new_content, encoding="utf-8")
        entry = UndoEntry(op_id, "edit", str(p), str(p), backup, int(time.time() * 1000))
        self._stack.append(entry)
        return entry

    def safe_rename(self, src: str | Path, dst: str | Path) -> UndoEntry:
        s, d = Path(src), Path(dst)
        if not s.exists():
            raise FileNotFoundError(f"Cannot rename missing file: {s}")
        d.parent.mkdir(parents=True, exist_ok=True)
        s.rename(d)
        entry = UndoEntry(f"undo_{int(time.time() * 1000)}_{len(self._stack)}", "rename", str(s), str(d), None, int(time.time() * 1000))
        self._stack.append(entry)
        return entry

    def undo_last(self) -> tuple[bool, str]:
        if not self._stack:
            return False, "Undo stack khali hai — revert karne ke liye koi recent action nahi hai."
        entry = self._stack.pop()
        if entry.kind == "rename":
            d, s = Path(entry.dst_path), Path(entry.src_path)
            if d.exists():
                d.rename(s)
                return True, f"Renamed file reverted back to '{s.name}'."
            return False, f"Target '{d}' no longer exists."
        if entry.kind == "edit":
            target = Path(entry.src_path)
            if entry.backup_path and Path(entry.backup_path).exists():
                shutil.copy2(entry.backup_path, target)
                return True, f"File '{target.name}' previous content par restore kar di gayi."
            if target.exists():
                target.unlink()
                return True, f"Newly created file '{target.name}' removed on undo."
        return False, "Unsupported undo operation."

    @property
    def depth(self) -> int:
        return len(self._stack)
