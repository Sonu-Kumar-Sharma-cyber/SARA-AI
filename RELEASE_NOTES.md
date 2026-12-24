# SARA v6.0 — ITACHI Fast-Path + Multi-Cursor Swarm + Sub-Second Jarvis Release

## What's New in v6.0
1. **ITACHI Speed & Audio Integration (MIT License, commit `63225c27faaa5bbaa6f00bf1634b80897f3fd97a`)**
   - `sara/planner/itachi_fastpath.py`: Zero-LLM `<0.1 ms` English, Hindi, and Hinglish fast-path router (`stop`/`ruko`/`bas karo`, `undo`/`wapas karo`, `quiet`/`chup raho`, `time`/`kitne baje`, `approve`/`kar do`, `decline`/`mat karo`, performance profile switches) plus natural date/time parser (`kal 5 baje`, `parso`, `15 minutes baad`, ISO dates).
   - `assets/sounds/itachi/*.wav`: Tactile MIT-licensed Jarvis-style sound cues (`wake`, `listen`, `heard`, `done`, `error`, `dismiss`, `tick`, etc.).
   - Ported ITACHI's protected-process guard (`1password`, `bitwarden`, `keepass`, `credentialuibroker`, `windowssecurity`, `easyanticheat`, `vgtray`, `lockapp`, `consent`) and `is_password` block.
2. **Roamies Multi-Cursor Swarm & Fast Multi-Click Engine**
   - `app/sara-multi-cursor.js` (GNU AGPL-3.0-only, attributed to Roamies / Ken Kai): Transparent 60fps overlay supporting up to 4 glowing virtual cursors (Cyan, Violet, Emerald, Amber) with OpenAI Skydive-style live action tooltip pills and click ripple animations.
   - `sara/execution/multi_cursor.py`: `MultiCursorSwarm` combining background Windows UIA `InvokePattern` (zero OS pointer hijack), concurrent Playwright multi-tab DOM clicks, and sub-5ms Win32 `SendInput` coordinate bursts with full `Esc×2` abort safety.
3. **Instant Streaming Voice (Sub-Second Jarvis Feel)**
   - `sara/voice/streaming_voice.py`: Offline wake word (`openWakeWord` adapter + RMS VAD fallback), RTX 5060 `faster-whisper` CUDA (`float16`, `small`) auto-tuning, `SentenceChunker` streaming token splitter for `<1s` Time-To-First-Audio, ElevenLabs WebSocket / low-latency chunked HTTP streaming + local GPU Kokoro/Piper fallback, and instant barge-in `interrupt()`.
4. **Proactive Background Triggers & Direct App Connectors**
   - `sara/automation/proactive_triggers.py`: `DownloadsWatcher` (auto-detects finished `.mp4/.mov/.mkv/.pdf` in `Downloads` for RTX NVENC compress / 9:16 prep / PDF summary, ignoring `.crdownload/.part`) and `ClipboardWatcher` (smart URL/error/article detection with strict API key, JWT, and password redaction).
   - `sara/integrations/connectors.py`: `ConnectorHub` authenticated REST connectors for **GitHub**, **Gmail**, **Google Calendar**, and **Notion** using environment tokens (zero hardcoded secrets).
5. **Preserved from v4.0 / v4.1 / v5.0**
   - Obsidian Glass v4 UI & animations, RTX 5060 NVENC hardware encoding, 6 heavy / 12 light async workers, lazy cold boot, taskbar close-bug fix, and `Setup RTX 5060.bat` (updated with `openwakeword` + `piper-tts`).
