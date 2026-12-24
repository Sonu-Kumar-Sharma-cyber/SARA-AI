"""Real FFmpeg video editing engine preserving A/V sync and source media."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Sequence

from .ffmpeg_manager import FFmpegManager, MediaProbe


class VideoEngine:
    def __init__(self, ffmpeg: FFmpegManager | None = None) -> None:
        self.ff = ffmpeg or FFmpegManager()

    def _ensure_safe_output(self, src: Path, dst: Path | str) -> Path:
        out = Path(dst)
        if out.resolve() == src.resolve():
            raise ValueError("Refusing to overwrite source video without explicit permission")
        out.parent.mkdir(parents=True, exist_ok=True)
        return out

    def trim(self, src: Path | str, start_s: float, duration_s: float, dst: Path | str) -> MediaProbe:
        p = Path(src)
        out = self._ensure_safe_output(p, dst)
        self.ff.run([
            "-ss", str(start_s), "-i", str(p), "-t", str(duration_s),
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-movflags", "+faststart", str(out),
        ])
        return self.ff.probe(out)

    def merge(self, clips: Sequence[Path | str], dst: Path | str) -> MediaProbe:
        if len(clips) < 2:
            raise ValueError("merge requires at least 2 video clips")
        out = Path(dst)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
            for c in clips:
                escaped = str(Path(c).resolve()).replace("'", "'\\''")
                tf.write(f"file '{escaped}'\n")
            list_path = Path(tf.name)
        try:
            self.ff.run([
                "-f", "concat", "-safe", "0", "-i", str(list_path),
                "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", str(out),
            ])
        finally:
            list_path.unlink(missing_ok=True)
        return self.ff.probe(out)

    def compress(self, src: Path | str, dst: Path | str, crf: int = 28) -> MediaProbe:
        p = Path(src)
        out = self._ensure_safe_output(p, dst)
        self.ff.run([
            "-i", str(p), "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out),
        ])
        return self.ff.probe(out)

    def export_aspect(self, src: Path | str, dst: Path | str, aspect: str = "9:16") -> MediaProbe:
        p = Path(src)
        out = self._ensure_safe_output(p, dst)
        vf = (
            "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2"
            if aspect == "9:16"
            else "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2"
        )
        self.ff.run(["-i", str(p), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", str(out)])
        return self.ff.probe(out)

    def extract_audio(self, src: Path | str, dst: Path | str) -> MediaProbe:
        p = Path(src)
        out = self._ensure_safe_output(p, dst)
        self.ff.run(["-i", str(p), "-vn", "-c:a", "aac", str(out)])
        return self.ff.probe(out)

    def extract_thumbnail(self, src: Path | str, dst: Path | str, at_s: float = 0.5) -> Path:
        p = Path(src)
        out = self._ensure_safe_output(p, dst)
        self.ff.run(["-ss", str(at_s), "-i", str(p), "-frames:v", "1", str(out)])
        return out

    def burn_subtitles(self, src: Path | str, srt_path: Path | str, dst: Path | str) -> MediaProbe:
        p = Path(src)
        srt = Path(srt_path)
        if not srt.exists():
            raise FileNotFoundError(f"Subtitle file not found: {srt}")
        out = self._ensure_safe_output(p, dst)
        escaped = str(srt.resolve()).replace("\\", "/").replace(":", "\\:")
        self.ff.run([
            "-i", str(p), "-vf", f"subtitles='{escaped}'",
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", str(out),
        ])
        return self.ff.probe(out)
