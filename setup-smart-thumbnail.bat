@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Virtual environment missing.
 pause
 exit /b 1
)
echo Download U2-Net Standard and OCR models once. Internet required.
echo Install Tesseract 5 separately and add it to PATH if needed.
".venv\Scripts\python.exe" "tools\setup_smart_thumbnail.py"
if errorlevel 1 echo Setup incomplete. Check error above.
pause
