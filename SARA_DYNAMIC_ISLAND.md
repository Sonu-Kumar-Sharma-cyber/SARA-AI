# SARA Dynamic Island (`app/bar.html`, `app/bar.css`, `app/bar.js`)
- **Global Shortcut:** `Ctrl + Space` toggles/focuses the floating pill.
- **Shared Core:** Communicates directly with `app/main.js` over Electron IPC (`command`, `stop`, `sara:open-home`), sharing the exact same Fast Path, Gemini Live session, Guardian, and Memory as the main Dashboard.
- **States:** Idle (`Ready`), Listening (`listening` class + waveform), Processing/Executing (`busy` class + Stop button), Error/Approval sheet.
- **Sparkle (`✦`) Button:** Opens the main SARA Glassmorphism Dashboard (`sara:open-home`).
