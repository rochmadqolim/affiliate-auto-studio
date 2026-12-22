@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Jalankan setup.bat terlebih dahulu.
  exit /b 1
)
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=small-id"
echo Internet diperlukan hanya untuk download model satu kali.
set HF_HUB_OFFLINE=
set TRANSFORMERS_OFFLINE=
".venv\Scripts\python.exe" -m engine.download_model --size "%MODEL%"
if errorlevel 1 exit /b 1
exit /b 0
