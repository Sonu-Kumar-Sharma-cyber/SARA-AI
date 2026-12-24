# SARA v2.0 Architecture

SARA v2.0 preserves the existing Electron desktop shell (`app/`) and integrates a modular Python autonomous agent engine (`sara.py`, `main.py`) connected via `app/sara-brain-bridge.js`, incorporating streaming planner/executor architecture from `open-skydive`.

## Module Overview
- `config/`: Settings loader, provider registry definitions, keyboard shortcuts, and secret masking.
- `brain/`: Zero-LLM `FastRouter` (<1 ms), `classify_task` Tier 1/2/3 router, `StreamingPlanner`, and multi-provider `FailoverRouter` (OpenAI, Gemini, Anthropic, DeepSeek, OpenRouter, Ollama, LM Studio, OpenAI-compatible).
- `executor/`: Incremental `StreamingCommandParser` (18 validated JSON commands), 3-category `PermissionGate` (Normal/Sensitive/Restricted), `CancellationController` (Esc×2 & physical-input isolation), `WindowsInputBackend` (Win32 `SendInput`), `WindowManager` (UIA → foreground fallback + elevation guard), and `AppLauncher`.
- `vision/`: Per-Monitor V2 DPI `coordinate_mapper` (`map_image_to_screen`), perceptual dHash `ChangeDetector`, `ScreenCapturer`, `ScreenshotHistory`, `SetOfMarkOverlay`, and `GroundingEngine`.
- `media/`: Catmull-Rom spline `DrawingEngine` (9 built-in parametric shapes + 8 canvas profiles), Pillow/OpenCV `ImageEngine`, and FFmpeg `VideoEngine`.
- `automation/`: SQLite `TaskStateStore`, Plan→Execute→Verify `WorkflowEngine` (resume without repeating completed destructive steps), `TaskManager` (exclusive desktop-input lock), `SafeFilesystem`, and `ControlledShellExecutor`.
- `integrations/`: `BrowserController` and 24 testable `ApplicationProfile` definitions.
- `voice/`: Wake word (`Hey SARA` / `Hey Sarah` / Hindi), Hindi/English/Hinglish STT detection, interruptible ElevenLabs/local TTS.
- `ui/` & `system/`: Singleton click-through `HudManager`, `SingleInstanceManager` (`Global\SARA_Desktop_Agent_Mutex`), `WindowsJobObject` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), 16-step `LifecycleManager` (`shutdown_cleanly()`), secret-redacting logger, and `doctor`.
