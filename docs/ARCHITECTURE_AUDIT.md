# SARA Architecture Audit

**Audit Date:** 2026-12-23  
**Project Root:** `sara/` (Electron + Node.js Desktop Shell + `components/sara-brain/` Python/Rust Engine)  
**Reference Repository Audited:** `https://github.com/Anil-matcha/open-skydive`

---

## 1. Existing Repository Inventory

### 1.1 Electron & Node.js Desktop Application (`app/`)
- **Entry Point & Lifecycle:** `app/main.js` (3,809 lines) manages the Electron app, system tray, floating bar (`app/bar.js`), notch island (`app/island.js`), setup window (`app/setup-window.js`), global shortcuts (`app/hotkey.js`), and IPC handlers.
- **SARA Identity & Conversational AI:** `app/sara-chat.js` (Google Gemini, OpenAI, OpenRouter, DeepSeek), `app/elevenlabs.js` (ElevenLabs personal/cloned voice TTS), `app/hinglish.js`, `app/sara-commands.js` (Hindi/English/Hinglish command translation).
- **Voice & Wake Word:** `app/wake.js`, `app/wake.ps1`, `app/dictate.ps1`, `app/speak.ps1`, `app/speech.js`, `app/whisper.js`, `app/audio.js`.
- **Desktop Automation:** `app/controls/windows.js` (Win32 `SendInput` via `koffi`), `app/window-control.js`, `app/windows-apps.js`, `app/commands.js`, `app/input-guard.js`, `app/pointing.js`.
- **Existing SARA Autonomous Modules:**
  - `app/sara-cortex.js`: Multi-task DAG scheduler with 10 logical agents and desktop-control lock.
  - `app/sara-studio.js`: FFmpeg-based video tool detection and editing.
  - `app/sara-guardian.js`: Real-time CPU/RAM telemetry and adaptive concurrency profiles.
  - `app/sara-safety.js`: Drive/Guide/Dry-run modes and basic dangerous-command regex gate.
  - `app/sara-memory.js`: Local memory persistence.

### 1.2 Embedded Python/Rust Brain (`components/sara-brain/`)
- Forked/adapted from `Anil-matcha/open-skydive` (`src/sara/`, `clients/windows/`, `protocol/sara-protocol.v1.json`, `tests/`).
- Contains streaming planner loop (`brain/loop.py`), line-command parser (`commands.py`), instant router (`instant.py`), multi-provider adapters (`providers/`), change-gated capture (`capture/`), safety gate (`safety/`), Windows input (`act/windows.py`), and local STT (`audio/`).
- **Finding:** `components/sara-brain/` had **zero runtime wiring** to the main `app/` directory or root entry points.

---

## 2. Reference Repository Study (`Anil-matcha/open-skydive`)

Architectural patterns extracted for integration into SARA:
1. **Change-Gated Downscaled Frame Streaming:** Capture frames continuously in a ring buffer, compute perceptual/frame difference, and only send frames to the vision planner on meaningful screen delta or explicit verification checkpoints.
2. **Incremental Line/Record Streaming Protocol:** Parse model outputs incrementally chunk-by-chunk, validating each complete command through a safety gate before dispatching to the OS backend.
3. **Instant Local Fast-Path:** Intercept deterministic single-step local actions (open app, scroll, tabs, volume, media, window management) in <100 ms with zero LLM/network calls.
4. **Provider-Agnostic Abstraction:** Unified adapter layer for OpenAI, Gemini, Anthropic, DeepSeek, OpenRouter, Ollama, LM Studio, and OpenAI-compatible servers.
5. **Emergency Interrupts:** Double-tap `Esc` killswitch and physical mouse/keyboard takeover detection that distinguishes synthetic vs. physical input.
6. **Diagnostic `doctor` Command:** Plain-language health verification across runtime, permissions, providers, audio, and OS backends.

---

## 3. Bugs, Duplications, and Architectural Gaps Found

| ID | Location | Severity | Finding | Resolution |
|---|---|---|---|---|
| AUD-01 | `app/commands.js:356` & `app/window-control.js` | **Critical** | Hardcoded 11-app dictionary caused fatal `Error("Unsupported window target")` for WhatsApp, Canva, Photoshop, Electron apps, UWP apps, etc. | Expanded app table + dynamic process/title window matcher + UIA → foreground `SendInput` fallback pipeline. |
| AUD-02 | `app/sara-commands.js:117,124` | **High** | Unconditional `.toWellFormed()` call threw `TypeError` on Node < 20 (6/11 tests in `test/sara.test.js` failed on Node 18). | Added `safeWellFormed()` compatibility helper; all `sara.test.js` tests now pass. |
| AUD-03 | `test/sara-chat.test.js:45` | **Low** | Stale regex assertion expected `/Google Gemini API key/i`, while `sara-chat.js` correctly reports multi-provider missing key message. | Documented; preserved multi-provider error message in `sara-chat.js`. |
| AUD-04 | Root ↔ `components/sara-brain/` | **High** | No unified modular Python agent package or Electron↔Python bridge. | Created modular root architecture (`config/`, `brain/`, `executor/`, `vision/`, `voice/`, `media/`, `automation/`, `integrations/`, `ui/`, `system/`) + `app/sara-brain-bridge.js`. |
| AUD-05 | Drawing & Canvas Engine | **High** | `components/sara-brain/src/sara/draw.py` only drew overlay annotations; no Catmull-Rom/Bezier `draw_path` or parametric `draw_shape` (Heart, Star, Spiral, etc.) for real canvases. | Built `media/drawing_engine.py` with spline smoothing, parametric shapes, canvas boundary clamping, and safe mouse release on cancel. |
| AUD-06 | Media Editing | **High** | No Pillow/OpenCV image editing engine; FFmpeg video editing only partially covered in Node. | Built full `media/image_engine.py`, `media/video_engine.py`, `media/ffmpeg_manager.py`, and `media/export_manager.py`. |
| AUD-07 | Persistent Task State & Permissions | **High** | No SQLite persistent workflow ledger or 3-tier (Normal / Sensitive / Restricted) action permission gate + safe shell executor. | Built `automation/task_state.py` (SQLite), `automation/workflow_engine.py`, `automation/powershell.py`, and `executor/permissions.py`. |
| AUD-08 | Windows Stability & Shutdown | **High** | Missing centralized Windows named mutex (`Global\SARA_Desktop_Agent_Mutex`), Windows Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), and bounded 2-second `shutdown_cleanly()`. | Built `system/single_instance.py`, `system/job_object.py`, `system/process_manager.py`, and `system/lifecycle.py`. |
| AUD-09 | DPI Coordinate Calibration | **High** | Missing centralized `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)` + `map_image_to_screen()` handling multi-monitor negative offsets, 100–200% scaling, cropping, and rotation. | Built `vision/coordinate_mapper.py`. |
