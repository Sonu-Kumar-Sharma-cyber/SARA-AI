# SARA AI

**SARA baat bhi karegi aur kaam bhi kar degi.**

*Personal AI voice companion & high-speed desktop assistant in **Hindi, Hinglish, and English** — powered by **Google Gemini Live**, **Multi-API Chat**, and **ElevenLabs Personal Voice**.*

</div>



https://github.com/user-attachments/assets/55fe7f0b-d3c0-4d06-82ac-53ced914374f



---

## Key Features

- **Real-Time Live Voice (Gemini Live)** — Speak naturally in Hindi, Hinglish, or English and hear SARA respond live with low-latency 24kHz audio and instant barge-in interruption.
- **Multi-API Conversational Companion** — Chat in the **Talk to SARA** tab using your own **Google Gemini** (`gemini-2.5-flash`, `gemini-2.5-pro`), **OpenAI**, **OpenRouter**, or **DeepSeek** API key.
- **ElevenLabs Personal Voice + Free Fallback** — Connect your ElevenLabs API key and personal/cloned Voice ID (`eleven_multilingual_v2` / `eleven_flash_v2_5`), with automatic fallback to Premade or Windows system voice if quota limits apply.
- **Fast Desktop Control & Automation** — Open apps, search Google/YouTube, type, scroll, click UI elements, and automate multi-step workflows hands-free.
- **Hands-Free Wake Word** — Say **"Hey SARA"**, **"Hi SARA"**, **"Hello SARA"**, or **"Okay SARA"** on Windows to wake SARA instantly.
- **Local-First Privacy** — API keys stay encrypted on your machine using OS-level `safeStorage` and are only sent directly to your configured AI providers.

---

## Download Prebuilt Installers

Download the latest ready-to-run build from [GitHub Releases](https://github.com/Sonu-Kumar-Sharma-cyber/SARA-AI/releases/latest):

| Platform | Recommended Download | Portable / Archive |
| :--- | :--- | :--- |
| **Windows (x64)** | `SARA-Windows-Setup.exe` | `SARA-Windows-Portable.zip` |
| **macOS (Apple Silicon)** | `SARA-Mac-AppleSilicon.dmg` | `SARA-*-mac-arm64.zip` |

---

## Prerequisites & Requirements

| Tool | Minimum Version | Purpose |
| :--- | :--- | :--- |
| **Node.js** | `22.13+` | Electron desktop app & runtime |
| **Python** | `3.11+` | AI backend, automation, vision & voice modules |
| **FFmpeg** | Latest | Audio/video processing & SARA Studio |
| **Git** | Latest | Cloning and updating the repository |

---

## Full Setup Guide (Windows)

### 1. Clone the repository

```powershell
git clone [https://github.com/Sonu-Kumar-Sharma-cyber/SARA-AI.git](https://github.com/Sonu-Kumar-Sharma-cyber/SARA-AI.git)
cd SARA-AI
```

### 2. Create & activate Python virtual environment

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install Python & Node.js dependencies

```powershell
pip install -r requirements.txt
npm install
```

### 4. Install FFmpeg (for Audio & Studio features)

```powershell
winget install Gyan.FFmpeg
```

*(Restart your terminal after installing FFmpeg so it is added to `PATH`.)*

### 5. Install Optional Local Voice Engine (Faster Offline STT & Mic Streaming)

```powershell
pip install sounddevice faster-whisper
```

### 6. Start SARA

```powershell
npm start
```

---

## Configure Your API Keys

1. Open SARA and go to **Connections → SARA AI & Personal Voice APIs**.
2. Paste your **Google Gemini API Key** from [Google AI Studio](https://aistudio.google.com/apikey) (default chat model: `gemini-2.5-flash`; live voice auto-selects a supported Gemini Live model).
3. *(Optional)* Paste your **ElevenLabs API Key** from [ElevenLabs](https://elevenlabs.io/app/settings/api-keys) and choose a Voice ID via **Load my voices**.
4. Click **Save API Settings** and press **Test SARA's Voice** to verify playback.

### Environment Variables (Optional)

```powershell
$env:GEMINI_API_KEY="your-gemini-api-key"
$env:ELEVENLABS_API_KEY="your-elevenlabs-api-key"
```

---

## Development & Build Commands

```powershell
npm start                      # Launch SARA in development mode
npm test                       # Run unit tests
python main.py doctor          # Verify Python environment & diagnostics
npx electron-builder --win     # Build Windows installer (.exe) into dist/
```

---

<div align="center">

<sub>Built & customized by **Sonu Kumar Sharma** · Released under the [MIT License](LICENSE).</sub>

</div>
