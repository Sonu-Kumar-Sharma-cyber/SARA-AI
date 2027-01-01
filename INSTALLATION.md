# Installing SARA v2.0

## Prerequisites (Windows 10 / 11 64-bit)
1. **Python 3.11+** (64-bit) with `pip` on `PATH`.
2. **Node.js 22.13+** (for the SARA Electron glass desktop shell).
3. **FFmpeg** (for local video editing):
   ```powershell
   winget install Gyan.FFmpeg
   ```

## Quick Install from Source
```powershell
cd sara
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
npm install
```

## Verify Installation
```powershell
python main.py doctor
```

## Optional Local Voice / Media Extras
- Local microphone & Faster-Whisper STT: `pip install sounddevice faster-whisper`
- Local background removal: `pip install rembg`

## Building Standalone Windows EXE & Installer
Run on Windows 10/11:
```powershell
build\build_windows.bat
```
