"""Layer 3 — Zero-LLM Deterministic Fast Path (< 15 ms) & 3-Tier Intent Router.

Supports English, Hindi, and Hinglish commands, prefix disambiguation ("Open Ch..." -> ambiguous
between Chrome/ChatGPT/Chess), compound chain splitting ("VS Code kholo aur SARA folder open karo"),
and strict risk classification (LOW / MEDIUM / HIGH).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from .anticipation import AppRegistry


class RouteTier(str, Enum):
    TIER_1 = "TIER_1"  # Instant deterministic local fast path (< 15ms, ZERO LLM)
    TIER_2 = "TIER_2"  # Lightweight smart path (fast small LLM + direct tool)
    TIER_3 = "TIER_3"  # Full autonomous brain path (parallel planning + execution)


class RiskLevel(str, Enum):
    LOW = "LOW"        # Safe & reversible (open/focus app, volume, screenshot, open folder)
    MEDIUM = "MEDIUM"  # Read/query/summarize/draft
    HIGH = "HIGH"      # Destructive, external comms, shutdown, delete, payment, credentials


@dataclass
class RoutedIntent:
    tier: RouteTier
    intent: str
    target: str = ""
    args: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    risk: RiskLevel = RiskLevel.MEDIUM
    ambiguous_candidates: List[str] = field(default_factory=list)
    is_compound: bool = False
    sub_clauses: List["RoutedIntent"] = field(default_factory=list)
    raw_text: str = ""

    @property
    def intent_hash(self) -> str:
        payload = f"{self.tier.value}:{self.intent}:{self.target}:{sorted(self.args.items())}"
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tier": self.tier.value,
            "intent": self.intent,
            "target": self.target,
            "args": dict(self.args),
            "confidence": round(self.confidence, 3),
            "risk": self.risk.value,
            "intent_hash": self.intent_hash,
            "ambiguous_candidates": list(self.ambiguous_candidates),
            "is_compound": self.is_compound,
            "sub_clauses": [c.to_dict() for c in self.sub_clauses],
        }


# Compiled patterns for sub-millisecond deterministic routing.
# Negative lookahead prevents stripping "SARA" when it names the SARA folder/project/workspace!
WAKE_PREFIX_RE = re.compile(
    r"^(?:(?:hey|ok)\s+sara[,\s]+|sara(?![\s]+(?:folder|project|workspace|code|app|repo)\b)[,\s]+)",
    re.IGNORECASE,
)
COMPOUND_SPLIT_RE = re.compile(r"\s+(?:and|aur|phir|then)\s+", re.IGNORECASE)

HIGH_RISK_RE = re.compile(
    r"\b(?:delete|remove|erase|rm\s+-rf|format|wipe|shutdown|shut\s+down|restart|reboot|send\s+(?:email|mail|whatsapp|message)|pay|transfer\s+money|password|credential|uninstall)\b",
    re.IGNORECASE,
)

OPEN_APP_EN_RE = re.compile(
    r"^(?:open|launch|start|switch\s+to|focus)\s+(?:the\s+)?(.+?)(?:\s+app)?$",
    re.IGNORECASE,
)
OPEN_APP_HI_RE = re.compile(
    r"^(.+?)\s+(?:kholo|khol\s+do|open\s+karo|chalu\s+karo|chalao|dikhao)$",
    re.IGNORECASE,
)
CLOSE_APP_RE = re.compile(
    r"^(?:close|band\s+karo|exit)\s+(.+?)$|^(.+?)\s+(?:band\s+karo|close\s+karo)$",
    re.IGNORECASE,
)
VOLUME_UP_RE = re.compile(
    r"\b(?:volume\s+up|increase\s+volume|louder|awaz\s+badhao|awaaz\s+badhao|volume\s+badhao)\b",
    re.IGNORECASE,
)
VOLUME_DOWN_RE = re.compile(
    r"\b(?:volume\s+down|decrease\s+volume|quieter|awaz\s+kam\s+karo|awaaz\s+kam\s+karo|volume\s+kam\s+karo)\b",
    re.IGNORECASE,
)
VOLUME_MUTE_RE = re.compile(
    r"\b(?:mute|unmute|awaz\s+band\s+karo|chup\s+karo)\b",
    re.IGNORECASE,
)
VOLUME_SET_RE = re.compile(
    r"\b(?:volume|awaz|awaaz)\s+(?:set\s+|to\s+)?(\d{1,3})\s*%?",
    re.IGNORECASE,
)
SCREENSHOT_RE = re.compile(
    r"\b(?:screenshot|screen\s+shot|capture\s+screen|screenshot\s+lo|screenshot\s+le\s+lo)\b",
    re.IGNORECASE,
)
TIME_DATE_RE = re.compile(
    r"\b(?:what\s+time|current\s+time|kitne\s+baje|time\s+kya\s+hua|aaj\s+ki\s+date|today'?s\s+date)\b",
    re.IGNORECASE,
)
SYSTEM_STATUS_RE = re.compile(
    r"\b(?:battery|cpu\s+usage|ram\s+usage|system\s+status|memory\s+status)\b",
    re.IGNORECASE,
)
WINDOW_SNAP_RE = re.compile(
    r"\b(?:snap\s+(left|right)|minimize\s+window|maximize\s+window|show\s+desktop)\b",
    re.IGNORECASE,
)
TIER_3_RE = re.compile(
    r"\b(?:build\s+(?:a|an|me)|create\s+(?:a|an)\s+(?:website|app|project)|debug\s+the\s+codebase|refactor|organize\s+all\s+files|deep\s+research)\b",
    re.IGNORECASE,
)
TIER_2_RE = re.compile(
    r"\b(?:search\s+for|summarize|explain|fix\s+this|compare|what\s+is|who\s+is|how\s+to)\b",
    re.IGNORECASE,
)


class HyperSpeedRouter:
    """Sub-15ms zero-LLM deterministic router with prefix disambiguation & 3-tier classification."""

    def __init__(self, registry: Optional[AppRegistry] = None) -> None:
        self.registry = registry or AppRegistry()

    def route(self, text: str, *, is_partial: bool = False) -> RoutedIntent:
        cleaned = WAKE_PREFIX_RE.sub("", str(text or "").strip()).strip(" .,!?")
        if not cleaned:
            return RoutedIntent(tier=RouteTier.TIER_1, intent="noop", confidence=0.0, risk=RiskLevel.LOW, raw_text=text)

        # 1. HIGH-RISK GUARD (checked FIRST — always blocks early speculation!)
        if HIGH_RISK_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_3,
                intent="high_risk_action",
                target=cleaned,
                confidence=0.95 if not is_partial else 0.70,
                risk=RiskLevel.HIGH,
                raw_text=text,
            )

        # 2. Compound chain splitting ("VS Code kholo aur SARA folder open karo")
        parts = [p.strip() for p in COMPOUND_SPLIT_RE.split(cleaned) if p.strip()]
        if len(parts) > 1:
            subs = [self._route_single(p, is_partial=is_partial) for p in parts]
            max_risk = RiskLevel.LOW
            for s in subs:
                if s.risk == RiskLevel.HIGH:
                    max_risk = RiskLevel.HIGH
                    break
                if s.risk == RiskLevel.MEDIUM:
                    max_risk = RiskLevel.MEDIUM
            min_conf = min(s.confidence for s in subs)
            return RoutedIntent(
                tier=subs[0].tier,
                intent="compound_chain",
                target=" && ".join(f"{s.intent}:{s.target}" for s in subs),
                confidence=min_conf,
                risk=max_risk,
                is_compound=True,
                sub_clauses=subs,
                raw_text=text,
            )

        return self._route_single(cleaned, is_partial=is_partial)

    def _route_single(self, cleaned: str, *, is_partial: bool = False) -> RoutedIntent:
        m_set = VOLUME_SET_RE.search(cleaned)
        if m_set:
            lvl = max(0, min(100, int(m_set.group(1))))
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="volume_control",
                target="set",
                args={"level": lvl},
                confidence=0.95,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )
        if VOLUME_UP_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="volume_control",
                target="up",
                args={"delta": 10},
                confidence=0.94,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )
        if VOLUME_DOWN_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="volume_control",
                target="down",
                args={"delta": -10},
                confidence=0.94,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )
        if VOLUME_MUTE_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="volume_control",
                target="mute",
                confidence=0.93,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )

        if SCREENSHOT_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="screenshot",
                target="primary",
                confidence=0.95,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )

        if TIME_DATE_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="time_date",
                target="now",
                confidence=0.95,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )

        if SYSTEM_STATUS_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="system_status",
                target="telemetry",
                confidence=0.92,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )

        m_win = WINDOW_SNAP_RE.search(cleaned)
        if m_win:
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="window_manage",
                target=(m_win.group(1) or m_win.group(0)).lower(),
                confidence=0.92,
                risk=RiskLevel.LOW,
                raw_text=cleaned,
            )

        app_query = None
        m_en = OPEN_APP_EN_RE.match(cleaned)
        m_hi = OPEN_APP_HI_RE.match(cleaned)
        if m_en:
            app_query = m_en.group(1).strip()
        elif m_hi:
            app_query = m_hi.group(1).strip()

        if app_query:
            folder_path = self.registry.resolve_folder(app_query)
            if folder_path:
                return RoutedIntent(
                    tier=RouteTier.TIER_1,
                    intent="open_folder",
                    target=app_query.lower().replace(" folder", "").strip(),
                    args={"path": folder_path},
                    confidence=0.94,
                    risk=RiskLevel.LOW,
                    raw_text=cleaned,
                )
            canonical, exe, hwnd = self.registry.resolve_app(app_query)
            if canonical:
                return RoutedIntent(
                    tier=RouteTier.TIER_1,
                    intent="open_app",
                    target=canonical,
                    args={"exe": exe, "hwnd": hwnd},
                    confidence=0.95,
                    risk=RiskLevel.LOW,
                    raw_text=cleaned,
                )
            matches = self.registry.prefix_matches(app_query)
            if len(matches) == 1 and len(app_query) >= 3:
                c = matches[0]
                _, exe, hwnd = self.registry.resolve_app(c)
                return RoutedIntent(
                    tier=RouteTier.TIER_1,
                    intent="open_app",
                    target=c,
                    args={"exe": exe, "hwnd": hwnd},
                    confidence=0.78 if is_partial else 0.90,
                    risk=RiskLevel.LOW,
                    raw_text=cleaned,
                )
            if len(matches) > 1:
                return RoutedIntent(
                    tier=RouteTier.TIER_1,
                    intent="ambiguous_prefix",
                    target=app_query.lower(),
                    confidence=0.45,
                    risk=RiskLevel.LOW,
                    ambiguous_candidates=matches,
                    raw_text=cleaned,
                )

        m_close = CLOSE_APP_RE.match(cleaned)
        if m_close:
            tgt = (m_close.group(1) or m_close.group(2) or "").strip().lower()
            canonical, _, _ = self.registry.resolve_app(tgt)
            return RoutedIntent(
                tier=RouteTier.TIER_1,
                intent="close_app",
                target=canonical or tgt,
                confidence=0.88 if not is_partial else 0.65,
                risk=RiskLevel.MEDIUM,
                raw_text=cleaned,
            )

        if TIER_3_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_3,
                intent="autonomous_task",
                target=cleaned,
                confidence=0.85 if not is_partial else 0.65,
                risk=RiskLevel.MEDIUM,
                raw_text=cleaned,
            )

        if TIER_2_RE.search(cleaned):
            return RoutedIntent(
                tier=RouteTier.TIER_2,
                intent="smart_query",
                target=cleaned,
                confidence=0.82 if not is_partial else 0.60,
                risk=RiskLevel.MEDIUM,
                raw_text=cleaned,
            )

        return RoutedIntent(
            tier=RouteTier.TIER_2,
            intent="general_query",
            target=cleaned,
            confidence=0.55 if is_partial else 0.78,
            risk=RiskLevel.MEDIUM,
            raw_text=cleaned,
        )
