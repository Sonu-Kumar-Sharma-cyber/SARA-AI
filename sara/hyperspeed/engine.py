"""Unified SARA v11.0 HyperSpeedEngine orchestrating Layers 0 through 5."""
from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .anticipation import AnticipationEngine, AppRegistry
from .router import HyperSpeedRouter
from .speculator import SpeculativeExecutor
from .streaming_tts_bargein import (
    BargeInAudioController,
    ClauseChunker,
    HotMemoryFTS5,
    ProviderConnectionPool,
)
from .streaming_voice import AdaptiveEndpointer, HardwareAutoTuner, PreRollRingBuffer
from .telemetry import LatencyTracer, UtteranceTrace
from .windows_daemon import WindowsActionDaemon


class HyperSpeedEngine:
    """Single unified entry point for SARA v11.0 Hyper-Speed & Predictive Zero-Latency Engine."""

    def __init__(
        self,
        *,
        dry_run: bool = False,
        trace_log_path: Optional[Path] = None,
        db_path: str = ":memory:",
    ) -> None:
        self.hardware = HardwareAutoTuner.detect()
        self.registry = AppRegistry()
        self.anticipation = AnticipationEngine(db_path=db_path, registry=self.registry)
        self.router = HyperSpeedRouter(registry=self.registry)
        self.daemon = WindowsActionDaemon(registry=self.registry, dry_run=dry_run)
        self.tracer = LatencyTracer(log_path=trace_log_path)
        self.speculator = SpeculativeExecutor(
            router=self.router,
            anticipation=self.anticipation,
            action_executor=self.daemon.execute,
        )
        self.ring_buffer = PreRollRingBuffer(preroll_ms=400)
        self.endpointer = AdaptiveEndpointer()
        self.barge_in = BargeInAudioController()
        self.memory = HotMemoryFTS5(db_path=db_path)
        self.providers = ProviderConnectionPool()
        self.providers.warm_sockets_passive()

    def observe_context(
        self,
        *,
        active_process: str = "",
        active_title: str = "",
        active_workspace: str = "",
        clipboard_text: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        items = self.anticipation.observe_context(
            active_process=active_process,
            active_title=active_title,
            active_workspace=active_workspace,
            clipboard_text=clipboard_text,
        )
        return [it.to_dict() for it in items]

    def process_streaming_utterance(
        self,
        partials: List[str],
        final_text: str,
        *,
        utterance_id: Optional[str] = None,
        explicit_approval: bool = False,
        partial_gap_ms: float = 0.0,
    ) -> Dict[str, Any]:
        """Run a full streaming utterance through Layers 0-4 and record nanosecond telemetry."""
        uid = utterance_id or f"utt_{uuid.uuid4().hex[:10]}"
        trace = self.tracer.start(uid, transcript=final_text)
        self.speculator.start_utterance(uid, trace)

        partial_events = []
        for p in partials:
            ev = self.speculator.on_partial(uid, p)
            partial_events.append(ev)
            if partial_gap_ms > 0:
                time.sleep(partial_gap_ms / 1000.0)

        final_ev = self.speculator.on_final(uid, final_text, explicit_approval=explicit_approval)
        self.tracer.record(trace)
        return {
            "ok": True,
            "utterance_id": uid,
            "partials": partial_events,
            "final": final_ev,
            "trace": trace.to_dict(),
        }

    def status(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "version": "11.0.0",
            "hardware_profile": self.hardware.to_dict(),
            "daemon_prewarmed": self.daemon.prewarmed,
            "hud_suggestions": self.anticipation.hud_suggestions(2),
            "providers": self.providers.status(),
            "telemetry": self.tracer.summarize().to_dict(),
        }

    def close(self) -> None:
        self.anticipation.close()
        self.memory.close()
