@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment belum tersedia.
  exit /b 1
)
".venv\Scripts\python.exe" -m engine.benchmark_asr %*
exit /b %errorlevel%
