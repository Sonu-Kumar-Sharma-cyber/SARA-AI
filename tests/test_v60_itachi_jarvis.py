"""SARA v6.0 Automated Test Suite: ITACHI Fast-Path, Roamies Multi-Cursor Swarm,
Sub-Second Streaming Voice, Proactive Triggers, and App Connectors.
"""
from __future__ import annotations

import asyncio
import struct
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

from executor.cancellation import CancellationController
from executor.windows_input import WindowsInputBackend
from sara.agent import SaraAgent
from sara.automation.proactive_triggers import (
    ClipboardWatcher,
    DownloadsWatcher,
    is_sensitive_clipboard,
)
from sara.execution.multi_cursor import ClickTarget, MultiCursorSwarm
from sara.integrations.connectors import (
    ConnectorHub,
    GitHubConnector,
    GmailConnector,
    GoogleCalendarConnector,
    NotionConnector,
)
from sara.planner.itachi_fastpath import (
    get_itachi_cue_path,
    match_fast_intent,
    parse_when,
)
from sara.voice.streaming_voice import (
    SentenceChunker,
    StreamingVoicePipeline,
    VoicePipelineConfig,
    WakeWordDetector,
)


class _DummyUiaButton:
    def __init__(self) -> None:
        self.invoked = 0

    def Invoke(self) -> None:
        self.invoked += 1


class TestV60ItachiFastPath(unittest.TestCase):
    def test_english_hindi_hinglish_intents(self) -> None:
        self.assertEqual(match_fast_intent("ruko").name, "stop")
        self.assertEqual(match_fast_intent("बस करो").name, "stop")
        self.assertEqual(match_fast_intent("wapas karo").name, "undo")
        self.assertEqual(match_fast_intent("chup raho").name, "quiet.on")
        self.assertEqual(match_fast_intent("ab bol sakte ho").name, "quiet.off")
        self.assertEqual(match_fast_intent("kitne baje hai").name, "time")
        self.assertEqual(match_fast_intent("kar do").name, "approve")
        self.assertEqual(match_fast_intent("mat karo").name, "decline")
        prof = match_fast_intent("switch to performance mode")
        self.assertIsNotNone(prof)
        self.assertEqual(prof.name, "profile")
        self.assertEqual(prof.slots.get("profile"), "performance")
        self.assertIsNone(match_fast_intent("explain quantum computing in detail"))

    def test_hinglish_when_parser(self) -> None:
        ref = datetime(2026, 12, 24, 10, 0, 0)
        res = parse_when("kal 5 baje meeting", now=ref)
        self.assertIsNotNone(res.at)
        self.assertEqual(res.at.day, 25)
        self.assertEqual(res.at.hour, 17)
        self.assertEqual(res.remainder, "meeting")

        rel = parse_when("remind me in 15 minutes", now=ref)
        self.assertIsNotNone(rel.at)
        self.assertEqual(rel.at.hour, 10)
        self.assertEqual(rel.at.minute, 15)

        iso = parse_when("submit report by 2026-12-31", now=ref)
        self.assertIsNotNone(iso.at)
        self.assertEqual((iso.at.year, iso.at.month, iso.at.day), (2026, 12, 31))

    def test_itachi_mit_sound_cues_present(self) -> None:
        for cue in ("wake", "listen", "heard", "done", "error", "dismiss", "tick"):
            p = get_itachi_cue_path(cue)
            self.assertIsNotNone(p, f"Missing ITACHI cue: {cue}.wav")
            self.assertTrue(p.exists())


class TestV60MultiCursorSwarm(unittest.TestCase):
    def test_mixed_uia_dom_and_burst_batch(self) -> None:
        events: list[dict] = []
        btn = _DummyUiaButton()
        dom_clicked: list[str] = []

        async def fake_dom_exec(t: ClickTarget) -> bool:
            dom_clicked.append(t.dom_selector or t.label)
            return True

        swarm = MultiCursorSwarm(
            input_backend=WindowsInputBackend(dry_run=True),
            cancellation=CancellationController(),
            on_cursor_event=events.append,
            burst_delay_ms=1.0,
            max_cursors=4,
        )
        targets = [
            ClickTarget(label="Export Video", mode="uia", uia_control=btn, x=120, y=80),
            ClickTarget(label="Publish Tab", mode="dom", dom_selector="#publish-btn", x=400, y=220),
            ClickTarget(label="Layer 1", mode="burst", x=600, y=300),
            ClickTarget(label="Layer 2", mode="burst", x=640, y=340),
        ]
        res = asyncio.run(swarm.execute_batch(targets, dom_executor=fake_dom_exec))
        self.assertTrue(res.ok)
        self.assertEqual(res.succeeded, 4)
        self.assertEqual(btn.invoked, 1)
        self.assertEqual(dom_clicked, ["#publish-btn"])
        event_types = {e["type"] for e in events}
        self.assertIn("cursor_move", event_types)
        self.assertIn("cursor_click", event_types)
        self.assertIn("cursor_done", event_types)

    def test_itachi_protected_process_and_password_guards(self) -> None:
        swarm = MultiCursorSwarm(input_backend=WindowsInputBackend(dry_run=True), burst_delay_ms=0.0)
        targets = [
            ClickTarget(label="Unlock Vault", mode="burst", x=100, y=100, process_name="1Password.exe"),
            ClickTarget(label="Enter Password", mode="burst", x=200, y=200, is_password=True),
            ClickTarget(label="Anti-Cheat", mode="burst", x=300, y=300, process_name="EasyAntiCheat"),
        ]
        res = asyncio.run(swarm.execute_batch(targets))
        self.assertFalse(res.ok)
        self.assertEqual(res.succeeded, 0)
        self.assertEqual(res.failed, 3)

    def test_cancellation_aborts_burst_batch(self) -> None:
        cancel = CancellationController()
        cancel.abort()
        swarm = MultiCursorSwarm(
            input_backend=WindowsInputBackend(dry_run=True),
            cancellation=cancel,
            burst_delay_ms=0.0,
        )
        res = asyncio.run(swarm.execute_batch([ClickTarget(label="Click 1", mode="burst", x=10, y=10)]))
        self.assertTrue(res.aborted)
        self.assertEqual(res.succeeded, 0)


class TestV60StreamingVoice(unittest.TestCase):
    def test_sentence_chunker_streams_before_full_text(self) -> None:
        chunker = SentenceChunker(min_clause_words=6)
        c1 = chunker.feed("Hello boss! ")
        self.assertEqual(c1, ["Hello boss!"])
        c2 = chunker.feed("RTX 5060 GPU is ready ")
        self.assertEqual(c2, [])
        c3 = chunker.feed("for ultra-fast rendering.")
        self.assertEqual(c3, ["RTX 5060 GPU is ready for ultra-fast rendering."])
        self.assertEqual(chunker.flush(), [])

    def test_wake_word_pcm_energy_and_transcript(self) -> None:
        det = WakeWordDetector()
        silent = struct.pack("<16h", *([0] * 16))
        loud = struct.pack("<16h", *([3000, -3000] * 8))
        self.assertFalse(det.detect_speech_energy(silent))
        self.assertTrue(det.detect_speech_energy(loud))
        self.assertEqual(det.match_transcript("Hey SARA open chrome"), "hey sara")
        self.assertIsNone(det.match_transcript("random background chatter"))

    def test_streaming_voice_subsecond_ttfa_and_barge_in(self) -> None:
        played: list[str] = []
        cfg = VoicePipelineConfig(
            whisper_model="small",
            whisper_device="cuda",
            whisper_compute_type="float16",
            tts_backend="elevenlabs_stream",
        )
        pipe = StreamingVoicePipeline(
            config=cfg,
            play_fn=lambda _audio, txt: played.append(txt),
        )
        self.assertIn("stream-input", pipe.elevenlabs_ws_url())
        self.assertEqual(pipe.get_faster_whisper_kwargs()["compute_type"], "float16")

        tokens = ["Sure! ", "Opening Premiere Pro now. ", "Exporting in 9:16."]
        report = asyncio.run(pipe.speak_stream(tokens))
        self.assertTrue(report.ok)
        self.assertEqual(report.chunks_spoken, 3)
        self.assertLess(report.ttfa_ms, 500.0)
        self.assertEqual(played[0], "Sure!")

        # Test barge-in interrupt
        played_barge: list[str] = []

        pipe2: StreamingVoicePipeline
        def stop_after_first(_audio: bytes, txt: str) -> None:
            played_barge.append(txt)
            pipe2.interrupt()

        pipe2 = StreamingVoicePipeline(config=cfg, play_fn=stop_after_first)
        rep2 = asyncio.run(pipe2.speak_stream(["First sentence. ", "Second sentence. ", "Third sentence."]))
        self.assertTrue(rep2.interrupted)
        self.assertEqual(rep2.chunks_spoken, 1)


class TestV60ProactiveTriggersAndConnectors(unittest.TestCase):
    def test_downloads_watcher_ignores_partials_and_triggers_video_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "old.mp4").write_bytes(b"old")
            watcher = DownloadsWatcher(watch_dir=d, video_preset="9:16_nvenc")
            self.assertEqual(watcher.prime(), 1)

            (d / "downloading.mp4.crdownload").write_bytes(b"part")
            (d / "reel_clip.mp4").write_bytes(b"video-data")
            (d / "invoice.pdf").write_bytes(b"%PDF-1.4")

            events = watcher.scan_once()
            actions = {e.action for e in events}
            self.assertEqual(actions, {"video_auto_prep", "pdf_summary"})
            # Second scan should not re-trigger same files
            self.assertEqual(watcher.scan_once(), [])

    def test_clipboard_watcher_blocks_secrets_and_classifies_safe_items(self) -> None:
        cw = ClipboardWatcher(min_summary_chars=100)
        self.assertTrue(is_sensitive_clipboard("sk-1234567890abcdefghijklmnop"))
        self.assertTrue(is_sensitive_clipboard("AIzaSyD-1234567890abcdefghijklmnop"))
        self.assertTrue(is_sensitive_clipboard("ghp_1234567890abcdefghijklmnop"))
        self.assertTrue(is_sensitive_clipboard("password=SuperSecret123"))

        self.assertIsNone(cw.inspect("sk-1234567890abcdefghijklmnop"))
        ev_url = cw.inspect("https://github.com/techgptoffical/ITACHI")
        self.assertIsNotNone(ev_url)
        self.assertEqual(ev_url.action, "clipboard_summarize_url")

        ev_err = cw.inspect("Traceback (most recent call last):\n  File 'a.py', line 1\nTypeError: bad arg")
        self.assertIsNotNone(ev_err)
        self.assertEqual(ev_err.action, "clipboard_fix_error")

    def test_connector_hub_with_mock_transport(self) -> None:
        calls: list[tuple[str, str]] = []

        def fake_transport(method: str, url: str, headers: dict, body: dict | None) -> dict:
            calls.append((method, url))
            if "github.com" in url:
                return {"items": [{"name": "SARA"}]}
            if "gmail.googleapis.com" in url:
                return {"messages": [{"id": "m1"}]}
            if "calendar/v3" in url:
                return {"items": [{"summary": "Standup"}]}
            if "notion.com" in url:
                return {"results": [{"id": "page-1"}]}
            return {}

        gh = GitHubConnector(token="tok-gh", transport=fake_transport)
        gm = GmailConnector(token="tok-gm", transport=fake_transport)
        gc = GoogleCalendarConnector(token="tok-gc", transport=fake_transport)
        nt = NotionConnector(token="tok-nt", transport=fake_transport)

        self.assertTrue(gh.list_repos().ok)
        self.assertTrue(gm.list_messages().ok)
        self.assertTrue(gc.list_upcoming("2026-12-24T00:00:00Z").ok)
        self.assertTrue(nt.search("roadmap").ok)
        self.assertEqual(len(calls), 4)

        # Unconfigured connector returns clean actionable error
        unconf = GitHubConnector(token="", transport=fake_transport)
        r = unconf.list_repos()
        self.assertFalse(r.ok)
        self.assertIn("GITHUB_TOKEN", r.error or "")

        hub = ConnectorHub(transport=fake_transport)
        self.assertEqual(set(hub.status().keys()), {"github", "gmail", "calendar", "notion"})

    def test_sara_agent_itachi_fastpath_and_lazy_properties(self) -> None:
        agent = SaraAgent(dry_run=True)
        self.assertIsNone(agent._multi_cursor)
        self.assertIsNone(agent._streaming_voice)
        t0 = time.perf_counter()
        res = agent.run_instruction("kitne baje hai")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertTrue(res.ok)
        self.assertTrue(res.used_fast_path)
        self.assertIn("Current time:", res.summary)
        self.assertLess(elapsed_ms, 50.0)


if __name__ == "__main__":
    unittest.main()
