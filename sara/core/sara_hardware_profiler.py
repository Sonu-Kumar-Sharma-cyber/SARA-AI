"""SARA Hardware & Adaptive Performance Intelligence.

Automatically detects CPU, RAM, GPU/acceleration availability, and current load,
selecting LOW_END, BALANCED, or HIGH_PERFORMANCE profiles. Never requires a
dedicated GPU — tuned to run smoothly on normal laptops (e.g. i3 + 8 GB RAM).
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class SaraHardwareProfile:
    profile_name: str  # LOW_END | BALANCED | HIGH_PERFORMANCE
    os_name: str
    cpu_cores: int
    ram_total_gb: float
    ram_available_gb: float
    cpu_load_pct: float
    gpu_name: str
    has_dedicated_gpu: bool
    hw_accel_available: bool
    max_parallel_tasks: int
    screenshot_min_interval_ms: int
    ffmpeg_threads: int
    reduced_motion: bool
    overload_warning: bool
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _read_ram_gb() -> tuple[float, float]:
    """Return (total_gb, available_gb) without hard-requiring psutil."""
    try:
        import psutil  # type: ignore

        vm = psutil.virtual_memory()
        return round(vm.total / (1024**3), 2), round(vm.available / (1024**3), 2)
    except Exception:
        pass

    # Linux /proc/meminfo fallback
    try:
        meminfo = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split(":")
                if len(parts) == 2:
                    val = parts[1].strip().split()[0]
                    if val.isdigit():
                        meminfo[parts[0]] = int(val)
        total = meminfo.get("MemTotal", 0) / (1024**2)
        avail = meminfo.get("MemAvailable", meminfo.get("MemFree", 0)) / (1024**2)
        if total > 0:
            return round(total, 2), round(avail, 2)
    except Exception:
        pass

    return 8.0, 4.0


def _read_cpu_load_pct() -> float:
    try:
        import psutil  # type: ignore

        return round(float(psutil.cpu_percent(interval=0.05)), 1)
    except Exception:
        pass
    try:
        load1, _, _ = os.getloadavg()
        cores = max(1, os.cpu_count() or 1)
        return round(min(100.0, (load1 / cores) * 100.0), 1)
    except Exception:
        return 0.0


def _detect_gpu() -> tuple[str, bool, bool]:
    """Return (gpu_name, has_dedicated_gpu, hw_accel_available)."""
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            out = subprocess.check_output(
                [nvidia_smi, "--query-gpu=name", "--format=csv,noheader"],
                timeout=2,
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
            if out:
                first = out.splitlines()[0].strip()
                return first, True, True
        except Exception:
            pass

    if platform.system() == "Windows":
        try:
            out = subprocess.check_output(
                ["wmic", "path", "win32_VideoController", "get", "name"],
                timeout=2,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            names = [ln.strip() for ln in out.splitlines() if ln.strip() and ln.strip().lower() != "name"]
            if names:
                joined = " + ".join(names)
                dedicated = any(k in joined.lower() for k in ("rtx", "gtx", "radeon rx", "quadro", "arc "))
                return joined, dedicated, dedicated
        except Exception:
            pass

    return "Integrated / CPU Fallback", False, False


class SaraHardwareProfiler:
    """Computes adaptive SARA performance profile and system health telemetry."""

    def detect(self, *, override_ram_gb: Optional[float] = None, override_cores: Optional[int] = None, override_dedicated_gpu: Optional[bool] = None) -> SaraHardwareProfile:
        cores = override_cores if override_cores is not None else max(1, os.cpu_count() or 2)
        total_gb, avail_gb = _read_ram_gb()
        if override_ram_gb is not None:
            total_gb = override_ram_gb
            avail_gb = min(avail_gb, total_gb)
        cpu_load = _read_cpu_load_pct()
        gpu_name, has_gpu, hw_accel = _detect_gpu()
        if override_dedicated_gpu is not None:
            has_gpu = override_dedicated_gpu
            hw_accel = override_dedicated_gpu
            if not has_gpu:
                gpu_name = "Integrated / CPU Fallback"

        if total_gb <= 8.5 or cores <= 4 or not has_gpu:
            if total_gb > 12.0 and cores >= 6:
                profile = "BALANCED"
                max_parallel, interval_ms, ff_threads, red_motion = 3, 500, 4, False
                rec = "Balanced profile active: smooth multitasking with controlled memory."
            elif total_gb <= 8.5 or cores <= 4:
                profile = "LOW_END"
                max_parallel, interval_ms, ff_threads, red_motion = 2, 900, 2, True
                rec = "Low-End Laptop profile active: lightweight mode, 2 FFmpeg threads, zero-lag UI."
            else:
                profile = "BALANCED"
                max_parallel, interval_ms, ff_threads, red_motion = 3, 500, 4, False
                rec = "Balanced CPU profile active: no dedicated GPU required."
        else:
            profile = "HIGH_PERFORMANCE"
            max_parallel, interval_ms, ff_threads, red_motion = 6, 250, 0, False
            rec = "High-Performance profile active: hardware acceleration and parallel workers enabled."

        ram_used_pct = ((total_gb - avail_gb) / total_gb * 100.0) if total_gb > 0 else 0.0
        overload = cpu_load >= 88.0 or ram_used_pct >= 90.0

        return SaraHardwareProfile(
            profile_name=profile,
            os_name=f"{platform.system()} {platform.release()}",
            cpu_cores=cores,
            ram_total_gb=total_gb,
            ram_available_gb=avail_gb,
            cpu_load_pct=cpu_load,
            gpu_name=gpu_name,
            has_dedicated_gpu=has_gpu,
            hw_accel_available=hw_accel,
            max_parallel_tasks=max_parallel,
            screenshot_min_interval_ms=interval_ms,
            ffmpeg_threads=ff_threads,
            reduced_motion=red_motion,
            overload_warning=overload,
            recommendation=rec,
        )


def detect_hardware_profile() -> Dict[str, Any]:
    return SaraHardwareProfiler().detect().to_dict()
