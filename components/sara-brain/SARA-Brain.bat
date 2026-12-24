@echo off
title SARA Brain
cd /d "%~dp0"
if not exist ".venv\Scripts\sara.exe" (
  echo Pehli baar setup ho raha hai...
  py -3 -m venv .venv || goto :fail
  ".venv\Scripts\python.exe" -m pip install -e . || goto :fail
)
if "%GEMINI_API_KEY%"=="" set /p GEMINI_API_KEY=Gemini API key paste karo: 
set /p TASK=Kya kaam karna hai: 
".venv\Scripts\sara.exe" run --live --provider gemini: --text "%TASK%"
pause
exit /b 0
:fail
echo Setup fail hua. Python 3.12 install karke dobara chalao (python.org).
pause
exit /b 1
