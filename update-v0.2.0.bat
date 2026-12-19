@echo off
setlocal
cd /d "%~dp0"
echo Affiliate Auto Studio v0.2.0 - patch dependency update
if not exist ".venv\Scripts\python.exe" (
  echo Existing v0.1.3 virtual environment not found. Install v0.1.3 first.
  goto :fail
)
".venv\Scripts\python.exe" -m pip install "Pillow>=11,<14" "numpy>=1.26,<3"
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -c "import PIL,numpy;from backend.main import app;print('OK:',app.version)"
if errorlevel 1 goto :fail
if not exist "frontend\dist\index.html" goto :fail
echo.
echo Update completed. Run start.bat. No model download required.
pause
exit /b 0
:fail
echo Update failed. Check error above. Do not delete projects, models or output.
pause
exit /b 1
