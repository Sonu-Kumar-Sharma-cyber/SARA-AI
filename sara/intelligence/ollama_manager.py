"""Graceful Local AI / Ollama Manager for SARA v9.0.

Detects Ollama availability and installed models without ever crashing if Ollama
is not installed, offline, or missing a requested model such as `qwen3.5:2b`.
Returns a clean, structured setup state offering install/cancel, model switch,
or cloud fallback.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional

from sara.diagnostics.error_center import ErrorCenter

# Approximate download sizes (GB) for common lightweight local models suited to 8 GB RAM laptops.
KNOWN_MODEL_SIZES_GB: Dict[str, float] = {
    "qwen3.5:2b": 1.6,
    "qwen2.5:1.5b": 1.1,
    "qwen2.5:3b": 1.9,
    "llama3.2:1b": 1.3,
    "llama3.2:3b": 2.0,
    "phi3:mini": 2.2,
    "gemma2:2b": 1.6,
    "mistral:7b": 4.1,
}


@dataclass
class OllamaModelState:
    requested_model: str
    installed: bool
    service_running: bool
    estimated_size_gb: float
    status: str  # ready | missing_model | service_offline
    user_message: str
    install_command: str
    available_models: List[str] = field(default_factory=list)
    recommended_actions: List[Dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OllamaStatus:
    host: str
    running: bool
    installed_models: List[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class OllamaManager:
    """Safe, non-crashing Ollama service and model inspector."""

    def __init__(
        self,
        host: Optional[str] = None,
        *,
        timeout_sec: float = 2.0,
        fetch_tags_fn: Optional[Callable[[str, float], Dict[str, Any]]] = None,
        error_center: Optional[ErrorCenter] = None,
    ) -> None:
        self.host = (host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        self.timeout_sec = timeout_sec
        self._fetch_tags_fn = fetch_tags_fn
        self.error_center = error_center or ErrorCenter()

    def _default_fetch_tags(self, url: str, timeout: float) -> Dict[str, Any]:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    def detect_service(self) -> OllamaStatus:
        url = f"{self.host}/api/tags"
        fetcher = self._fetch_tags_fn or self._default_fetch_tags
        try:
            payload = fetcher(url, self.timeout_sec)
            raw_models = payload.get("models") if isinstance(payload, dict) else []
            names: List[str] = []
            for item in raw_models or []:
                if isinstance(item, dict) and item.get("name"):
                    names.append(str(item["name"]))
                elif isinstance(item, str):
                    names.append(item)
            return OllamaStatus(host=self.host, running=True, installed_models=sorted(set(names)))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError) as exc:
            self.error_center.record(
                category="local_ai",
                code="ollama_offline",
                detail=str(exc),
                severity="info",
                provider="ollama",
            )
            return OllamaStatus(host=self.host, running=False, installed_models=[], error=str(exc))

    @staticmethod
    def _matches_model(requested: str, installed: List[str]) -> bool:
        req = requested.strip().lower()
        if not req:
            return False
        for name in installed:
            n = name.strip().lower()
            if n == req or n.split(":")[0] == req or (":" not in req and n == f"{req}:latest"):
                return True
        return False

    def check_model(self, model_name: str = "qwen3.5:2b") -> OllamaModelState:
        """Return a structured, non-crashing setup state for the requested local model."""
        clean_model = (model_name or "qwen3.5:2b").strip()
        size_gb = KNOWN_MODEL_SIZES_GB.get(clean_model.lower(), 2.0)
        status = self.detect_service()

        if not status.running:
            return OllamaModelState(
                requested_model=clean_model,
                installed=False,
                service_running=False,
                estimated_size_gb=size_gb,
                status="service_offline",
                user_message=(
                    f"Ollama local service abhi chal nahi rahi. Aap local model ({clean_model}, ~{size_gb} GB) "
                    "ke bina bhi cloud provider (Gemini / OpenRouter / Groq) se SARA chala sakte ho."
                ),
                install_command=f"ollama pull {clean_model}",
                available_models=[],
                recommended_actions=[
                    {"id": "use_cloud_fallback", "label": "Use Cloud Provider"},
                    {"id": "retry_detect", "label": "Retry Ollama Check"},
                    {"id": "cancel", "label": "Dismiss"},
                ],
            )

        if self._matches_model(clean_model, status.installed_models):
            return OllamaModelState(
                requested_model=clean_model,
                installed=True,
                service_running=True,
                estimated_size_gb=size_gb,
                status="ready",
                user_message=f"Local model {clean_model} ready hai.",
                install_command=f"ollama pull {clean_model}",
                available_models=status.installed_models,
                recommended_actions=[
                    {"id": "use_local", "label": f"Use {clean_model}"},
                ],
            )

        self.error_center.record(
            category="local_ai",
            code="ollama_missing_model",
            detail=f"Requested Ollama model '{clean_model}' not found in {status.installed_models}",
            severity="info",
            provider="ollama",
        )
        actions = [
            {"id": "install_model", "label": f"Install {clean_model} (~{size_gb} GB)"},
            {"id": "use_cloud_fallback", "label": "Use Cloud Provider Instead"},
            {"id": "cancel", "label": "Cancel"},
        ]
        if status.installed_models:
            actions.insert(1, {"id": "switch_model", "label": f"Switch to {status.installed_models[0]}"})

        return OllamaModelState(
            requested_model=clean_model,
            installed=False,
            service_running=True,
            estimated_size_gb=size_gb,
            status="missing_model",
            user_message=(
                f"Local model '{clean_model}' (~{size_gb} GB) abhi installed nahi hai. "
                "Install karo, dusra installed model choose karo, ya cloud provider par continue karo."
            ),
            install_command=f"ollama pull {clean_model}",
            available_models=status.installed_models,
            recommended_actions=actions,
        )
