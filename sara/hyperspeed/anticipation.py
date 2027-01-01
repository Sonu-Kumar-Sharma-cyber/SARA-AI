"""Layer 0 — Pre-Speech Predictive & Anticipatory Pre-Warming Engine.

Strict Pre-Speech Safety Law:
- Pre-speech phase performs ONLY 100% side-effect-free preparation (RAM path resolution,
  HWND lookup, clipboard type classification with secret redaction, Markov habit scoring,
  compact context pre-packing, and socket/TTS pre-warm signals).
- NEVER auto-executes apps, clicks UI, deletes files, or sends messages before speech!
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SENSITIVE_CLIPBOARD_RE = re.compile(
    r"(?:api[_-]?key|secret|password|passwd|bearer\s+[a-z0-9._-]+|sk-[a-z0-9]{16,}|ghp_[a-z0-9]{20,}|-----BEGIN\s+(?:RSA|EC|OPENSSH)?\s*PRIVATE KEY-----)",
    re.IGNORECASE,
)
TRACEBACK_RE = re.compile(
    r"(?:Traceback \(most recent call last\)|Exception:|Error:|NullPointerException|SyntaxError|TypeError|at line \d+)",
    re.IGNORECASE,
)
URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
PATH_RE = re.compile(r"^(?:[A-Za-z]:\\|/|~/)[^\n]{2,260}$")


@dataclass(frozen=True)
class ContextSnapshot:
    active_process: str = ""
    active_title: str = ""
    active_workspace: str = ""
    clipboard_kind: str = "empty"  # empty | url | filepath | traceback | text | redacted_secret
    clipboard_preview: str = ""  # strictly redacted if secret
    time_bucket: str = "afternoon"  # morning | afternoon | evening | night
    day_of_week: int = 0
    captured_at_ns: int = field(default_factory=time.perf_counter_ns)


@dataclass
class HotReadinessItem:
    intent: str
    target: str
    probability: float
    resolved_exe: Optional[str] = None
    running_hwnd: Optional[int] = None
    context_packet: Dict[str, Any] = field(default_factory=dict)
    prepared_at_ns: int = field(default_factory=time.perf_counter_ns)
    side_effect_free: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent": self.intent,
            "target": self.target,
            "probability": round(self.probability, 3),
            "resolved_exe": self.resolved_exe,
            "running_hwnd": self.running_hwnd,
            "side_effect_free": self.side_effect_free,
            "has_context_packet": bool(self.context_packet),
        }


class AppRegistry:
    """RAM-indexed app/folder/HWND directory for sub-millisecond lookups (zero disk scan at command time)."""

    DEFAULT_APPS: Dict[str, Dict[str, Any]] = {
        "chrome": {
            "exe": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "aliases": ["chrome", "google chrome", "browser", "krome"],
        },
        "edge": {
            "exe": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "aliases": ["edge", "microsoft edge", "msedge"],
        },
        "vscode": {
            "exe": r"code",
            "aliases": ["vscode", "vs code", "visual studio code", "code"],
        },
        "explorer": {
            "exe": r"C:\Windows\explorer.exe",
            "aliases": ["explorer", "file explorer", "files", "my computer", "folder"],
        },
        "calculator": {
            "exe": r"C:\Windows\System32\calc.exe",
            "aliases": ["calculator", "calc", "hisab"],
        },
        "notepad": {
            "exe": r"C:\Windows\System32\notepad.exe",
            "aliases": ["notepad", "notes"],
        },
        "paint": {
            "exe": r"C:\Windows\System32\mspaint.exe",
            "aliases": ["paint", "ms paint", "mspaint", "drawing"],
        },
        "terminal": {
            "exe": r"C:\Windows\System32\cmd.exe",
            "aliases": ["terminal", "cmd", "command prompt", "powershell", "wt"],
        },
        "spotify": {
            "exe": r"spotify.exe",
            "aliases": ["spotify", "music"],
        },
        "settings": {
            "exe": r"ms-settings:",
            "aliases": ["settings", "windows settings"],
        },
        "chatgpt": {
            "exe": r"https://chatgpt.com",
            "aliases": ["chatgpt", "chat gpt"],
        },
        "chess": {
            "exe": r"https://www.chess.com",
            "aliases": ["chess"],
        },
    }

    def __init__(self, extra_folders: Optional[Dict[str, str]] = None) -> None:
        self._apps: Dict[str, str] = {}
        self._alias_to_canonical: Dict[str, str] = {}
        self._hwnds: Dict[str, int] = {}
        self._folders: Dict[str, str] = {
            "sara": str(Path.cwd()),
            "downloads": str(Path.home() / "Downloads"),
            "desktop": str(Path.home() / "Desktop"),
            "documents": str(Path.home() / "Documents"),
        }
        if extra_folders:
            for k, v in extra_folders.items():
                self._folders[k.lower()] = v
        for canonical, spec in self.DEFAULT_APPS.items():
            self._apps[canonical] = spec["exe"]
            for al in spec["aliases"]:
                self._alias_to_canonical[al.lower()] = canonical

    def register_app(self, canonical: str, exe_path: str, aliases: Optional[List[str]] = None) -> None:
        c = canonical.strip().lower()
        self._apps[c] = exe_path
        self._alias_to_canonical[c] = c
        for al in aliases or []:
            self._alias_to_canonical[al.strip().lower()] = c

    def update_hwnd(self, canonical: str, hwnd: Optional[int]) -> None:
        c = canonical.strip().lower()
        if hwnd is None:
            self._hwnds.pop(c, None)
        else:
            self._hwnds[c] = int(hwnd)

    def resolve_app(self, query: str) -> Tuple[Optional[str], Optional[str], Optional[int]]:
        q = str(query or "").strip().lower()
        canonical = self._alias_to_canonical.get(q)
        if canonical is None:
            return None, None, None
        return canonical, self._apps.get(canonical), self._hwnds.get(canonical)

    def prefix_matches(self, prefix: str) -> List[str]:
        p = str(prefix or "").strip().lower()
        if not p:
            return []
        hits = set()
        for alias, canonical in self._alias_to_canonical.items():
            if alias.startswith(p):
                hits.add(canonical)
        return sorted(hits)

    def resolve_folder(self, query: str) -> Optional[str]:
        q = str(query or "").strip().lower().replace(" folder", "").strip()
        return self._folders.get(q)


def classify_clipboard(raw_text: Optional[str]) -> Tuple[str, str]:
    """Classify clipboard content safely; redact secrets/passwords completely."""
    text = (raw_text or "").strip()
    if not text:
        return "empty", ""
    if SENSITIVE_CLIPBOARD_RE.search(text):
        return "redacted_secret", ""
    if URL_RE.match(text):
        return "url", text[:240]
    if PATH_RE.match(text):
        return "filepath", text[:240]
    if TRACEBACK_RE.search(text):
        return "traceback", text[:400]
    return "text", text[:240]


def _time_bucket(now: Optional[_dt.datetime] = None) -> Tuple[str, int]:
    dt = now or _dt.datetime.now()
    h = dt.hour
    if 5 <= h < 12:
        b = "morning"
    elif 12 <= h < 17:
        b = "afternoon"
    elif 17 <= h < 22:
        b = "evening"
    else:
        b = "night"
    return b, dt.weekday()


class AnticipationEngine:
    """Layer 0 Pre-Speech Prediction & Hot Readiness Cache (100% side-effect-free)."""

    def __init__(
        self,
        db_path: str = ":memory:",
        registry: Optional[AppRegistry] = None,
    ) -> None:
        self.registry = registry or AppRegistry()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS habit_transitions (
                active_process TEXT NOT NULL,
                time_bucket TEXT NOT NULL,
                prev_intent TEXT NOT NULL,
                next_intent TEXT NOT NULL,
                target TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (active_process, time_bucket, prev_intent, next_intent, target)
            )
            """
        )
        self._conn.commit()
        self.last_context: ContextSnapshot = ContextSnapshot()
        self.hot_cache: Dict[str, HotReadinessItem] = {}
        self.pre_warm_signals: Dict[str, Any] = {
            "llm_socket_warmed": False,
            "tts_stream_warmed": False,
            "warmed_at_ns": 0,
        }
        self.side_effects_executed_during_prespeech: int = 0

    def record_habit(
        self,
        active_process: str,
        prev_intent: str,
        next_intent: str,
        target: str,
        time_bucket: Optional[str] = None,
    ) -> None:
        tb = time_bucket or _time_bucket()[0]
        self._conn.execute(
            """
            INSERT INTO habit_transitions (active_process, time_bucket, prev_intent, next_intent, target, count)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(active_process, time_bucket, prev_intent, next_intent, target)
            DO UPDATE SET count = count + 1
            """,
            (active_process.lower(), tb, prev_intent.lower(), next_intent.lower(), target.lower()),
        )
        self._conn.commit()

    def observe_context(
        self,
        *,
        active_process: str = "",
        active_title: str = "",
        active_workspace: str = "",
        clipboard_text: Optional[str] = None,
        prev_intent: str = "",
    ) -> List[HotReadinessItem]:
        """Update lightweight context and pre-warm Top-3 predicted intents in RAM (side-effect-free)."""
        tb, dow = _time_bucket()
        clip_kind, clip_preview = classify_clipboard(clipboard_text)
        snap = ContextSnapshot(
            active_process=active_process.lower(),
            active_title=active_title,
            active_workspace=active_workspace,
            clipboard_kind=clip_kind,
            clipboard_preview=clip_preview,
            time_bucket=tb,
            day_of_week=dow,
        )
        self.last_context = snap

        candidates: List[Tuple[str, str, float, Dict[str, Any]]] = []

        # 1. Context-driven deterministic predictions (e.g., traceback in VS Code -> explain/fix)
        if clip_kind == "traceback":
            candidates.append(
                (
                    "explain_error",
                    active_process or "vscode",
                    0.82,
                    {"clipboard_kind": "traceback", "snippet": clip_preview},
                )
            )
        elif clip_kind == "url":
            candidates.append(
                ("summarize_url", clip_preview, 0.72, {"clipboard_kind": "url", "url": clip_preview})
            )

        # 2. Local SQLite Markov habit lookup
        rows = self._conn.execute(
            """
            SELECT next_intent, target, count
            FROM habit_transitions
            WHERE active_process = ? AND time_bucket = ?
            ORDER BY count DESC
            LIMIT 5
            """,
            (snap.active_process, tb),
        ).fetchall()
        total = sum(r[2] for r in rows) or 1
        for next_intent, target, cnt in rows:
            prob = min(0.95, 0.35 + 0.6 * (cnt / float(total)))
            candidates.append((next_intent, target, prob, {"source": "markov_habit"}))

        # 3. Default lightweight top habits if DB is cold
        if len(candidates) < 3:
            for intent, tgt, p in (
                ("open_app", "chrome", 0.45),
                ("open_app", "vscode", 0.40),
                ("volume_control", "up", 0.30),
            ):
                candidates.append((intent, tgt, p, {"source": "default_prior"}))

        # Deduplicate & keep Top-3
        seen = set()
        top3: List[HotReadinessItem] = []
        for intent, target, prob, ctx_pkt in sorted(candidates, key=lambda x: x[2], reverse=True):
            key = f"{intent}:{target}"
            if key in seen:
                continue
            seen.add(key)
            _, exe, hwnd = self.registry.resolve_app(target)
            item = HotReadinessItem(
                intent=intent,
                target=target,
                probability=prob,
                resolved_exe=exe,
                running_hwnd=hwnd,
                context_packet=ctx_pkt,
                side_effect_free=True,
            )
            top3.append(item)
            if len(top3) == 3:
                break

        self.hot_cache = {f"{it.intent}:{it.target}": it for it in top3}
        return top3

    def on_wake_prewarm(self) -> Dict[str, Any]:
        """Instant side-effect-free socket/TTS pre-warm triggered on wake phoneme / PTT press."""
        now = time.perf_counter_ns()
        self.pre_warm_signals = {
            "llm_socket_warmed": True,
            "tts_stream_warmed": True,
            "warmed_at_ns": now,
            "hot_items": len(self.hot_cache),
        }
        return dict(self.pre_warm_signals)

    def lookup_hot(self, intent: str, target: str) -> Optional[HotReadinessItem]:
        return self.hot_cache.get(f"{intent.lower()}:{target.lower()}")

    def hud_suggestions(self, max_items: int = 2) -> List[Dict[str, Any]]:
        items = sorted(self.hot_cache.values(), key=lambda x: x.probability, reverse=True)
        return [it.to_dict() for it in items[:max_items]]

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
