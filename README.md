<div align="center">

<img src="https://github.com/user-attachments/assets/a1be8198-90e0-424e-ad12-b82d1008a3c7" width="128" alt="SARA logo" />

# SARA

**Bolo. SARA baat bhi karegi aur kaam bhi kar degi.**

Personal AI voice companion & desktop assistant in **Hindi, English, and Hinglish** — powered by your own **Google Gemini API** and **ElevenLabs Personal Voice API**.

</div>

## What SARA can do

- 💬 **Talk to SARA like a real AI.** Open the **Talk to SARA** tab to have natural multi-turn conversations in Hindi, Hinglish, or English powered by your own **Google Gemini API key** (`gemini-2.5-flash`, `gemini-2.5-pro`, or `gemini-2.0-flash`).
- 🗣️ **Your ElevenLabs Personal Voice.** Paste your **ElevenLabs API key** and **personal / cloned Voice ID** (or click **Load my voices** to pick from your ElevenLabs account). SARA speaks replies in your chosen voice using `eleven_multilingual_v2` or `eleven_flash_v2_5`.
- 🎙️ **Hands-free wake word.** Say **"Hey SARA"**, **"Hi SARA"**, **"Hello SARA"**, or **"Okay SARA"** on Windows to wake SARA and run commands or start live voice.
- 👀 **Desktop control.** Ask SARA to open apps, search YouTube/Google, scroll pages, type notes, or click buttons on screen while keeping your hands free.
- 🔒 **Keys stay on your computer.** Both your Gemini API key and ElevenLabs API key are encrypted with your operating system's secure storage (`safeStorage`) and never leave your machine except to talk directly to Google Gemini / ElevenLabs.

## Quick setup (Gemini + ElevenLabs Personal Voice)

1. **Install & start SARA:**
   ```bash
   npm install
   npm start
   ```
   *(Requires [Node.js 22.13+](https://nodejs.org).)*

2. **Add your API keys inside SARA:**
   - Open the **Connections** tab → **SARA AI & Personal Voice APIs**.
   - Paste your **Google Gemini API Key** (from [Google AI Studio](https://aistudio.google.com/apikey)) and pick a Gemini model (default: `gemini-2.5-flash`).
   - Paste your **ElevenLabs API Key** (from [ElevenLabs](https://elevenlabs.io/app/settings/api-keys)).
   - Paste your **Personal / Cloned Voice ID**, or click **Load my voices** to pick any personal voice from your ElevenLabs account.
   - Click **Save API Settings** and then **Test SARA's Voice** to hear SARA speak immediately.

3. **Start talking:**
   - Open the **Talk to SARA** tab to chat by text or voice — SARA replies via Gemini and speaks aloud in your ElevenLabs personal voice.
   - Or use the **Home** tab / **"Hey SARA"** for hands-free desktop commands.

### Environment variables (optional)

You can also supply keys via environment variables instead of saving them in the UI:

```bash
export GEMINI_API_KEY="your-gemini-api-key"
export ELEVENLABS_API_KEY="your-elevenlabs-api-key"
```

## Build from source

```bash
npm install
npm start                    # run SARA in development
npm test                     # run unit tests
npx electron-builder --win   # build Windows installer into dist/
```

---

<sub>Based on the open-source [SARA](https://github.com/sara-ai/sara) project, customized as **SARA** with Google Gemini conversational AI and ElevenLabs personal voice support. Released under the [MIT License](LICENSE).</sub>
