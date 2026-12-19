@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Jalankan setup.bat terlebih dahulu.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m tests.test_pipeline
set "RC=%errorlevel%"
pause
exit /b %RC%
