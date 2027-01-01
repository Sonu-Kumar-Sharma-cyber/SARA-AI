"""External tool discovery helpers."""
from __future__ import annotations
import shutil

def discover_external_tools() -> dict[str, str | None]:
    return {
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "git": shutil.which("git"),
        "node": shutil.which("node"),
        "python": shutil.which("python3") or shutil.which("python"),
    }
