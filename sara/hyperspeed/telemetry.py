"""High-resolution nanosecond latency instrumentation & JSONL trace logger for SARA v11.0."""
from __future__ import annotations

import json
import math
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


TIMESTAMP_FIELDS = (
    "t_context_predicted",
    "t_wake_detected",
    "t_ui_listening_ack",
    "t_first_partial_transcript",
    "t_first_intent_hypothesis",
    "t_stable_intent_locked",
    "t_speculative_prep_start",
    "t_speculative_prep_done",
    "t_action_dispatch",
    "t_speech_endpoint",
    "t_final_transcript",
    "t_action_visible_effect",
    "t_llm_first_token",
    "t_tts_first_audio_byte",
    "t_tts_first_audible_play",
    "t_verified_complete",
)


@dataclass
class UtteranceTrace:
    utterance_id: str
    transcript: str = ""
    tier: str = "TIER_1"
    intent: str = ""
    pre_speech_hit: bool = False
    early_executed: bool = False
    duplicate_detected: bool = False
    unsafe_speculation: bool = False
    cancelled: bool = False
    succeeded: bool = False
    timestamps_ns: Dict[str, int] = field(default_factory=dict)
    meta: Dict[str, Any] = field(default_factory=dict)

    def mark(self, name: str, ts_ns: Optional[int] = None) -> int:
        now = time.perf_counter_ns() if ts_ns is None else int(ts_ns)
        if name not in self.timestamps_ns:
            self.timestamps_ns[name] = now
        return now

    def set_mark(self, name: str, ts_ns: Optional[int] = None) -> int:
        now = time.perf_counter_ns() if ts_ns is None else int(ts_ns)
        self.timestamps_ns[name] = now
        return now

    def delta_ms(self, start_key: str, end_key: str) -> Optional[float]:
        a = self.timestamps_ns.get(start_key)
        b = self.timestamps_ns.get(end_key)
        if a is None or b is None:
            return None
        return round((b - a) / 1_000_000.0, 4)

    def early_execution_delta_ms(self) -> Optional[float]:
        """t_action_dispatch - t_speech_endpoint in ms. Negative = fired BEFORE speech ended!"""
        return self.delta_ms("t_speech_endpoint", "t_action_dispatch")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "utterance_id": self.utterance_id,
            "transcript": self.transcript,
            "tier": self.tier,
            "intent": self.intent,
            "pre_speech_hit": self.pre_speech_hit,
            "early_executed": self.early_executed,
            "duplicate_detected": self.duplicate_detected,
            "unsafe_speculation": self.unsafe_speculation,
            "cancelled": self.cancelled,
            "succeeded": self.succeeded,
            "timestamps_ns": dict(self.timestamps_ns),
            "deltas_ms": {
                "ui_ack_ms": self.delta_ms("t_wake_detected", "t_ui_listening_ack"),
                "router_ms": self.delta_ms("t_first_partial_transcript", "t_first_intent_hypothesis"),
                "prep_ms": self.delta_ms("t_speculative_prep_start", "t_speculative_prep_done"),
                "dispatch_after_lock_ms": self.delta_ms("t_stable_intent_locked", "t_action_dispatch"),
                "early_exec_vs_endpoint_ms": self.early_execution_delta_ms(),
                "visible_after_dispatch_ms": self.delta_ms("t_action_dispatch", "t_action_visible_effect"),
                "llm_ttft_ms": self.delta_ms("t_final_transcript", "t_llm_first_token"),
                "tts_first_audio_ms": self.delta_ms("t_llm_first_token", "t_tts_first_audible_play"),
            },
            "meta": self.meta,
        }


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(s[int(k)], 4)
    return round(s[f] * (c - k) + s[c] * (k - f), 4)


def compute_stats(values: List[float]) -> Dict[str, float]:
    if not values:
        return {"count": 0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "mean": 0.0, "max": 0.0, "min": 0.0}
    return {
        "count": len(values),
        "p50": _percentile(values, 50),
        "p95": _percentile(values, 95),
        "p99": _percentile(values, 99),
        "mean": round(statistics.fmean(values), 4),
        "max": round(max(values), 4),
        "min": round(min(values), 4),
    }


@dataclass
class TelemetrySummary:
    total_utterances: int
    success_rate_pct: float
    pre_speech_hit_rate_pct: float
    early_execution_rate_pct: float
    duplicate_rate_pct: float
    unsafe_speculation_rate_pct: float
    metrics_ms: Dict[str, Dict[str, float]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_utterances": self.total_utterances,
            "success_rate_pct": self.success_rate_pct,
            "pre_speech_hit_rate_pct": self.pre_speech_hit_rate_pct,
            "early_execution_rate_pct": self.early_execution_rate_pct,
            "duplicate_rate_pct": self.duplicate_rate_pct,
            "unsafe_speculation_rate_pct": self.unsafe_speculation_rate_pct,
            "metrics_ms": self.metrics_ms,
        }


class LatencyTracer:
    """Stores recent utterance traces in RAM and appends structured JSONL trace logs."""

    def __init__(self, log_path: Optional[Path] = None, max_in_memory: int = 500) -> None:
        self.log_path = Path(log_path) if log_path else None
        self.max_in_memory = max(50, int(max_in_memory))
        self._traces: List[UtteranceTrace] = []
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def start(self, utterance_id: str, transcript: str = "") -> UtteranceTrace:
        tr = UtteranceTrace(utterance_id=utterance_id, transcript=transcript)
        tr.mark("t_wake_detected")
        return tr

    def record(self, trace: UtteranceTrace) -> None:
        self._traces.append(trace)
        if len(self._traces) > self.max_in_memory:
            self._traces = self._traces[-self.max_in_memory :]
        if self.log_path is not None:
            try:
                with self.log_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(trace.to_dict(), ensure_ascii=False) + "\n")
            except OSError:
                pass

    def recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [t.to_dict() for t in self._traces[-max(1, int(limit)) :]]

    def summarize(self) -> TelemetrySummary:
        n = len(self._traces)
        if n == 0:
            return TelemetrySummary(0, 0.0, 0.0, 0.0, 0.0, 0.0, {})
        buckets: Dict[str, List[float]] = {
            "ui_ack_ms": [],
            "router_ms": [],
            "prep_ms": [],
            "dispatch_after_lock_ms": [],
            "early_exec_vs_endpoint_ms": [],
            "visible_after_dispatch_ms": [],
            "llm_ttft_ms": [],
            "tts_first_audio_ms": [],
        }
        succ = hits = early = dup = unsafe = 0
        for tr in self._traces:
            if tr.succeeded:
                succ += 1
            if tr.pre_speech_hit:
                hits += 1
            if tr.early_executed:
                early += 1
            if tr.duplicate_detected:
                dup += 1
            if tr.unsafe_speculation:
                unsafe += 1
            d = tr.to_dict()["deltas_ms"]
            for k, val in d.items():
                if val is not None:
                    buckets[k].append(float(val))
        return TelemetrySummary(
            total_utterances=n,
            success_rate_pct=round((succ / n) * 100.0, 2),
            pre_speech_hit_rate_pct=round((hits / n) * 100.0, 2),
            early_execution_rate_pct=round((early / n) * 100.0, 2),
            duplicate_rate_pct=round((dup / n) * 100.0, 2),
            unsafe_speculation_rate_pct=round((unsafe / n) * 100.0, 2),
            metrics_ms={k: compute_stats(v) for k, v in buckets.items()},
        )
