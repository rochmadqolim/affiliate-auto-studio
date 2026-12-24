@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Virtual environment tidak ditemukan. Jalankan setup hanya jika perlu.
 pause
 exit /b 1
)
(
 ".venv\Scripts\python.exe" tools\git_update.py update %*
 if errorlevel 1 (
  pause
  exit /b 1
 ) else (
  pause
  exit /b 0
 )
)
