# SARA Unified Architecture & Decision Record (`com.sara.desktop`)

## Architecture Decision Record (ADR-001): Unified Electron + Python Hybrid Shell
- **Decision:** Select ONE unified Electron (Node.js) desktop shell paired with ONE lazy-started Python 3 autonomous engine (`main.py bridge`), rather than running ITACHI's C#/.NET 10 suite alongside Opensky's Electron app.
- **Why:**
  1. Target owner hardware is **Intel Core i3-5005U, 8 GB RAM, Intel HD Graphics 5500, Windows 10 Pro 64-bit**. Running two desktop runtimes (.NET 10 + Electron) would waste 400–600 MB RAM and duplicate voice/window hooks.
  2. Opensky v0.9.21 already delivers battle-tested Electron frameless windows, Gemini Live WebSocket audio streaming, screen targeting, and `windows-memory.js` working-set pinning.
  3. ITACHI's strongest engineering assets — `Guardian` (4-tier risk matrix, taint safety, single-use expiring approvals, SHA-256 hash-chained ledger) and `Planner` (working-time & deadline back-scheduling) — are pure algorithmic core services that port cleanly into Python (`sara/guardian/sara_guardian_core.py` & `sara/planning/sara_planner.py`) with zero .NET overhead.

## Unified Subsystems
- **SARA CORTEX (`app/main.js`, `app/sara-turbo.js`, `sara/hyperspeed/`):** Dual-path execution — `<5 ms` deterministic local Fast Path (English, Hinglish, Devanagari) + Deep Path multi-provider reasoning with 18s watchdog timeout.
- **SARA BRAIN (`app/gemini.js`, `app/providers.js`, `app/openrouter.js`, `app/openai.js`):** Gemini Live primary + OpenRouter/Groq/Ollama/OpenAI-compatible failover.
- **SARA GUARDIAN (`sara/guardian/sara_guardian_core.py`, `app/permissions.js`):** Centralized 4-tier risk gate (`read`, `reversible`, `consequential`, `irreversible`), external prompt-injection blocking, taint propagation, single-use SHA-256 argument-bound approvals, tamper-evident ledger, and owner-only Emergency Stop (`Esc`).
- **SARA PLANNER & MEMORY (`sara/planning/sara_planner.py`, `sara/memory/`):** Routine-aware deadline back-scheduling + SQLite FTS5 persistent memory.
- **SARA AVIE (`app/sara.html`, `app/sara-v4-motion.css`, `app/bar.html`, `app/overlay.html`):** Cosmic Neon Dark & Light Pink Sakura Glassmorphism Dashboard + Floating Dynamic Island Pill (`Ctrl+Space`) + always-glowing mouse pointer overlay.
