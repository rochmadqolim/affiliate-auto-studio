@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Jalankan setup.bat terlebih dahulu.
  pause
  exit /b 1
)
if not exist "frontend\dist\index.html" (
  echo Frontend belum dibangun. Jalankan setup.bat.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m backend.launch
pause
