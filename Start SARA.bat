@echo off
title SARA
set "SARA_DIR=%~dp0"
if not exist "%SARA_DIR%package.json" (
  if exist "C:\Users\pc\Downloads\sara\package.json" (
    set "SARA_DIR=C:\Users\pc\Downloads\sara\"
  ) else (
    echo SARA folder nahi mila! Is file ko apne sara folder mein rakh kar double-click karo.
    pause
    exit /b 1
  )
)

if /I "%~1"=="--admin" (
  echo Requesting Administrator elevation via Windows UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b 0
)

cd /d "%SARA_DIR%"

if not exist "node_modules\electron" (
  echo Dependencies install ho rahi hain, thoda wait karo...
  call npm install
  if errorlevel 1 (
    echo npm install fail ho gaya!
    pause
    exit /b 1
  )
)

if exist "node_modules\electron\dist\electron.exe" (
  start "" "node_modules\electron\dist\electron.exe" . --disable-renderer-backgrounding --enable-gpu-rasterization
  exit /b 0
)

call npm start
