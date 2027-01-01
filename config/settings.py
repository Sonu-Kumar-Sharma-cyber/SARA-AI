"""Centralized settings, secret masking, and Windows Credential Manager support."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*_args: Any, **_kwargs: Any) -> bool:
        return False


SECRET_ENV_KEYS = (
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENAI_COMPATIBLE_API_KEY",
    "ELEVENLABS_API_KEY",
)


def mask_secret(value: str | None) -> str:
    """Mask an API key or secret so it never leaks into logs or UI."""
    if not value:
        return ""
    s = str(value).strip()
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}{'*' * min(12, len(s) - 8)}{s[-4:]}"


def _read_keyring_secret(service: str, key: str) -> str:
    """Read a secret from Windows Credential Manager / OS keyring if installed."""
    try:
        import keyring  # type: ignore
        val = keyring.get_password(service, key)
        return str(val).strip() if val else ""
    except Exception:
        return ""


def store_secret_securely(key: str, value: str, service: str = "SARA_Desktop_Agent") -> bool:
    """Store a secret in OS Credential Manager (Windows Credential Manager on Win32)."""
    try:
        import keyring  # type: ignore
        keyring.set_password(service, key, value)
        return True
    except Exception:
        return False


def get_secret(key: str, env: dict[str, str] | None = None, service: str = "SARA_Desktop_Agent") -> str:
    """Resolve secret preferring environment variable, then OS Credential Manager."""
    source = env if env is not None else os.environ
    val = source.get(key, "").strip()
    if val:
        return val
    return _read_keyring_secret(service, key)


@dataclass
class SaraSettings:
    provider: str = "gemini"
    model: str = "gemini-2.5-flash"
    fallback_providers: list[str] = field(default_factory=lambda: ["openai", "openrouter", "ollama"])
    execution_mode: str = "drive"
    esc_abort_interval_ms: int = 600
    emergency_hotkey: str = "CTRL+SHIFT+ESC"
    capture_interval_ms: int = 500
    capture_quality: int = 80
    log_level: str = "INFO"
    wake_word: str = "hey sara"
    stt_provider: str = "auto"
    tts_provider: str = "elevenlabs"
    elevenlabs_voice_id: str = ""
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    data_dir: Path = field(default_factory=lambda: Path.home() / ".sara")
    api_keys: dict[str, str] = field(default_factory=dict)
    base_urls: dict[str, str] = field(default_factory=dict)
    request_timeout_s: float = 30.0
    max_retries: int = 2
    shutdown_timeout_s: float = 2.0

    def masked_summary(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "fallback_providers": list(self.fallback_providers),
            "execution_mode": self.execution_mode,
            "data_dir": str(self.data_dir),
            "configured_keys": {k: mask_secret(v) for k, v in self.api_keys.items() if v},
            "tts_provider": self.tts_provider,
            "stt_provider": self.stt_provider,
            "wake_word": self.wake_word,
        }

    def missing_key_explanation(self, provider: str | None = None) -> str | None:
        p = (provider or self.provider).lower()
        key_map = {
            "gemini": "GEMINI_API_KEY",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "deepseek": "DEEPSEEK_API_KEY",
            "openrouter": "OPENROUTER_API_KEY",
        }
        if p in ("ollama", "lmstudio", "fake"):
            return None
        env_var = key_map.get(p)
        if env_var and not self.api_keys.get(env_var):
            return (
                f"Missing {env_var} for provider '{p}'. "
                f"Set {env_var} in your .env file, Windows Credential Manager, or SARA Connections tab."
            )
        return None


def load_settings(env_file: Path | str | None = None, env: dict[str, str] | None = None) -> SaraSettings:
    """Load SARA settings without mutating or deleting existing user config."""
    if env is None:
        if env_file:
            load_dotenv(dotenv_path=str(env_file), override=False)
        else:
            load_dotenv(override=False)
    src = env if env is not None else os.environ

    raw_fallbacks = src.get("SARA_FALLBACK_PROVIDERS", "openai,openrouter,ollama")
    fallbacks = [p.strip().lower() for p in raw_fallbacks.split(",") if p.strip()]

    data_dir_str = src.get("SARA_DATA_DIR", "").strip()
    data_dir = Path(data_dir_str) if data_dir_str else (Path.home() / ".sara")

    api_keys = {k: get_secret(k, env=src) for k in SECRET_ENV_KEYS}
    base_urls = {
        "ollama": src.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").strip(),
        "lmstudio": src.get("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1").strip(),
        "openai_compatible": src.get("OPENAI_COMPATIBLE_BASE_URL", "").strip(),
    }

    mode = src.get("SARA_EXECUTION_MODE", "drive").strip().lower()
    if mode not in ("drive", "guide", "dry-run"):
        mode = "drive"

    return SaraSettings(
        provider=src.get("SARA_PROVIDER", "gemini").strip().lower() or "gemini",
        model=src.get("SARA_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        fallback_providers=fallbacks,
        execution_mode=mode,
        esc_abort_interval_ms=max(150, int(src.get("SARA_ESC_ABORT_INTERVAL_MS", "600"))),
        emergency_hotkey=src.get("SARA_EMERGENCY_HOTKEY", "CTRL+SHIFT+ESC").strip(),
        capture_interval_ms=max(50, int(src.get("SARA_CAPTURE_INTERVAL_MS", "500"))),
        log_level=src.get("SARA_LOG_LEVEL", "INFO").strip().upper(),
        wake_word=src.get("SARA_WAKE_WORD", "hey sara").strip().lower(),
        stt_provider=src.get("SARA_STT_PROVIDER", "auto").strip().lower(),
        tts_provider=src.get("SARA_TTS_PROVIDER", "elevenlabs").strip().lower(),
        elevenlabs_voice_id=src.get("ELEVENLABS_VOICE_ID", "").strip(),
        elevenlabs_model_id=src.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2").strip(),
        data_dir=data_dir,
        api_keys=api_keys,
        base_urls=base_urls,
    )
