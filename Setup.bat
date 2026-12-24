@echo off
title SARA v6.0 — RTX 5060 GPU Turbo Setup
cd /d "%~dp0"

echo ============================================================
echo   SARA v6.0 RTX 5060 GPU TURBO SETUP
echo ============================================================
echo.

where nvidia-smi >nul 2>&1
if %errorlevel%==0 (
  echo [OK] NVIDIA GPU detected:
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
) else (
  echo [WARN] nvidia-smi not found. Install latest NVIDIA RTX drivers for GPU acceleration.
)

echo.
echo [1/4] Installing core Python + Node dependencies...
pip install -r requirements.txt
if not exist "node_modules\electron" (
  call npm install
)

echo.
echo [2/4] Installing Playwright + Chromium (Fast DOM Browser Agent)...
pip install playwright
playwright install chromium

echo.
echo [3/4] Installing GPU Voice (faster-whisper) + Background Removal (rembg)...
pip install faster-whisper openwakeword piper-tts rembg onnxruntime-gpu

echo.
echo [4/4] Checking FFmpeg (NVENC) and Ollama local GPU models...
where ffmpeg >nul 2>&1
if %errorlevel% neq 0 (
  echo Installing FFmpeg via winget...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
)

where ollama >nul 2>&1
if %errorlevel%==0 (
  echo Pulling fast local GPU model qwen2.5:7b for RTX 5060...
  ollama pull qwen2.5:7b
) else (
  echo [INFO] Ollama not installed. Optional: install from https://ollama.com for offline local GPU AI.
)

echo.
echo Running SARA Health Check...
python main.py doctor
echo.
echo Setup complete! Double-click "Start SARA.bat" to launch SARA v6.0 RTX Edition.
pause
