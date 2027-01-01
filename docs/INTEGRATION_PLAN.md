# SARA Integration Plan

This plan defines the staged integration of `open-skydive` architectural patterns and the full Windows Autonomous Agent upgrade into the existing SARA project while preserving SARA's branding, Electron UI, Hindi/English/Hinglish support, and Gemini + ElevenLabs personal voice capabilities.

## Stage 1 — Project Safety & Existing Bug Fixes
- Preserve full backup of original repository and keep all existing `app/`, `assets/`, `components/sara-brain/`, and `test/` files intact.
- Fix `Unsupported window target` in `app/commands.js` and `app/window-control.js`.
- Fix `toWellFormed` compatibility in `app/sara-commands.js`.
- Add `.env.example` and `requirements.txt` with zero hardcoded secrets.

## Stage 2 — Core Stability (`config/`, `system/`, `ui/`)
- Central configuration loader (`config/settings.py`, `config/providers.py`, `config/shortcuts.py`) with `.env` + Windows Credential Manager support and secret masking.
- Redacting structured logger (`system/logging.py`).
- Single-instance manager (`system/single_instance.py`) using `Global\SARA_Desktop_Agent_Mutex` + local IPC focus signaling.
- Windows Job Object (`system/job_object.py`) with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`.
- Centralized 16-step `shutdown_cleanly()` with 2-second watchdog (`system/lifecycle.py`, `system/process_manager.py`).
- Singleton HUD manager (`ui/hud.py`) with click-through automation state, notifications, tray, and Apple-inspired glass theme (`ui/theme.py`).
- Comprehensive `doctor` diagnostics & safe repair guide (`system/diagnostics.py`).

## Stage 3 — Computer Control & Vision (`vision/`, `executor/`)
- Per-Monitor V2 DPI awareness & centralized `map_image_to_screen()` (`vision/coordinate_mapper.py`).
- Change-gated screenshot capture with perceptual hashing, frame-diff gating, ROI, HUD exclusion, and ring buffer (`vision/screen_capture.py`, `vision/change_detection.py`, `vision/screenshot_history.py`).
- Hybrid visual grounding: UIA → verified control → Set-of-Mark → OCR/CV → calibrated pixels (`vision/element_detection.py`, `vision/screen_grounding.py`).
- Win32 `SendInput` backend (`executor/windows_input.py`), smart window targeting with UIA → foreground fallback + elevated-window detection (`executor/window_manager.py`), and universal app launcher (`executor/app_launcher.py`).
- 3-category permission system (`executor/permissions.py`), emergency `Esc`×2 & physical-input interrupt cancellation (`executor/cancellation.py`), and post-action verification (`executor/verification.py`).

## Stage 4 — Streaming AI Brain (`brain/`)
- Incremental streaming JSON command parser (`executor/command_parser.py`) supporting all 18 protocol commands, split chunks, escaped strings, newlines, Unicode/Hindi, and deduplication.
- Deterministic fast-path router (`brain/fast_router.py`) and Tier 1/2/3 task classifier (`brain/reasoning.py`).
- Multi-provider registry & failover (`brain/providers/`) supporting OpenAI, Gemini, Anthropic, DeepSeek, OpenRouter, Ollama, LM Studio, and OpenAI-compatible endpoints.
- Streaming planner (`brain/planner.py`, `brain/streaming.py`), conversation context (`brain/context.py`), and memory (`brain/memory.py`).

## Stage 5 — Media, Drawing, Orchestration & App Profiles (`media/`, `automation/`, `integrations/`, `voice/`)
- Smooth spline `draw_path` & parametric `draw_shape` (Heart, Circle, Star, Arrow, Rectangle, Triangle, Spiral, Polygon, Freehand) with canvas profiles (`media/drawing_engine.py`).
- Real Pillow/OpenCV image editing (`media/image_engine.py`) and real FFmpeg video editing (`media/video_engine.py`, `media/ffmpeg_manager.py`, `media/export_manager.py`).
- SQLite persistent task state (`automation/task_state.py`), Plan→Execute→Verify workflow engine (`automation/workflow_engine.py`), controlled multitasking scheduler (`automation/task_manager.py`), safe filesystem (`automation/filesystem.py`), and controlled shell executor (`automation/powershell.py`).
- 24 testable application profiles (`integrations/application_profiles/`) and browser controller (`integrations/browser.py`).
- Voice subsystem (`voice/`: wake word, Hindi/English/Hinglish STT adapters, ElevenLabs/local TTS, VAD, session lifecycle) + Electron↔Python bridge (`app/sara-brain-bridge.js`).

## Stage 6 — Verification, Documentation & Packaging
- Automated unit & integration tests across all modules (`tests/`) plus real latency benchmarks.
- Honest acceptance matrix (`TEST_REPORT.md`) marking Windows-only GUI/Win32 tests and native `.exe` compilation as `BLOCKED` on Linux.
- Complete documentation set (`README.md`, `INSTALLATION.md`, `CONFIGURATION.md`, `ARCHITECTURE.md`, `USER_GUIDE.md`, `TROUBLESHOOTING.md`, `TEST_REPORT.md`, `RELEASE_NOTES.md`, `docs/IMPLEMENTATION_STATUS.md`).
- PyInstaller spec (`build/sara.spec`), Windows build script (`build/build_windows.bat`), and portable release ZIP archive.
