"""FFmpeg/FFprobe manager with live -progress pipe:1 streaming, cancellation, and verification."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class MediaProbe:
    path: str
    duration_s: float
    has_video: bool
    has_audio: bool
    width: int
    height: int
    size_bytes: int


class FFmpegManager:
    def __init__(self) -> None:
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        self._active_proc: subprocess.Popen[str] | None = None

    @property
    def available(self) -> bool:
        return bool(self.ffmpeg and self.ffprobe)

    def install_guide(self) -> str:
        return (
            "FFmpeg is not installed. On Windows run: `winget install Gyan.FFmpeg` "
            "(or download from https://ffmpeg.org/download.html and add bin/ to PATH), then restart SARA."
        )

    def cancel_active(self) -> None:
        proc = self._active_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def run(
        self,
        args: list[str],
        timeout_s: float = 120.0,
        total_duration_s: float | None = None,
        on_progress: Callable[[float], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        if not self.ffmpeg:
            raise RuntimeError(self.install_guide())

        if on_progress is None and is_cancelled is None:
            cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *args]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
            if res.returncode != 0:
                raise RuntimeError(f"FFmpeg failed (code {res.returncode}): {res.stderr.strip()}")
            return res

        # Live streaming progress via -progress pipe:1
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats", "-y", *args]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self._active_proc = proc
        out_lines: list[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                out_lines.append(line)
                if is_cancelled and is_cancelled():
                    self.cancel_active()
                    raise RuntimeError("FFmpeg job cancelled by user")
                if on_progress and total_duration_s and total_duration_s > 0:
                    if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                        val_str = line.split("=", 1)[1].strip()
                        if val_str.isdigit():
                            sec = int(val_str) / 1_000_000.0
                            on_progress(min(0.99, max(0.0, sec / total_duration_s)))
                    elif line.strip() == "progress=end":
                        on_progress(1.0)
            stderr_txt = proc.stderr.read() if proc.stderr else ""
            rc = proc.wait(timeout=timeout_s)
            if rc != 0:
                raise RuntimeError(f"FFmpeg failed (code {rc}): {stderr_txt.strip()}")
            if on_progress:
                on_progress(1.0)
            return subprocess.CompletedProcess(cmd, rc, "".join(out_lines), stderr_txt)
        finally:
            self._active_proc = None

    def probe(self, media_path: Path | str) -> MediaProbe:
        p = Path(media_path)
        if not p.exists():
            raise FileNotFoundError(f"Media file not found: {p}")
        if not self.ffprobe:
            raise RuntimeError(self.install_guide())
        res = subprocess.run(
            [self.ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(p)],
            capture_output=True,
            text=True,
            timeout=15.0,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"FFprobe failed on {p}")
        data: dict[str, Any] = json.loads(res.stdout or "{}")
        streams = data.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video"), None)
        a = next((s for s in streams if s.get("codec_type") == "audio"), None)
        fmt = data.get("format", {})
        return MediaProbe(
            path=str(p),
            duration_s=float(fmt.get("duration", 0.0)),
            has_video=v is not None,
            has_audio=a is not None,
            width=int(v.get("width", 0)) if v else 0,
            height=int(v.get("height", 0)) if v else 0,
            size_bytes=int(fmt.get("size", p.stat().st_size)),
        )

    def has_nvenc(self) -> bool:
        """Check if NVIDIA NVENC (h264_nvenc) hardware encoder is available."""
        if not self.available:
            return False
        try:
            from system.gpu_profile import detect_hardware_profile
            return detect_hardware_profile().has_nvenc
        except Exception:
            return False

    def encode_args(self, prefer_gpu: bool = True, cq: int = 23) -> list[str]:
        """Return optimal FFmpeg H.264 encoder args (RTX NVENC if available, else libx264)."""
        if prefer_gpu and self.has_nvenc():
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", str(cq), "-pix_fmt", "yuv420p"]
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(cq), "-pix_fmt", "yuv420p"]
