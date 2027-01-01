"""Unified sanitized diagnostic log and OWASP LLM02 secret redactor for SARA v9.0.

Adapted in part from OpenUltron's data-leak guard (Apache 2.0). Never exposes raw
API keys, JWTs, PEM keys, passwords, or OTP codes in logs, UI status chips, or
outbound cloud payloads.
"""

from __future__ import annotations

import os
import re
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional

HIDDEN = "[hidden]"

_SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\b(?:sk|rk|pk|gsk|xai)-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bnvapi-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bsk-or-v1-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]

_LABELLED_SECRET = re.compile(
    r"(?i)\b(password|passcode|passwd|pwd|pin|cvv|cvc|secret|api[ _-]?key|access[ _-]?token|auth[ _-]?token|bearer)"
    r"(\s*(?:is|:|=|-|\s)\s*)([^\s&,\"']+)"
)

_OTP_PATTERN = re.compile(
    r"(?i)\b(otp|verification code|one[- ]time (?:passcode|password|code)|2fa code)"
    r"(\s*(?:is|:|=|-)\s*)(\d{4,8})\b"
)

_SECRET_ENV_NAMES = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OPENROUTER_API_KEY",
    "NVIDIA_API_KEY",
    "GROQ_API_KEY",
    "OPENAI_API_KEY",
    "ELEVENLABS_API_KEY",
    "OMNIROUTE_API_KEY",
)


class SecretRedactor:
    """Redacts credentials, tokens, private keys, and OTPs before logging or cloud sends."""

    def __init__(self, extra_secrets: Optional[List[str]] = None) -> None:
        self._extra = [s for s in (extra_secrets or []) if s and len(s) >= 8]

    def redact(self, text: Any) -> str:
        if text is None:
            return ""
        s = str(text)
        for pat in _SECRET_PATTERNS:
            s = pat.sub(HIDDEN, s)
        s = _LABELLED_SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", s)
        s = _OTP_PATTERN.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", s)

        # Also redact any live secret values present in process environment.
        for env_name in _SECRET_ENV_NAMES:
            val = os.environ.get(env_name, "").strip()
            if val and len(val) >= 8 and val in s:
                s = s.replace(val, HIDDEN)
        for val in self._extra:
            if val in s:
                s = s.replace(val, HIDDEN)
        return s


_DEFAULT_REDACTOR = SecretRedactor()


def redact_secrets(text: Any) -> str:
    return _DEFAULT_REDACTOR.redact(text)


@dataclass
class DiagnosticEntry:
    timestamp: float
    category: str
    severity: str
    code: str
    user_message: str
    detail: str = ""
    provider: str = ""
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ErrorCenter:
    """Bounded in-memory diagnostic store with sanitized entries and friendly user messages."""

    FRIENDLY_MAP: Dict[str, str] = {
        "auth_invalid": "API key invalid ya missing hai — Settings mein key check karo ya dusra provider try karo.",
        "permission_denied": "Is provider ya model ka access deny hua (403) — agle provider par switch kar raha hoon.",
        "model_not_found": "Selected model available nahi mila (404) — Settings mein valid model choose karo.",
        "bad_request": "Request format reject hua (400) — safe fallback provider try kar raha hoon.",
        "rate_limited": "Provider rate limit par hai (429) — thoda wait ya agle provider par failover ho raha hai.",
        "server_error": "Provider server temporarily down hai (5xx) — backup provider par switch kar raha hoon.",
        "timeout": "Provider response mein zyada time lag raha hai — backup provider try kar raha hoon.",
        "network_error": "Internet ya endpoint reachable nahi hai — connection check karo ya local mode use karo.",
        "stream_interrupted": "Response stream beech mein toot gayi — safe retry/failover chal raha hai.",
        "ollama_missing_model": "Local Ollama model installed nahi hai — install kar sakte ho ya cloud provider use kar sakte ho.",
        "ollama_offline": "Ollama local service chal nahi rahi — cloud provider se continue kar sakte ho.",
        "omniroute_unavailable": "Optional OmniRoute proxy offline hai — direct configured providers use ho rahe hain.",
    }

    def __init__(self, max_entries: int = 200) -> None:
        self._entries: Deque[DiagnosticEntry] = deque(maxlen=max_entries)
        self._redactor = SecretRedactor()

    def friendly_message(self, code: str, fallback: str = "") -> str:
        if code in self.FRIENDLY_MAP:
            return self.FRIENDLY_MAP[code]
        return self._redactor.redact(fallback or "Kuch technical issue aaya — SARA safe fallback use kar rahi hai.")

    def record(
        self,
        *,
        category: str,
        code: str,
        detail: str = "",
        severity: str = "warning",
        provider: str = "",
        user_message: str = "",
        meta: Optional[Dict[str, Any]] = None,
    ) -> DiagnosticEntry:
        clean_detail = self._redactor.redact(detail)
        clean_user = self._redactor.redact(user_message) if user_message else self.friendly_message(code, clean_detail)
        clean_meta = {str(k): self._redactor.redact(v) for k, v in (meta or {}).items()}
        entry = DiagnosticEntry(
            timestamp=round(time.time(), 3),
            category=category,
            severity=severity,
            code=code,
            user_message=clean_user,
            detail=clean_detail,
            provider=provider,
            meta=clean_meta,
        )
        self._entries.append(entry)
        return entry

    def recent(self, limit: int = 30) -> List[Dict[str, Any]]:
        items = list(self._entries)[-max(1, limit):]
        return [e.to_dict() for e in reversed(items)]

    def clear(self) -> None:
        self._entries.clear()
