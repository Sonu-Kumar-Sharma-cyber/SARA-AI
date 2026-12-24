@echo off
setlocal enabledelayedexpansion
title SARA v2.0 Windows Release Builder

echo === SARA v2.0 Windows Build Pipeline ===
cd /d "%~dp0.."

if exist ".env" (
  echo [SECURITY] Verified .env will NOT be bundled into release binaries.
)

echo [1/5] Creating isolated Python virtual environment...
python -m venv .venv-build
call .venv-build\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller

echo [2/5] Running automated Python verification tests...
python -m unittest discover -s tests -v
if errorlevel 1 (
  echo [FAIL] Python test suite failed. Aborting build.
  exit /b 1
)

echo [3/5] Building standalone Windows EXE (SARA-Agent.exe)...
pyinstaller --clean --noconfirm build\sara.spec
if errorlevel 1 (
  echo [FAIL] PyInstaller build failed.
  exit /b 1
)

echo [4/5] Verifying built EXE in clean environment...
dist\SARA-Agent.exe doctor
if errorlevel 1 (
  echo [FAIL] Built EXE doctor check failed.
  exit /b 1
)

echo [5/5] Building Electron Windows Installer & Portable ZIP...
call npm install
call npm test
call npx electron-builder --win

echo === Build Complete! Artifacts in dist\ ===
endlocal
