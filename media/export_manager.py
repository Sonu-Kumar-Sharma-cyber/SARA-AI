"""Batch export coordinator for images and videos."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .image_engine import ImageEngine
from .video_engine import VideoEngine


class ExportManager:
    def __init__(self) -> None:
        self.images = ImageEngine()
        self.videos = VideoEngine()

    def batch_export_videos(self, sources: Sequence[Path | str], out_dir: Path | str, crf: int = 28) -> list[Path]:
        dest = Path(out_dir)
        dest.mkdir(parents=True, exist_ok=True)
        outs: list[Path] = []
        for s in sources:
            p = Path(s)
            out = dest / f"{p.stem}_export.mp4"
            self.videos.compress(p, out, crf=crf)
            outs.append(out)
        return outs
