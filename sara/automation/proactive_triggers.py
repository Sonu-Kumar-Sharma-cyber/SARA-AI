"""SARA v6.0 Proactive Background Triggers (Downloads Watcher + Smart Clipboard Watcher).

Enables SARA to act proactively instead of only waiting for commands:
1. DownloadsWatcher: Detects newly completed videos (.mp4, .mov, .mkv, .webm) and
   documents (.pdf) in ~/Downloads (ignoring partial .crdownload/.part/.tmp files)
   and emits structured trigger events (e.g., NVENC auto-compress, 9:16 Reels prep,
   or instant PDF summary).
2. ClipboardWatcher: Detects actionable clipboard changes (URLs, code stack traces /
   errors, long articles) and offers instant summary/fix — while STRICTLY blocking
   secrets (API keys, JWTs, private keys, password-like strings) so sensitive data
   is NEVER sent to an LLM or logged.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".mkv", ".webm", ".avi"})
DOC_EXTENSIONS: frozenset[str] = frozenset({".pdf"})
PARTIAL_EXTENSIONS: frozenset[str] = frozenset({".crdownload", ".part", ".tmp", ".download"})

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\b(?:secret|ntn)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(password|passwd|pwd|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+"),
)

_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
_TRACEBACK_RE = re.compile(
    r"(Traceback \(most recent call last\)|Error:|Exception:|SyntaxError:|TypeError:|ReferenceError:|at .+:\d+:\d+)",
    re.IGNORECASE,
)


def is_sensitive_clipboard(text: str) -> bool:
    """Return True if clipboard text appears to contain API keys, JWTs, passwords, or private keys."""
    if not text:
        return False
    return any(rx.search(text) for rx in _SECRET_PATTERNS)


@dataclass(frozen=True)
class TriggerEvent:
    source: str          # "downloads" | "clipboard"
    action: str          # "video_auto_prep" | "pdf_summary" | "clipboard_fix_error" | "clipboard_summarize_url" | "clipboard_summarize_text"
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


class DownloadsWatcher:
    """Watches a downloads directory and emits proactive automation triggers for new files."""

    def __init__(
        self,
        watch_dir: Path | str | None = None,
        video_preset: str = "9:16_nvenc",
        on_trigger: Callable[[TriggerEvent], None] | None = None,
    ) -> None:
        self.watch_dir = Path(watch_dir) if watch_dir else (Path.home() / "Downloads")
        self.video_preset = video_preset
        self.on_trigger = on_trigger
        self._seen: set[Path] = set()

    def prime(self) -> int:
        """Record existing files so only newly added files trigger actions."""
        if not self.watch_dir.exists():
            return 0
        for p in self.watch_dir.iterdir():
            if p.is_file():
                self._seen.add(p)
        return len(self._seen)

    def scan_once(self) -> list[TriggerEvent]:
        """Scan watch_dir once and emit triggers for newly completed videos or PDFs."""
        if not self.watch_dir.exists():
            return []
        events: list[TriggerEvent] = []
        for p in sorted(self.watch_dir.iterdir()):
            if not p.is_file() or p in self._seen:
                continue
            ext = p.suffix.lower()
            if ext in PARTIAL_EXTENSIONS:
                continue
            self._seen.add(p)
            if ext in VIDEO_EXTENSIONS:
                ev = TriggerEvent(
                    source="downloads",
                    action="video_auto_prep",
                    payload={"path": str(p), "preset": self.video_preset, "size_bytes": p.stat().st_size},
                )
                events.append(ev)
                if self.on_trigger:
                    self.on_trigger(ev)
            elif ext in DOC_EXTENSIONS:
                ev = TriggerEvent(
                    source="downloads",
                    action="pdf_summary",
                    payload={"path": str(p), "size_bytes": p.stat().st_size},
                )
                events.append(ev)
                if self.on_trigger:
                    self.on_trigger(ev)
        return events


class ClipboardWatcher:
    """Smart clipboard classifier with strict secret-redaction guard."""

    def __init__(
        self,
        min_summary_chars: int = 240,
        on_trigger: Callable[[TriggerEvent], None] | None = None,
    ) -> None:
        self.min_summary_chars = max(80, int(min_summary_chars))
        self.on_trigger = on_trigger
        self._last_text: str = ""

    def inspect(self, text: str) -> TriggerEvent | None:
        """Inspect new clipboard text and return a proactive trigger (or None if ignored/sensitive)."""
        cleaned = (text or "").strip()
        if not cleaned or cleaned == self._last_text:
            return None
        self._last_text = cleaned

        # Security first: NEVER process or forward copied secrets
        if is_sensitive_clipboard(cleaned):
            return None

        ev: TriggerEvent | None = None
        if _URL_RE.match(cleaned):
            ev = TriggerEvent(
                source="clipboard",
                action="clipboard_summarize_url",
                payload={"url": cleaned},
            )
        elif _TRACEBACK_RE.search(cleaned):
            ev = TriggerEvent(
                source="clipboard",
                action="clipboard_fix_error",
                payload={"snippet": cleaned[:1200]},
            )
        elif len(cleaned) >= self.min_summary_chars:
            ev = TriggerEvent(
                source="clipboard",
                action="clipboard_summarize_text",
                payload={"char_count": len(cleaned), "preview": cleaned[:300]},
            )

        if ev is not None and self.on_trigger:
            self.on_trigger(ev)
        return ev
