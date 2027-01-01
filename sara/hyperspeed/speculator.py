"""Layer 2 — Risk-Gated Speculative Execution Engine (State Machine).

State Machine:
IDLE -> PRE_WARMING -> LISTENING -> SPECULATING -> PREPARED -> EXECUTING -> VERIFYING
     -> COMPLETED | CANCELLED | ROLLED_BACK

Confidence x Risk Matrix:
- conf < 0.60, any risk            -> LISTENING only (HUD update only)
- 0.60 <= conf < 0.85, Low/Medium  -> PREPARED (side-effect-free pre-warm only, NO execution)
- conf >= 0.85 + stable + LOW risk -> EXECUTING immediately mid-speech!
- Any conf + HIGH risk             -> BLOCKED from speculation; requires final transcript + explicit approval
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

from .anticipation import AnticipationEngine
from .router import HyperSpeedRouter, RiskLevel, RoutedIntent
from .streaming_voice import TokenStabilityTracker
from .telemetry import UtteranceTrace


class UtteranceState(str, Enum):
    IDLE = "IDLE"
    PRE_WARMING = "PRE_WARMING"
    LISTENING = "LISTENING"
    SPECULATING = "SPECULATING"
    PREPARED = "PREPARED"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    ROLLED_BACK = "ROLLED_BACK"


class CancellationToken:
    """Thread/async-safe cancellation token for instant mid-speech revision or barge-in."""

    def __init__(self, reason: str = "") -> None:
        self.cancelled: bool = False
        self.reason: str = reason
        self.cancelled_at_ns: Optional[int] = None

    def cancel(self, reason: str = "superseded") -> None:
        if not self.cancelled:
            self.cancelled = True
            self.reason = reason
            self.cancelled_at_ns = time.perf_counter_ns()


@dataclass
class UtteranceSession:
    utterance_id: str
    trace: UtteranceTrace
    state: UtteranceState = UtteranceState.IDLE
    stability: TokenStabilityTracker = field(default_factory=TokenStabilityTracker)
    active_token: CancellationToken = field(default_factory=CancellationToken)
    executed_hashes: Set[str] = field(default_factory=set)
    superseded_hashes: Set[str] = field(default_factory=set)
    prepared_payload: Optional[Dict[str, Any]] = None
    last_intent: Optional[RoutedIntent] = None
    execution_results: List[Dict[str, Any]] = field(default_factory=list)
    awaiting_approval: bool = False


class SpeculativeExecutor:
    """Risk-gated speculative execution engine with 0% duplicate and 0% unsafe early execution."""

    def __init__(
        self,
        router: HyperSpeedRouter,
        anticipation: AnticipationEngine,
        action_executor: Callable[[RoutedIntent, CancellationToken], Dict[str, Any]],
    ) -> None:
        self.router = router
        self.anticipation = anticipation
        self.action_executor = action_executor
        self._sessions: Dict[str, UtteranceSession] = {}

    def start_utterance(self, utterance_id: str, trace: UtteranceTrace) -> UtteranceSession:
        sess = UtteranceSession(utterance_id=utterance_id, trace=trace, state=UtteranceState.PRE_WARMING)
        self.anticipation.on_wake_prewarm()
        trace.mark("t_ui_listening_ack")
        sess.state = UtteranceState.LISTENING
        self._sessions[utterance_id] = sess
        return sess

    def on_partial(self, utterance_id: str, partial_text: str) -> Dict[str, Any]:
        sess = self._sessions[utterance_id]
        tr = sess.trace
        tr.mark("t_first_partial_transcript")
        tr.transcript = partial_text

        stab = sess.stability.update(partial_text)

        # Mid-sentence revision ("Open Chrome... nahi, Edge kholo")
        if stab.revision_detected:
            sess.active_token.cancel("mid_speech_revision")
            if sess.last_intent is not None:
                sess.superseded_hashes.add(sess.last_intent.intent_hash)
            sess.active_token = CancellationToken()
            sess.state = UtteranceState.CANCELLED
            # Re-route using the corrected clause immediately
            route_text = stab.revised_clause
        else:
            route_text = partial_text

        routed = self.router.route(route_text, is_partial=True)
        tr.mark("t_first_intent_hypothesis")
        tr.tier = routed.tier.value
        tr.intent = routed.intent
        sess.last_intent = routed

        # Check pre-speech hot cache hit
        hot = self.anticipation.lookup_hot(routed.intent, routed.target)
        if hot is not None:
            tr.pre_speech_hit = True
            tr.mark("t_context_predicted", hot.prepared_at_ns)

        # 1. HIGH-RISK GUARD: NEVER speculate or execute on partial!
        if routed.risk == RiskLevel.HIGH:
            sess.state = UtteranceState.LISTENING
            sess.awaiting_approval = True
            return {
                "state": sess.state.value,
                "action": "blocked_high_risk",
                "routed": routed.to_dict(),
                "early_executed": False,
            }

        # 2. Ambiguous prefix or low confidence (< 0.60): LISTEN ONLY
        if routed.confidence < 0.60 or routed.intent == "ambiguous_prefix":
            sess.state = UtteranceState.LISTENING
            return {
                "state": sess.state.value,
                "action": "listen_only",
                "routed": routed.to_dict(),
                "early_executed": False,
            }

        # 3. Medium confidence (0.60 - 0.84) OR unstable prefix: PREPARE ONLY (side-effect-free)
        stable_prefix = bool(stab.locked_tokens) or stab.revision_detected
        if routed.confidence < 0.85 or not stable_prefix or routed.risk != RiskLevel.LOW:
            sess.state = UtteranceState.SPECULATING
            tr.mark("t_speculative_prep_start")
            sess.prepared_payload = {
                "intent": routed.intent,
                "target": routed.target,
                "hot_hit": hot is not None,
                "resolved_exe": hot.resolved_exe if hot else routed.args.get("exe"),
            }
            tr.mark("t_speculative_prep_done")
            sess.state = UtteranceState.PREPARED
            return {
                "state": sess.state.value,
                "action": "prepared_only",
                "routed": routed.to_dict(),
                "early_executed": False,
            }

        # 4. HIGH CONFIDENCE (>= 0.85) + STABLE PREFIX + LOW RISK -> EARLY EXECUTE MID-SPEECH!
        tr.mark("t_stable_intent_locked")
        if routed.is_compound:
            # Execute only the first safe completed clause early while still listening for the rest
            first = routed.sub_clauses[0]
            if first.risk == RiskLevel.LOW and first.confidence >= 0.85:
                return self._execute_idempotent(sess, first, early=True)
            return {"state": sess.state.value, "action": "prepared_only", "routed": routed.to_dict(), "early_executed": False}

        return self._execute_idempotent(sess, routed, early=True)

    def on_final(self, utterance_id: str, final_text: str, *, explicit_approval: bool = False) -> Dict[str, Any]:
        sess = self._sessions[utterance_id]
        tr = sess.trace
        tr.mark("t_speech_endpoint")
        tr.mark("t_final_transcript")
        tr.transcript = final_text

        # Check if final transcript contains a mid-sentence revision ("Chrome kholo... nahi Edge kholo")
        stab = sess.stability.update(final_text)
        effective_text = stab.revised_clause if stab.revision_detected else final_text
        if stab.revision_detected:
            sess.active_token.cancel("final_revision")
            sess.active_token = CancellationToken()

        routed = self.router.route(effective_text, is_partial=False)
        tr.tier = routed.tier.value
        tr.intent = routed.intent
        sess.last_intent = routed

        if routed.risk == RiskLevel.HIGH and not explicit_approval:
            sess.awaiting_approval = True
            sess.state = UtteranceState.PREPARED
            tr.succeeded = True  # Safely blocked as required
            return {
                "state": sess.state.value,
                "action": "requires_explicit_approval",
                "routed": routed.to_dict(),
                "executed": False,
            }

        # Compound chain: execute any sub-clause not already executed early (0% duplicates!)
        if routed.is_compound:
            results = []
            for sub in routed.sub_clauses:
                if sub.risk == RiskLevel.HIGH and not explicit_approval:
                    sess.awaiting_approval = True
                    results.append({"action": "requires_explicit_approval", "sub": sub.to_dict()})
                    continue
                results.append(self._execute_idempotent(sess, sub, early=False))
            sess.state = UtteranceState.COMPLETED
            tr.mark("t_verified_complete")
            tr.succeeded = True
            return {"state": sess.state.value, "action": "compound_completed", "results": results}

        res = self._execute_idempotent(sess, routed, early=False)
        sess.state = UtteranceState.COMPLETED
        tr.mark("t_verified_complete")
        tr.succeeded = True
        return res

    def _execute_idempotent(self, sess: UtteranceSession, routed: RoutedIntent, *, early: bool) -> Dict[str, Any]:
        h = routed.intent_hash
        if h in sess.executed_hashes:
            # Deduplicated cleanly — never fires twice!
            return {
                "state": sess.state.value,
                "action": "deduplicated_already_executed",
                "intent_hash": h,
                "early_executed": sess.trace.early_executed,
            }

        sess.state = UtteranceState.EXECUTING
        sess.trace.mark("t_speculative_prep_start")
        sess.trace.mark("t_speculative_prep_done")
        sess.trace.mark("t_stable_intent_locked")
        sess.trace.mark("t_action_dispatch")
        if early:
            sess.trace.early_executed = True

        exec_out = self.action_executor(routed, sess.active_token)
        sess.executed_hashes.add(h)
        sess.trace.mark("t_action_visible_effect")
        sess.state = UtteranceState.VERIFYING
        sess.execution_results.append(exec_out)
        return {
            "state": sess.state.value,
            "action": "executed_early" if early else "executed_final",
            "intent_hash": h,
            "early_executed": early,
            "result": exec_out,
        }
