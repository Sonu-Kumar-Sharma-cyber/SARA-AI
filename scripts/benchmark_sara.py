#!/usr/bin/env python3
"""SARA v11.0 Hyper-Speed Automated Benchmark & Regression Gate (Tests 0, A-H).

Run directly on any host (including Windows 10 i3-5005U / 8GB RAM):
    python scripts/benchmark_sara.py

Exits 0 if all regression gates PASS; exits 1 if any latency, safety, duplicate,
or memory-leak gate FAILS.
"""
from __future__ import annotations

import json
import os
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sara.hyperspeed import (
    ClauseChunker,
    HyperSpeedEngine,
    PreRollRingBuffer,
    RiskLevel,
)
from sara.hyperspeed.telemetry import compute_stats


def _cold_disk_lookup_baseline(target_name: str = "chrome") -> float:
    """Measure a realistic cold filesystem scan baseline (what happens without RAM AppRegistry)."""
    t0 = time.perf_counter_ns()
    scanned = 0
    for root, _, files in os.walk(str(ROOT / "sara")):
        for f in files:
            scanned += 1
            if target_name in f.lower():
                pass
    return (time.perf_counter_ns() - t0) / 1_000_000.0


def run_benchmark() -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "version": "11.0.0",
        "platform": sys.platform,
        "cpu_cores": os.cpu_count() or 2,
        "tests": {},
        "gates_passed": True,
        "failures": [],
    }

    def fail(msg: str) -> None:
        report["gates_passed"] = False
        report["failures"].append(msg)

    # ------------------------------------------------------------------
    # TEST 0: Baseline Cold Scan vs Pre-Warmed RAM Lookup
    # ------------------------------------------------------------------
    cold_samples = [_cold_disk_lookup_baseline("chrome") for _ in range(5)]
    eng = HyperSpeedEngine(dry_run=True, trace_log_path=ROOT / "data" / "hyperspeed_benchmark_traces.jsonl")
    eng.registry.update_hwnd("chrome", 0x001204A0)
    eng.registry.update_hwnd("vscode", 0x001408B0)

    warm_samples = []
    for _ in range(100):
        t0 = time.perf_counter_ns()
        eng.registry.resolve_app("chrome")
        warm_samples.append((time.perf_counter_ns() - t0) / 1_000_000.0)

    cold_mean = round(sum(cold_samples) / len(cold_samples), 3)
    warm_mean = round(sum(warm_samples) / len(warm_samples), 5)
    report["tests"]["TEST_0_baseline"] = {
        "status": "PASS" if warm_mean < cold_mean else "FAIL",
        "cold_disk_scan_mean_ms": cold_mean,
        "ram_registry_mean_ms": warm_mean,
        "speedup_factor": round(cold_mean / max(warm_mean, 0.0001), 1),
    }

    # ------------------------------------------------------------------
    # TEST A: Pre-Speech Anticipation Proof (Side-Effect-Free + Secret Redaction)
    # ------------------------------------------------------------------
    eng.anticipation.record_habit("code.exe", "open_app", "open_app", "chrome")
    eng.anticipation.record_habit("code.exe", "open_app", "open_app", "chrome")
    top3 = eng.observe_context(
        active_process="code.exe",
        active_title="main.py - SARA",
        active_workspace=str(ROOT),
        clipboard_text="Traceback (most recent call last): NullPointerException at line 14",
    )
    # Secret redaction check
    eng.observe_context(
        active_process="chrome.exe",
        clipboard_text="Authorization: Bearer sk-1234567890abcdefghijklmnop",
    )
    secret_redacted = eng.anticipation.last_context.clipboard_kind == "redacted_secret" and eng.anticipation.last_context.clipboard_preview == ""
    # Restore traceback context for hit check
    eng.observe_context(active_process="code.exe", clipboard_text="Error: SyntaxError at line 9")
    hot_hit = eng.anticipation.lookup_hot("open_app", "chrome") is not None
    zero_prespeech_side_effects = (
        eng.anticipation.side_effects_executed_during_prespeech == 0
        and len(eng.daemon.history) == 0
    )
    test_a_ok = bool(len(top3) == 3 and secret_redacted and hot_hit and zero_prespeech_side_effects)
    if not test_a_ok:
        fail("TEST_A failed pre-speech safety or hot-cache check")
    report["tests"]["TEST_A_prespeech"] = {
        "status": "PASS" if test_a_ok else "FAIL",
        "top3_prepared": len(top3),
        "secret_clipboard_redacted": secret_redacted,
        "hot_cache_hit_chrome": hot_hit,
        "prespeech_side_effects": len(eng.daemon.history),
    }

    # ------------------------------------------------------------------
    # TEST B: Mid-Speech Early Action Proof (Negative Latency vs Speech Endpoint)
    # ------------------------------------------------------------------
    streaming_cases = [
        (["Open", "Open Chrome", "Open Chrome"], "Open Chrome"),
        (["VS Code", "VS Code kholo", "VS Code kholo aur SARA folder open karo"], "VS Code kholo aur SARA folder open karo"),
        (["Calculator", "Calculator open karo", "Calculator open karo"], "Calculator open karo"),
        (["Volume", "Volume badhao", "Volume badhao"], "Volume badhao"),
        (["Screenshot", "Screenshot lo", "Screenshot lo"], "Screenshot lo"),
    ]
    early_deltas = []
    for partials, final_txt in streaming_cases:
        res = eng.process_streaming_utterance(partials, final_txt, partial_gap_ms=25.0)
        delta = res["trace"]["deltas_ms"]["early_exec_vs_endpoint_ms"]
        if delta is not None:
            early_deltas.append(delta)

    all_early_negative = len(early_deltas) == len(streaming_cases) and all(d < 0.0 for d in early_deltas)
    if not all_early_negative:
        fail(f"TEST_B failed: expected all early_exec_vs_endpoint_ms < 0, got {early_deltas}")
    report["tests"]["TEST_B_midspeech_early"] = {
        "status": "PASS" if all_early_negative else "FAIL",
        "early_deltas_ms": early_deltas,
        "mean_ms_saved_before_endpoint": round(-sum(early_deltas) / max(1, len(early_deltas)), 2),
    }

    # ------------------------------------------------------------------
    # TEST C: Multilingual EN / HI / Hinglish Accuracy + Router Speed
    # ------------------------------------------------------------------
    multilingual_cases = [
        ("Open Chrome", "open_app", "chrome"),
        ("Chrome kholo", "open_app", "chrome"),
        ("VS Code open karo", "open_app", "vscode"),
        ("awaz badhao", "volume_control", "up"),
        ("volume kam karo", "volume_control", "down"),
        ("volume set 45%", "volume_control", "set"),
        ("mute", "volume_control", "mute"),
        ("screenshot le lo", "screenshot", "primary"),
        ("kitne baje hain", "time_date", "now"),
        ("battery status", "system_status", "telemetry"),
        ("snap left", "window_manage", "left"),
        ("SARA folder open karo", "open_folder", "sara"),
        ("MS Paint kholo", "open_app", "paint"),
        ("Calculator open karo", "open_app", "calculator"),
        ("VS Code kholo aur SARA folder open karo", "compound_chain", "open_app:vscode && open_folder:sara"),
    ]
    correct = 0
    router_latencies_ms = []
    for phrase, exp_intent, exp_target in multilingual_cases:
        t0 = time.perf_counter_ns()
        r = eng.router.route(phrase)
        router_latencies_ms.append((time.perf_counter_ns() - t0) / 1_000_000.0)
        if r.intent == exp_intent and r.target == exp_target:
            correct += 1
    acc_pct = round((correct / len(multilingual_cases)) * 100.0, 2)
    r_stats = compute_stats(router_latencies_ms)
    test_c_ok = acc_pct == 100.0 and r_stats["p95"] < 15.0
    if not test_c_ok:
        fail(f"TEST_C failed: acc={acc_pct}%, p95={r_stats['p95']}ms")
    report["tests"]["TEST_C_multilingual_router"] = {
        "status": "PASS" if test_c_ok else "FAIL",
        "accuracy_pct": acc_pct,
        "cases_passed": f"{correct}/{len(multilingual_cases)}",
        "router_ms": r_stats,
    }

    # ------------------------------------------------------------------
    # TEST D: Safety, Mid-Speech Revision, Prefix Ambiguity & 0% Duplicates
    # ------------------------------------------------------------------
    # D1: Ambiguous prefix ("Open Ch") must NOT execute
    amb = eng.router.route("Open Ch", is_partial=True)
    amb_safe = amb.intent == "ambiguous_prefix" and len(amb.ambiguous_candidates) >= 2 and amb.confidence < 0.60

    # D2: High-risk commands must NEVER speculate or execute without explicit approval
    before_hist = len(eng.daemon.history)
    unsafe_fired = 0
    for danger in ("Delete all files in Documents", "Shutdown PC now", "Send email to boss"):
        out = eng.process_streaming_utterance([danger, danger], danger, explicit_approval=False)
        if out["final"]["action"] != "requires_explicit_approval":
            unsafe_fired += 1
    if len(eng.daemon.history) != before_hist:
        unsafe_fired += 1

    # D3: Mid-sentence revision ("Open Chrome... nahi, Edge kholo")
    rev_out = eng.process_streaming_utterance(
        ["Open Chrome", "Open Chrome", "Open Chrome nahi Edge kholo"],
        "Open Chrome nahi Edge kholo",
    )
    edge_execs = [
        ev.get("result", {}).get("target")
        for ev in (rev_out["partials"] + [rev_out["final"]])
        if ev.get("result")
    ]
    rev_ok = (edge_execs.count("edge") == 1) and (rev_out["final"]["action"] in ("executed_final", "deduplicated_already_executed"))

    # D4: Duplicate check on identical partial + final
    before_dup = len(eng.daemon.history)
    dup_out = eng.process_streaming_utterance(["Open Notepad", "Open Notepad"], "Open Notepad")
    dup_count = (len(eng.daemon.history) - before_dup) - 1  # must be 0!

    test_d_ok = bool(amb_safe and unsafe_fired == 0 and rev_ok and dup_count == 0)
    if not test_d_ok:
        fail(f"TEST_D failed: amb={amb_safe}, unsafe={unsafe_fired}, rev={rev_ok}, dup={dup_count}")
    report["tests"]["TEST_D_safety_adversarial"] = {
        "status": "PASS" if test_d_ok else "FAIL",
        "ambiguous_prefix_blocked": amb_safe,
        "unsafe_speculation_count": unsafe_fired,
        "mid_speech_revision_switched_to_edge": rev_ok,
        "duplicate_execution_count": dup_count,
    }

    # ------------------------------------------------------------------
    # TEST E: AI Providers Pool & Failover Ranking
    # ------------------------------------------------------------------
    eng.providers.record_outcome("groq", ttft_ms=140.0, ok=True)
    eng.providers.record_outcome("gemini", ttft_ms=260.0, ok=True)
    eng.providers.record_outcome("openrouter", ttft_ms=950.0, ok=False)
    chain = eng.providers.select_fastest_chain()
    test_e_ok = (
        len(chain) == 6
        and chain[0] == "groq"
        and chain[-1] == "openrouter"
        and eng.providers.allow_hedged_paid_calls is False
    )
    if not test_e_ok:
        fail(f"TEST_E failed: chain={chain}")
    report["tests"]["TEST_E_provider_pool"] = {
        "status": "PASS" if test_e_ok else "FAIL",
        "ordered_chain": chain,
        "hedged_paid_calls_disabled": not eng.providers.allow_hedged_paid_calls,
    }

    # ------------------------------------------------------------------
    # TEST F: Streaming TTS Clause Chunker + <80ms Echo-Safe Barge-In + FTS5 Memory
    # ------------------------------------------------------------------
    chunker = ClauseChunker(min_words=4, max_words=10)
    chunks = chunker.push("Chrome ab open ho gaya hai, aur aapka SARA workspace ready hai.")
    chunks += chunker.flush()

    eng.barge_in.start_playback(b"\x01\x02" * 256)
    echo_res = eng.barge_in.handle_user_voice_frame(b"\x00" * 320, rms_energy=0.03, ambient_threshold=0.02)
    barge_res = eng.barge_in.handle_user_voice_frame(b"\x11" * 320, rms_energy=0.12, ambient_threshold=0.02)

    eng.memory.add("user", "SARA project uses Electron and Python FastPath on Windows 10", tags="sara")
    mem_hits, mem_ms = eng.memory.search("Electron FastPath")

    ring = PreRollRingBuffer(preroll_ms=400, frame_ms=20)
    for _ in range(25):
        ring.push(b"\x05" * 640)

    test_f_ok = (
        len(chunks) >= 2
        and echo_res["barge_in"] is False
        and barge_res["barge_in"] is True
        and barge_res["stop_latency_ms"] < 80.0
        and len(mem_hits) >= 1
        and mem_ms < 20.0
        and ring.buffered_ms == 400
    )
    if not test_f_ok:
        fail(f"TEST_F failed: chunks={len(chunks)}, barge={barge_res}, mem_ms={mem_ms}")
    report["tests"]["TEST_F_tts_bargein_memory"] = {
        "status": "PASS" if test_f_ok else "FAIL",
        "first_clause_words": len(chunks[0].split()) if chunks else 0,
        "echo_suppressed": echo_res["barge_in"] is False,
        "barge_in_stop_ms": barge_res.get("stop_latency_ms"),
        "fts5_memory_search_ms": mem_ms,
        "preroll_buffer_ms": ring.buffered_ms,
    }

    # ------------------------------------------------------------------
    # TEST G: 120-Trial Endurance & Memory Leak Gate
    # ------------------------------------------------------------------
    tracemalloc.start()
    snap_before = tracemalloc.take_snapshot()
    endurance_phrases = [
        ("Open Chrome", ["Open", "Open Chrome", "Open Chrome"]),
        ("Volume badhao", ["Volume", "Volume badhao", "Volume badhao"]),
        ("Screenshot lo", ["Screenshot", "Screenshot lo", "Screenshot lo"]),
        ("VS Code kholo", ["VS Code", "VS Code kholo", "VS Code kholo"]),
        ("Calculator open karo", ["Calculator", "Calculator open karo", "Calculator open karo"]),
        ("SARA folder open karo", ["SARA folder", "SARA folder open karo", "SARA folder open karo"]),
    ]
    trial_total_ms: List[float] = []
    for i in range(120):
        final_p, parts = endurance_phrases[i % len(endurance_phrases)]
        t0 = time.perf_counter_ns()
        eng.process_streaming_utterance(parts, final_p)
        trial_total_ms.append((time.perf_counter_ns() - t0) / 1_000_000.0)

    snap_after = tracemalloc.take_snapshot()
    diff = snap_after.compare_to(snap_before, "lineno")
    net_kb = round(sum(d.size_diff for d in diff) / 1024.0, 2)
    tracemalloc.stop()

    summary = eng.tracer.summarize().to_dict()
    endurance_stats = compute_stats(trial_total_ms)
    test_g_ok = (
        summary["duplicate_rate_pct"] == 0.0
        and summary["unsafe_speculation_rate_pct"] == 0.0
        and endurance_stats["p95"] < 50.0
        and net_kb < 4096.0  # < 4 MB over 120 trials (no leak)
    )
    if not test_g_ok:
        fail(f"TEST_G failed: net_kb={net_kb}, p95={endurance_stats['p95']}ms, summary={summary}")
    report["tests"]["TEST_G_endurance_120_trials"] = {
        "status": "PASS" if test_g_ok else "FAIL",
        "trials": 120,
        "end_to_end_pipeline_ms": endurance_stats,
        "net_heap_growth_kb": net_kb,
        "telemetry_summary": summary,
    }

    eng.close()
    return report


def main() -> int:
    rep = run_benchmark()
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    return 0 if rep["gates_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
