# Configuring SARA v2.0

1. Copy `.env.example` to `.env` in the SARA project root.
2. Fill in only the providers you intend to use:
   - `GEMINI_API_KEY` (Google Gemini — default `gemini-2.5-flash`)
   - `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`
   - Local endpoints: `OLLAMA_BASE_URL` (`http://127.0.0.1:11434/v1`), `LMSTUDIO_BASE_URL` (`http://127.0.0.1:1234/v1`)
   - Personal voice: `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`
3. **Windows Credential Manager:** SARA automatically checks OS Credential Manager (`keyring` service `SARA_Desktop_Agent`) and Electron `safeStorage`. API keys are always masked in logs and UI output.
4. **Failover Order:** Configure `SARA_FALLBACK_PROVIDERS=openai,openrouter,ollama`. If a fallback changes capabilities (such as vision support), SARA discloses the change explicitly.
5. **Safety & Shortcuts:**
   - `SARA_EXECUTION_MODE=drive` (`drive`, `guide`, or `dry-run`)
   - `SARA_ESC_ABORT_INTERVAL_MS=600` (press `Esc` twice within 600 ms to abort)
   - `SARA_EMERGENCY_HOTKEY=CTRL+SHIFT+ESC`
