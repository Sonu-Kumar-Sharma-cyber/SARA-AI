"""SARA v9.0 OpenUltron Integration — Comprehensive Automated Test Suite.

Covers:
- Unified Multi-Provider Router & Failover (400/401/403/404/429/5xx/timeout/network/stream/omniroute)
- Zero blind retries on invalid API keys + context-preserving failover
- OWASP LLM02 SecretRedactor & ErrorCenter
- Graceful non-crashing OllamaManager (offline, missing qwen3.5:2b, ready)
- SARA Pilot Safety Guard (OpenUltron #491 Ctrl+A/Backspace/Delete/Alt+F4/Win+L + outbound Enter + shell guard + cancel)
- Dynamic Contextual ResearchEngine (biography, hardware_gpu, comparison, programming, etc.)
- All 10 mandatory square-bracket & raw UI artifact regression cases
- Live `main.py bridge --dry-run` round-trip for v9 actions
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from sara.diagnostics.error_center import ErrorCenter, redact_secrets
from sara.intelligence.ollama_manager import OllamaManager
from sara.intelligence.provider_router import (
    ErrorClass,
    ProviderAdapter,
    ProviderCallError,
    ProviderConfig,
    ProviderRouter,
    classify_provider_error,
)
from sara.pilot.safety_pilot import PilotAction, SafetyPilot, is_risky_key_combo, normalize_key_combo
from sara.research.research_engine import ResearchEngine, classify_research_topic
from sara.ui_text.sanitizer import sanitize_stream_chunk, sanitize_text


class TestProviderRouterAndFailover(unittest.TestCase):
    def test_error_classification_matrix(self) -> None:
        self.assertEqual(classify_provider_error(status_code=400), ErrorClass.BAD_REQUEST)
        self.assertEqual(classify_provider_error(status_code=401), ErrorClass.AUTH_INVALID)
        self.assertEqual(classify_provider_error(status_code=403), ErrorClass.PERMISSION_DENIED)
        self.assertEqual(classify_provider_error(status_code=404), ErrorClass.MODEL_NOT_FOUND)
        self.assertEqual(classify_provider_error(status_code=429), ErrorClass.RATE_LIMITED)
        self.assertEqual(classify_provider_error(status_code=503), ErrorClass.SERVER_ERROR)
        self.assertEqual(classify_provider_error(exc=TimeoutError("timed out")), ErrorClass.TIMEOUT)
        self.assertEqual(classify_provider_error(message="Connection refused network unreachable"), ErrorClass.NETWORK_ERROR)
        self.assertEqual(classify_provider_error(message="SSE stream interrupted mid-chunk"), ErrorClass.STREAM_INTERRUPTED)

    def test_no_blind_retry_on_invalid_key_and_preserves_context(self) -> None:
        call_counts = {"gemini": 0, "openrouter": 0}
        seen_messages = []

        def fail_401(cfg, messages, _kw):
            call_counts[cfg.name] += 1
            raise ProviderCallError("Invalid API key AIzaSySecretKey1234567890123456789012345", status_code=401, provider=cfg.name)

        def succeed(cfg, messages, _kw):
            call_counts[cfg.name] += 1
            seen_messages.append(messages)
            return "Hello from OpenRouter fallback!"

        cfgs = [
            ProviderConfig(name="gemini", kind="gemini", model="gemini-2.5-flash", api_key="dummy", max_retries=3),
            ProviderConfig(name="openrouter", kind="openrouter", model="google/gemini-2.5-flash", api_key="dummy", max_retries=2),
        ]
        ec = ErrorCenter()
        router = ProviderRouter(
            configs=cfgs,
            adapters={
                "gemini": ProviderAdapter(cfgs[0], transport=fail_401),
                "openrouter": ProviderAdapter(cfgs[1], transport=succeed),
            },
            error_center=ec,
            sleep_fn=lambda _: None,
        )
        convo = [
            {"role": "user", "content": "Hi SARA"},
            {"role": "assistant", "content": "Hello!"},
            {"role": "user", "content": "Explain JDBC"},
        ]
        res = router.route(convo)
        self.assertTrue(res.ok)
        self.assertEqual(res.provider, "openrouter")
        self.assertTrue(res.failover_used)
        self.assertEqual(call_counts["gemini"], 1, "401 invalid key must NOT be retried blindly")
        self.assertEqual(res.preserved_messages, 3)
        self.assertEqual(seen_messages[0], convo)
        # Ensure API key was redacted from diagnostic logs
        recent = ec.recent(5)
        self.assertTrue(all("AIzaSySecretKey" not in json.dumps(e) for e in recent))

    def test_bounded_retry_on_429_and_optional_omniroute_skip(self) -> None:
        sleeps = []
        tries = {"omniroute": 0, "groq": 0, "nvidia_nim": 0}

        def omni_down(cfg, _m, _k):
            tries["omniroute"] += 1
            raise ProviderCallError("Connection refused", error_class=ErrorClass.OPTIONAL_UNAVAILABLE, provider=cfg.name)

        def groq_429(cfg, _m, _k):
            tries["groq"] += 1
            raise ProviderCallError("Rate limit exceeded", status_code=429, provider=cfg.name)

        def nim_ok(cfg, _m, _k):
            tries["nvidia_nim"] += 1
            return "Answered via NVIDIA NIM"

        cfgs = [
            ProviderConfig(name="omniroute", kind="omniroute", model="auto", base_url="http://127.0.0.1:20128/v1", enabled=True, optional=True, max_retries=2),
            ProviderConfig(name="groq", kind="groq", model="llama-3.3-70b-versatile", api_key="k", enabled=True, max_retries=2, base_backoff_sec=0.5),
            ProviderConfig(name="nvidia_nim", kind="nvidia_nim", model="nvidia/llama-3.1-nemotron-70b-instruct", api_key="k", enabled=True),
        ]
        router = ProviderRouter(
            configs=cfgs,
            adapters={
                "omniroute": ProviderAdapter(cfgs[0], transport=omni_down),
                "groq": ProviderAdapter(cfgs[1], transport=groq_429),
                "nvidia_nim": ProviderAdapter(cfgs[2], transport=nim_ok),
            },
            sleep_fn=lambda s: sleeps.append(s),
        )
        res = router.route([{"role": "user", "content": "Test failover"}])
        self.assertTrue(res.ok)
        self.assertEqual(res.provider, "nvidia_nim")
        self.assertEqual(tries["omniroute"], 1)
        self.assertEqual(tries["groq"], 3)  # 1 initial + 2 retries
        self.assertEqual(sleeps, [0.5, 1.0])

    def test_priority_reorder(self) -> None:
        router = ProviderRouter()
        new_order = router.set_priority(["groq", "gemini", "ollama"])
        self.assertEqual(new_order[:3], ["groq", "gemini", "ollama"])


class TestOllamaGracefulHandling(unittest.TestCase):
    def test_service_offline_never_crashes(self) -> None:
        def boom(_url, _t):
            raise OSError("Connection refused")

        mgr = OllamaManager(fetch_tags_fn=boom)
        state = mgr.check_model("qwen3.5:2b")
        self.assertEqual(state.status, "service_offline")
        self.assertFalse(state.service_running)
        self.assertFalse(state.installed)
        self.assertEqual(state.estimated_size_gb, 1.6)
        self.assertTrue(any(a["id"] == "use_cloud_fallback" for a in state.recommended_actions))

    def test_missing_qwen35_returns_structured_setup_state(self) -> None:
        mgr = OllamaManager(fetch_tags_fn=lambda _u, _t: {"models": [{"name": "llama3.2:3b"}]})
        state = mgr.check_model("qwen3.5:2b")
        self.assertEqual(state.status, "missing_model")
        self.assertTrue(state.service_running)
        self.assertFalse(state.installed)
        self.assertEqual(state.install_command, "ollama pull qwen3.5:2b")
        action_ids = {a["id"] for a in state.recommended_actions}
        self.assertTrue({"install_model", "switch_model", "use_cloud_fallback", "cancel"}.issubset(action_ids))

    def test_installed_model_is_ready(self) -> None:
        mgr = OllamaManager(fetch_tags_fn=lambda _u, _t: {"models": [{"name": "qwen3.5:2b"}]})
        state = mgr.check_model("qwen3.5:2b")
        self.assertEqual(state.status, "ready")
        self.assertTrue(state.installed)


class TestSafetyPilotAndRedaction(unittest.TestCase):
    def test_openultron_491_risky_keys_normalized(self) -> None:
        risky_combos = [
            "alt+f4",
            "f4+alt",
            "ctrl+a",
            "a+ctrl",
            "control+a",
            "ctrl + a",
            "control+w",
            "del",
            "shift+del",
            "delete+shift",
            "ctrl+delete+shift",
            "backspace",
            "ctrl+backspace",
            "shift+backspace",
            "backspace+shift",
            "ctrl + shift + w",
            "l+win",
        ]
        pilot = SafetyPilot()
        for combo in risky_combos:
            self.assertTrue(is_risky_key_combo(combo), f"Expected risky: {combo} -> {normalize_key_combo(combo)}")
            dec = pilot.evaluate(PilotAction(kind="key_combo", keys=combo, app_context="Notepad"))
            self.assertTrue(dec.requires_confirmation, f"Must require confirmation for {combo}")
            self.assertFalse(dec.allowed)

    def test_outbound_enter_vs_search_enter_and_shell_guard(self) -> None:
        pilot = SafetyPilot()
        chat_enter = pilot.evaluate(PilotAction(kind="key_combo", keys="enter", target="Send message box", app_context="WhatsApp"))
        self.assertTrue(chat_enter.requires_confirmation)

        search_enter = pilot.evaluate(PilotAction(kind="key_combo", keys="enter", target="Search bar", app_context="Browser"))
        self.assertTrue(search_enter.allowed)

        bad_shell = pilot.evaluate(PilotAction(kind="shell", command="rm -rf C:/Users/pc/Documents"))
        self.assertTrue(bad_shell.blocked)
        self.assertTrue(bad_shell.requires_confirmation)

        pilot.request_cancel()
        cancelled = pilot.evaluate(PilotAction(kind="key_combo", keys="ctrl+c"))
        self.assertTrue(cancelled.blocked)

    def test_secret_redaction_owasp_llm02(self) -> None:
        raw = "key=sk-or-v1-1234567890abcdef1234567890 and nvapi-abcdef1234567890abcdef1234 and OTP is 482913 and password: mySecretPass!"
        clean = redact_secrets(raw)
        self.assertNotIn("sk-or-v1-", clean)
        self.assertNotIn("nvapi-", clean)
        self.assertNotIn("482913", clean)
        self.assertNotIn("mySecretPass!", clean)


class TestResearchEngine(unittest.TestCase):
    def test_dynamic_topic_classification_and_verified_profiles(self) -> None:
        self.assertEqual(classify_research_topic("Charlie Chaplin biography"), "biography")
        self.assertEqual(classify_research_topic("NVIDIA RTX 5080 specs"), "hardware_gpu")
        self.assertEqual(classify_research_topic("RTX 5080 vs RTX 4080 Super"), "comparison")
        self.assertEqual(classify_research_topic("Python asyncio event loop"), "programming")

        engine = ResearchEngine()
        chaplin = engine.build_payload("Charlie Chaplin")
        self.assertEqual(chaplin.topic_type, "biography")
        self.assertGreaterEqual(chaplin.verified_count, 5)
        self.assertEqual(chaplin.tabs[0]["label"], "Overview")

        rtx = engine.build_payload("RTX 5080")
        self.assertEqual(rtx.topic_type, "hardware_gpu")
        self.assertTrue(any(t["id"] == "specifications" for t in rtx.tabs))
        self.assertGreaterEqual(rtx.verified_count, 4)


class TestTextSanitizerTenRegressions(unittest.TestCase):
    def test_01_object_object_removed(self) -> None:
        self.assertEqual(sanitize_text("Result: [object Object] done"), "Result: done")

    def test_02_raw_json_array_unwrapped(self) -> None:
        self.assertEqual(sanitize_text('[{"text":"Line 1"},{"text":"Line 2"}]'), "Line 1\nLine 2")

    def test_03_think_block_removed(self) -> None:
        self.assertEqual(sanitize_text("<think>internal chain of thought</think>Final clean answer."), "Final clean answer.")

    def test_04_unclosed_think_during_streaming(self) -> None:
        _, disp = sanitize_stream_chunk("Hello ", "<think>hidden reasoning without closing tag")
        self.assertEqual(disp.strip(), "Hello")

    def test_05_model_special_tokens_removed(self) -> None:
        self.assertEqual(sanitize_text("<|im_start|>assistant\nNamaste!<|im_end|>"), "Namaste!")

    def test_06_internal_tool_call_tokens_removed(self) -> None:
        self.assertEqual(sanitize_text('<tool_call>{"name":"search"}</tool_call>Done [TOOL_CALL]x[/TOOL_CALL]'), "Done")

    def test_07_html_entities_decoded(self) -> None:
        self.assertEqual(sanitize_text("Tom &amp; Jerry&#39;s &quot;Show&quot; &lt;3&gt;"), 'Tom & Jerry\'s "Show" <3>')

    def test_08_broken_citations_and_empty_brackets_cleaned(self) -> None:
        self.assertEqual(sanitize_text("Fact [[1]] and [cite: 2] with [] noise."), "Fact [1] and [2] with noise.")

    def test_09_legitimate_brackets_preserved(self) -> None:
        sample = "See [NVIDIA](https://nvidia.com), code `arr[0]`, range [0, 1], and citation [1]."
        self.assertEqual(sanitize_text(sample), sample)

    def test_10_partial_streaming_tail_safe(self) -> None:
        _, disp = sanitize_stream_chunk("Answer ready ", "<|im_")
        self.assertEqual(disp, "Answer ready ")


class TestMainPyV9Bridge(unittest.TestCase):
    def test_live_v9_bridge_actions(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        cmds = "\n".join(
            [
                json.dumps({"action": "v9_providers_status"}),
                json.dumps({"action": "v9_research_query", "query": "Charlie Chaplin"}),
                json.dumps({"action": "v9_sanitize_text", "text": "<think>x</think>Hi [object Object] [1]"}),
                json.dumps({"action": "v9_pilot_check", "kind": "key_combo", "keys": "control + a", "app_context": "Editor"}),
                json.dumps({"action": "quit"}),
            ]
        ) + "\n"
        proc = subprocess.run(
            [sys.executable, "main.py", "bridge", "--dry-run"],
            cwd=str(repo_root),
            input=cmds,
            text=True,
            capture_output=True,
            timeout=25,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip().startswith("{")]
        # First line is ready event, followed by 5 responses
        self.assertGreaterEqual(len(lines), 5)
        prov = next(x for x in lines if "priority" in x)
        self.assertTrue(prov["ok"])
        res_hud = next(x for x in lines if "payload" in x)
        self.assertEqual(res_hud["payload"]["title"], "Charlie Chaplin")
        san = next(x for x in lines if x.get("text") == "Hi [1]")
        self.assertTrue(san["ok"])
        pilot = next(x for x in lines if x.get("normalized_keys") == "ctrl+a")
        self.assertTrue(pilot["requires_confirmation"])


if __name__ == "__main__":
    unittest.main()
