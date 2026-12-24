"""Package a clean, reproducible SARA v2.0 release ZIP (excluding secrets, caches, and node_modules)."""
from __future__ import annotations

import zipfile
from pathlib import Path

EXCLUDE_DIRS = {"__pycache__", ".git", ".venv", ".venv-build", "node_modules", ".scratch", ".pytest_cache"}
EXCLUDE_FILES = {".env", ".DS_Store"}


def package_release(project_root: Path, output_zip: Path) -> int:
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(project_root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(project_root)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if path.name in EXCLUDE_FILES or path.suffix == ".pyc":
                continue
            zf.write(path, arcname=f"sara/{rel.as_posix()}")
            count += 1
    return count


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    out = root / "release" / "SARA-v2.0-portable.zip"
    n = package_release(root, out)
    print(f"Packaged {n} files into {out}")
