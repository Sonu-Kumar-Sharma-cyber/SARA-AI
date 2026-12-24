"""Tier 1 deterministic native filesystem utilities."""
from __future__ import annotations

import shutil
from pathlib import Path


class SafeFilesystem:
    def __init__(self, allowed_root: Path | str | None = None) -> None:
        self.allowed_root = Path(allowed_root).resolve() if allowed_root else None

    def _check_path(self, p: Path | str) -> Path:
        resolved = Path(p).resolve()
        if self.allowed_root is not None:
            try:
                resolved.relative_to(self.allowed_root)
            except ValueError as exc:
                raise PermissionError(f"Path outside approved root: {resolved}") from exc
        return resolved

    def list_files(self, folder: Path | str, pattern: str = "*") -> list[Path]:
        root = self._check_path(folder)
        return sorted(root.glob(pattern))

    def create_text_file(self, path: Path | str, content: str, overwrite: bool = False) -> Path:
        target = self._check_path(path)
        if target.exists() and not overwrite:
            raise FileExistsError(f"Refusing to overwrite existing file without permission: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def copy_file(self, src: Path | str, dst: Path | str) -> Path:
        s = self._check_path(src)
        d = self._check_path(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, d)
        return d
