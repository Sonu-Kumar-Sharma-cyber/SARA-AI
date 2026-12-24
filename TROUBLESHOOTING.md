# SARA v2.0 Troubleshooting

1. **Run Diagnostics First:**
   ```powershell
   python main.py doctor
   ```
2. **Missing API Key:** Add `GEMINI_API_KEY` (or another configured provider key) in `.env` or the SARA Connections tab.
3. **FFmpeg Not Installed:** Run `winget install Gyan.FFmpeg` and open a new terminal.
4. **Cannot Control an Administrator Window (Task Manager, Elevated Terminal):** Windows UIPI blocks standard-privilege input to elevated windows. SARA intentionally does not bypass UAC; restart SARA as Administrator only when needed.
5. **Second SARA Window Won't Open:** SARA enforces a single instance (`Global\SARA_Desktop_Agent_Mutex`) and focuses the existing window instead of spawning duplicates.
6. **Node.js Version Warning:** Electron UI recommends Node 22.13+, though `app/sara-commands.js` now includes a Node 18 compatibility fallback.
