"""SARA v2.5 Upgrade Verification Suite (Stages 1–5)."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from PIL import Image

from automation.system_updates import OutdatedApp, WingetManager, parse_winget_upgrade_table
from brain.planner import StreamingPlanner
from brain.providers.base import AIProvider, ProviderResponse
from config.providers import ProviderConfig
from brain.providers.failover import FailoverRouter
from executor.app_launcher import AppEntry, AppLauncher, parse_start_apps_json
from executor.command_dispatcher import CommandDispatcher
from executor.command_parser import CommandRecord
from executor.permissions import ActionCategory, PermissionGate
from executor.windows_input import WindowsInputBackend
from integrations.browser import BrowserController
from media.ffmpeg_manager import FFmpegManager
from sara import SaraAgent, resolve_user_media_path
from vision.element_detection import SetOfMarkOverlay, UIElement, WindowsUIAScanner, format_element_table
from vision.screen_grounding import GroundingEngine


class _ScriptedProvider(AIProvider):
    """Deterministic fake LLM provider for closed-loop planner verification."""

    def __init__(self, responses: list[str]) -> None:
        super().__init__(
            config=ProviderConfig(name="scripted", display_name="Scripted", default_model="scripted-1", env_key="SCRIPTED_KEY", base_url="http://localhost", supports_vision=True, supports_streaming=True),
            api_key="test-key",
        )
        self._responses = list(responses)
        self.prompts_seen: list[str] = []

    def complete(self, system: str, messages: list[dict[str, Any]], **kwargs: Any) -> ProviderResponse:
        self.prompts_seen.append(json.dumps(messages))
        text = self._responses.pop(0) if self._responses else '{"command":"done","summary":"complete"}'
        return ProviderResponse(provider="scripted", model="scripted-1", text=text)

    def stream_plan(self, system: str, messages: list[dict[str, Any]], **kwargs: Any):
        self.prompts_seen.append(json.dumps(messages))
        text = self._responses.pop(0) if self._responses else '{"command":"done","summary":"complete"}'
        for line in text.splitlines(keepends=True):
            yield line


class TestV25Upgrades(unittest.TestCase):
    def test_universal_app_launcher_index_cache_hindi_and_disambiguation(self) -> None:
        # PowerShell ConvertTo-Json can return either a JSON list or a single object
        single_json = json.dumps({"Name": "CapCut", "AppID": "Bytedance.CapCut_123!App"})
        parsed_single = parse_start_apps_json(single_json)
        self.assertEqual(len(parsed_single), 1)
        self.assertEqual(parsed_single[0].name, "CapCut")
        self.assertEqual(parsed_single[0].target, "shell:AppsFolder\\Bytedance.CapCut_123!App")

        list_json = json.dumps([
            {"Name": "Google Chrome", "AppID": "Chrome"},
            {"Name": "Adobe Photoshop 2025", "AppID": "Adobe.Photoshop_2025!App"},
            {"Name": "Adobe Premiere Pro 2025", "AppID": "Adobe.PremierePro_2025!App"},
            {"Name": "WhatsApp", "AppID": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"},
            {"Name": "Calculator", "AppID": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"},
            {"Name": "DaVinci Resolve", "AppID": "BlackmagicDesign.DaVinciResolve!App"},
        ])
        entries = parse_start_apps_json(list_json)
        self.assertEqual(len(entries), 6)

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "app_index.json"
            launcher = AppLauncher(dry_run=True, cache_path=cache_path, start_apps_provider=lambda: list_json)
            count = launcher.refresh_index(force=True)
            self.assertGreaterEqual(count, 6)
            self.assertTrue(cache_path.exists())

            # Reload from 24h cache on a fresh instance (no live PowerShell needed)
            launcher2 = AppLauncher(dry_run=True, cache_path=cache_path)
            self.assertGreaterEqual(len(launcher2._index), 6)

            # Exact & fuzzy & Hindi/Hinglish resolution
            r_cap = launcher2.open_app("DaVinci Resolve")
            self.assertTrue(r_cap.ok)
            self.assertEqual(r_cap.app_name, "DaVinci Resolve")

            r_hi_chrome = launcher2.open_app("क्रोम")
            self.assertTrue(r_hi_chrome.ok)
            self.assertIn("Chrome", r_hi_chrome.app_name)

            r_hi_ps = launcher2.open_app("फोटोशॉप")
            self.assertTrue(r_hi_ps.ok)
            self.assertIn("Photoshop", r_hi_ps.app_name)

            r_hi_wa = launcher2.open_app("व्हाट्सएप")
            self.assertTrue(r_hi_wa.ok)
            self.assertIn("WhatsApp", r_hi_wa.app_name)

            # Disambiguation when two close candidates match equally
            ambig_launcher = AppLauncher(dry_run=True, cache_path=cache_path)
            ambig_launcher._index = [
                AppEntry("Code Editor Pro", "C:\\CodePro.exe", "exe"),
                AppEntry("Code Editor Lite", "C:\\CodeLite.exe", "exe"),
            ]
            r_ambig = ambig_launcher.open_app("Code Editor")
            self.assertFalse(r_ambig.ok)
            self.assertEqual(r_ambig.kind, "ambiguous")
            self.assertEqual(len(r_ambig.ambiguous_candidates), 2)

    def test_uia_scanner_som_table_and_closed_loop_element_id_dispatch(self) -> None:
        elements = [
            UIElement(1, "Export", "Button", 400, 100, 120, 40),
            UIElement(2, "Filename", "Edit", 200, 200, 260, 32),
        ]
        table = format_element_table(elements)
        self.assertIn('#1 Button "Export" (400,100,120,40)', table)
        self.assertIn('#2 Edit "Filename" (200,200,260,32)', table)

        # Verify Set-of-Mark annotation draws onto a real image
        img = Image.new("RGB", (640, 360), (24, 24, 28))
        annotated = SetOfMarkOverlay().annotate(img, elements)
        self.assertEqual(annotated.size, (640, 360))
        self.assertNotEqual(annotated.tobytes(), img.tobytes())

        # Wire closed-loop planner with scripted provider using element_id
        scanner = WindowsUIAScanner()
        scanner.scan_foreground = lambda max_elements=40: elements  # type: ignore[method-assign]

        backend = WindowsInputBackend(dry_run=True)
        grounding = GroundingEngine()
        dispatcher = CommandDispatcher(input_backend=backend, grounding=grounding)
        provider = _ScriptedProvider([
            '{"command":"click","element_id":1}\n{"command":"type","element_id":2,"text":"reel_v1.mp4"}\n{"command":"done","summary":"Exported"}',
        ])
        planner = StreamingPlanner(
            dispatcher=dispatcher,
            failover_router=FailoverRouter([provider]),
            uia_scanner=scanner,
        )
        res = planner.run("Click Export and enter filename reel_v1.mp4")
        self.assertTrue(res.ok)
        self.assertEqual(res.uia_elements_count, 2)
        self.assertTrue(any("#1 Button" in p and "Export" in p for p in provider.prompts_seen))
        # Verify click used grounded center (460, 120)
        move_events = [e for e in backend.history if e.kind == "move"]
        self.assertTrue(any(e.payload.get("x") == 460 and e.payload.get("y") == 120 for e in move_events))

    def test_sara_agent_live_media_wiring_and_ffmpeg_progress_streaming(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # 1. Create a real 2.5s video with ffmpeg
            src_video = tmp_dir / "clip.mp4"
            ff = FFmpegManager()
            self.assertTrue(ff.available, "FFmpeg must be available in VM")
            gen = ff.run([
                "-f", "lavfi", "-i", "testsrc=duration=2.5:size=320x240:rate=15",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2.5",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(src_video),
            ])
            self.assertEqual(gen.returncode, 0, gen.stderr)

            # 2. Verify live -progress pipe:1 callback emits progress updates
            progress_events: list[float] = []
            prog_out = tmp_dir / "prog_out.mp4"
            r_prog = ff.run(
                ["-i", str(src_video), "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(prog_out)],
                total_duration_s=2.5,
                on_progress=progress_events.append,
            )
            self.assertEqual(r_prog.returncode, 0, r_prog.stderr)
            self.assertTrue(prog_out.exists())
            self.assertGreaterEqual(len(progress_events), 1)
            self.assertGreaterEqual(max(progress_events), 0.99)

            # 3. Test SaraAgent live CommandDispatcher -> _handle_media (video trim + 9:16 + image resize)
            hud_events: list[dict[str, Any]] = []
            agent = SaraAgent(dry_run=True, on_status_event=hud_events.append)

            trim_out = tmp_dir / "trimmed.mp4"
            d_trim = agent.dispatcher.dispatch(CommandRecord("media_edit", {
                "operation": "trim",
                "input": str(src_video),
                "output": str(trim_out),
                "start_s": 0.0,
                "duration_s": 1.2,
            }))
            self.assertTrue(d_trim.ok, d_trim.message)
            self.assertTrue(trim_out.exists())

            reel_out = tmp_dir / "reel_9_16.mp4"
            d_reel = agent.dispatcher.dispatch(CommandRecord("media_edit", {
                "operation": "export_9_16",
                "input": str(trim_out),
                "output": str(reel_out),
            }))
            self.assertTrue(d_reel.ok, d_reel.message)
            self.assertTrue(reel_out.exists())

            # Image resize + text_overlay via CommandDispatcher
            src_img = tmp_dir / "banner.png"
            Image.new("RGB", (400, 300), (40, 80, 140)).save(src_img)
            img_out = tmp_dir / "banner_sm.png"
            d_img = agent.dispatcher.dispatch(CommandRecord("media_edit", {
                "operation": "resize",
                "input": str(src_img),
                "output": str(img_out),
                "width": 200,
                "height": 150,
            }))
            self.assertTrue(d_img.ok, d_img.message)
            with Image.open(img_out) as opened:
                self.assertEqual(opened.size, (200, 150))

            # Verify resolve_user_media_path finds file in extra_search_dirs
            resolved = resolve_user_media_path("banner.png", extra_search_dirs=[tmp_dir])
            self.assertEqual(resolved, src_img)

    def test_winget_manager_parser_and_category_b_approval_gates(self) -> None:
        sample_output = (
            "Name                    Id                        Version   Available Source\n"
            "----------------------------------------------------------------------------\n"
            "Google Chrome           Google.Chrome             130.0.1   131.0.2   winget\n"
            "Visual Studio Code      Microsoft.VisualStudioCode 1.94.0   1.95.1    winget\n"
            "2 upgrades available.\n"
        )
        apps = parse_winget_upgrade_table(sample_output)
        self.assertEqual(len(apps), 2)
        self.assertEqual(apps[0], OutdatedApp("Google Chrome", "Google.Chrome", "130.0.1", "131.0.2"))

        calls: list[list[str]] = []

        def fake_runner(argv: list[str], _timeout: float) -> tuple[int, str, str]:
            calls.append(argv)
            if "upgrade" in argv and "--include-unknown" in argv:
                return 0, sample_output, ""
            return 0, "Successfully installed", ""

        # Category A check_updates succeeds automatically; Category B upgrade_app blocked without approval
        gate_deny = PermissionGate(approval_callback=lambda _cmd, _reason: False)
        wm_deny = WingetManager(permissions=gate_deny, runner=fake_runner)
        chk = wm_deny.check_updates()
        self.assertTrue(chk.ok)
        self.assertEqual(chk.category, ActionCategory.NORMAL)
        self.assertEqual(len(chk.apps), 2)

        blocked = wm_deny.upgrade_app("Google.Chrome")
        self.assertFalse(blocked.ok)
        self.assertTrue(blocked.requires_approval)
        self.assertEqual(blocked.category, ActionCategory.SENSITIVE)

        # Approved upgrade executes winget command
        gate_allow = PermissionGate(approval_callback=lambda _cmd, _reason: True)
        wm_allow = WingetManager(permissions=gate_allow, runner=fake_runner)
        upgraded = wm_allow.upgrade_app("Google.Chrome")
        self.assertTrue(upgraded.ok)
        self.assertTrue(any("--id" in c and "Google.Chrome" in c for c in calls))

        # Test SaraAgent dispatcher wiring for update_software
        agent = SaraAgent(dry_run=True)
        agent.updates = wm_allow
        d_upd = agent.dispatcher.dispatch(CommandRecord("update_software", {"action": "check"}))
        self.assertTrue(d_upd.ok)
        self.assertIn("2 software update", d_upd.message)

    def test_browser_controller_credential_safety_and_dispatch(self) -> None:
        bc = BrowserController()
        # Credential fields must always be blocked regardless of Playwright installation
        blocked = bc.execute("fill_form", fields={"#user_password": "secret123"})
        self.assertFalse(blocked.ok)
        self.assertIn("Blocked", blocked.message)

        blocked_card = bc.execute("fill_form", fields={"credit_card_cvv": "999"})
        self.assertFalse(blocked_card.ok)

        # Wired via SaraAgent CommandDispatcher
        agent = SaraAgent(dry_run=True)
        d_nav = agent.dispatcher.dispatch(CommandRecord("browser", {"action": "navigate", "url": "https://example.com"}))
        # In Linux VM without Playwright, falls back to dry-run open_url cleanly
        self.assertTrue(d_nav.ok, d_nav.message)

    def test_electron_python_bridge_live_streaming_and_controls(self) -> None:
        """Spawn the actual Node.js SaraBrainBridge against `python3 main.py bridge`."""
        repo_root = Path(__file__).resolve().parents[1]
        node_script = r"""
const { SaraBrainBridge, shouldRouteToPythonAgent } = require('./app/sara-brain-bridge.js');
(async () => {
  if (!shouldRouteToPythonAgent('trim video clip.mp4 from 00:00:05 to 00:00:10')) {
    throw new Error('Routing check failed for media edit');
  }
  if (!shouldRouteToPythonAgent('update all software with winget')) {
    throw new Error('Routing check failed for winget update');
  }
  const events = [];
  const bridge = new SaraBrainBridge({
    projectRoot: process.cwd(),
    pythonExe: 'python3',
    onEvent: (ev) => events.push(ev),
  });
  const doc = await bridge.doctor();
  if (!doc || !doc.summary || !Array.isArray(doc.checks)) throw new Error('Doctor failed: ' + JSON.stringify(doc));
  const paused = await bridge.pause();
  if (!paused.ok) throw new Error('Pause failed');
  const resumed = await bridge.resume();
  if (!resumed.ok) throw new Error('Resume failed');
  const runRes = await bridge.runInstruction('open calculator');
  if (!runRes || !runRes.ok) throw new Error('runInstruction failed: ' + JSON.stringify(runRes));
  const aborted = await bridge.abort();
  if (!aborted.ok) throw new Error('Abort failed');
  bridge.stop();
  console.log(JSON.stringify({ ok: true, eventsCount: events.length, runSummary: runRes.summary }));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=25,
            env={**os.environ, "SARA_EXECUTION_MODE": "dry-run"},
        )
        self.assertEqual(proc.returncode, 0, f"Node bridge test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertGreaterEqual(payload["eventsCount"], 1)


if __name__ == "__main__":
    unittest.main()
