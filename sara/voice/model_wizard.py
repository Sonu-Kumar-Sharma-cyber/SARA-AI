"""SARA v7.0 Hardware-Aware Local Voice Model & Wake-Word Bundle Wizard.

Inspects actual RAM/CPU/GPU headroom before recommending lightweight local voice
models (Whisper + Piper/Kokoro + openWakeWord). Shows exact download size and
requires explicit owner approval before any download.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from system.gpu_profile import HardwareProfile, detect_hardware_profile


@dataclass(frozen=True)
class VoiceModelBundle:
    bundle_id: str
    label: str
    stt_model: str
    tts_model: str
    wake_model: str
    download_size_mb: int
    min_ram_gb: float
    requires_cuda: bool
    sha256_required: bool = True
    notes: str = ""


VOICE_BUNDLES: tuple[VoiceModelBundle, ...] = (
    VoiceModelBundle(
        bundle_id="eco_cpu_8gb",
        label="Eco CPU Bundle (Intel HD / 8 GB RAM)",
        stt_model="faster-whisper-tiny-int8",
        tts_model="piper-hi-en-medium",
        wake_model="openwakeword-hey-sara-v1",
        download_size_mb=148,
        min_ram_gb=4.0,
        requires_cuda=False,
        notes="Low idle RAM, CPU-only int8 inference, Hindi/English/Hinglish support.",
    ),
    VoiceModelBundle(
        bundle_id="balanced_cpu_16gb",
        label="Balanced CPU Bundle (16 GB RAM)",
        stt_model="faster-whisper-base-int8",
        tts_model="piper-hi-en-high",
        wake_model="openwakeword-hey-sara-v1",
        download_size_mb=245,
        min_ram_gb=12.0,
        requires_cuda=False,
        notes="Higher Hindi/Hinglish transcription accuracy without requiring a GPU.",
    ),
    VoiceModelBundle(
        bundle_id="rtx_gpu_pro",
        label="RTX CUDA Bundle (NVIDIA GPU >= 6 GB VRAM)",
        stt_model="faster-whisper-small-fp16",
        tts_model="kokoro-82m-onnx",
        wake_model="openwakeword-hey-sara-v1",
        download_size_mb=820,
        min_ram_gb=12.0,
        requires_cuda=True,
        notes="Sub-second CUDA Whisper + neural Kokoro TTS; lazy-unloaded when idle.",
    ),
)


class LocalVoiceModelWizard:
    """Recommends compatible offline voice bundles with explicit size & approval disclosure."""

    def recommend(
        self,
        hw: HardwareProfile | None = None,
        *,
        ram_gb_override: float | None = None,
        free_disk_gb: float = 10.0,
    ) -> dict[str, Any]:
        profile = hw or detect_hardware_profile()
        ram_gb = float(ram_gb_override) if ram_gb_override is not None else max(4.0, float(getattr(profile, "ram_gb", 8.0)))
        has_cuda = bool(getattr(profile, "has_nvidia_gpu", False))

        compatible: list[VoiceModelBundle] = []
        for b in VOICE_BUNDLES:
            if b.requires_cuda and not has_cuda:
                continue
            if ram_gb < b.min_ram_gb:
                continue
            if (b.download_size_mb / 1024.0) * 2.0 > free_disk_gb:
                continue
            compatible.append(b)

        selected = compatible[-1] if compatible else VOICE_BUNDLES[0]
        return {
            "recommended_bundle": selected.bundle_id,
            "label": selected.label,
            "download_size_mb": selected.download_size_mb,
            "requires_owner_approval": True,
            "sha256_verified_before_use": selected.sha256_required,
            "components": {
                "stt": selected.stt_model,
                "tts": selected.tts_model,
                "wake_word": selected.wake_model,
            },
            "compatible_bundles": [b.bundle_id for b in compatible],
            "notes": selected.notes,
        }
