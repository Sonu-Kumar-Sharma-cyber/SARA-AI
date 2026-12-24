"""SARA v5.0 Hardware & NVIDIA RTX GPU Auto-Profiler (NVENC, CUDA Whisper, Ollama, Worker Scaling)."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class HardwareProfile:
    tier: str  # rtx_ultra | gpu_high | cpu_balanced | low_spec
    gpu_name: str
    vram_mb: int
    has_nvidia_gpu: bool
    has_nvenc: bool
    video_encoder: str  # h264_nvenc | libx264
    video_preset: str  # p4 | veryfast
    max_heavy_workers: int
    max_light_workers: int
    whisper_device: str  # cuda | cpu
    whisper_compute_type: str  # float16 | int8
    whisper_model: str  # small | base
    ollama_chat_model: str
    ollama_vision_model: str
    ui_glass_blur_px: int
    cursor_fps: int


def _probe_nvidia_smi() -> tuple[str, int]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "", 0
    try:
        proc = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return "", 0
        first = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in first.split(",")]
        name = parts[0] if parts else ""
        vram = int(float(parts[1])) if len(parts) > 1 and parts[1].replace(".", "", 1).isdigit() else 0
        return name, vram
    except Exception:
        return "", 0


def _probe_ffmpeg_nvenc() -> bool:
    exe = shutil.which("ffmpeg")
    if not exe:
        return False
    try:
        proc = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=4)
        return "h264_nvenc" in (proc.stdout or "")
    except Exception:
        return False


def detect_hardware_profile(
    nvidia_probe: Callable[[], tuple[str, int]] | None = None,
    nvenc_probe: Callable[[], bool] | None = None,
    cpu_count: int | None = None,
) -> HardwareProfile:
    """Detect NVIDIA RTX GPU / NVENC / CPU threads and return optimal SARA v5.0 performance profile."""
    gpu_name, vram_mb = (nvidia_probe or _probe_nvidia_smi)()
    has_nvidia = bool(gpu_name)
    has_nvenc = bool((nvenc_probe or _probe_ffmpeg_nvenc)()) if has_nvidia else False
    cores = cpu_count if cpu_count is not None else (os.cpu_count() or 2)

    if has_nvidia and (vram_mb >= 6000 or "rtx" in gpu_name.lower()):
        return HardwareProfile(
            tier="rtx_ultra",
            gpu_name=gpu_name,
            vram_mb=vram_mb,
            has_nvidia_gpu=True,
            has_nvenc=has_nvenc,
            video_encoder="h264_nvenc" if has_nvenc else "libx264",
            video_preset="p4" if has_nvenc else "veryfast",
            max_heavy_workers=6,
            max_light_workers=12,
            whisper_device="cuda",
            whisper_compute_type="float16",
            whisper_model="small",
            ollama_chat_model="qwen2.5:7b",
            ollama_vision_model="qwen2.5vl:7b",
            ui_glass_blur_px=18,
            cursor_fps=60,
        )

    if has_nvidia:
        return HardwareProfile(
            tier="gpu_high",
            gpu_name=gpu_name,
            vram_mb=vram_mb,
            has_nvidia_gpu=True,
            has_nvenc=has_nvenc,
            video_encoder="h264_nvenc" if has_nvenc else "libx264",
            video_preset="p4" if has_nvenc else "veryfast",
            max_heavy_workers=4,
            max_light_workers=8,
            whisper_device="cuda",
            whisper_compute_type="int8",
            whisper_model="base",
            ollama_chat_model="qwen2.5:3b",
            ollama_vision_model="qwen2.5vl:3b",
            ui_glass_blur_px=14,
            cursor_fps=30,
        )

    if cores >= 8:
        return HardwareProfile(
            tier="cpu_balanced",
            gpu_name="Integrated/CPU",
            vram_mb=0,
            has_nvidia_gpu=False,
            has_nvenc=False,
            video_encoder="libx264",
            video_preset="veryfast",
            max_heavy_workers=4,
            max_light_workers=8,
            whisper_device="cpu",
            whisper_compute_type="int8",
            whisper_model="base",
            ollama_chat_model="qwen2.5:3b",
            ollama_vision_model="gemini-2.5-flash",
            ui_glass_blur_px=12,
            cursor_fps=30,
        )

    return HardwareProfile(
        tier="low_spec",
        gpu_name="Integrated/CPU",
        vram_mb=0,
        has_nvidia_gpu=False,
        has_nvenc=False,
        video_encoder="libx264",
        video_preset="ultrafast",
        max_heavy_workers=2,
        max_light_workers=4,
        whisper_device="cpu",
        whisper_compute_type="int8",
        whisper_model="tiny",
        ollama_chat_model="gemini-2.5-flash",
        ollama_vision_model="gemini-2.5-flash",
        ui_glass_blur_px=8,
        cursor_fps=15,
    )
