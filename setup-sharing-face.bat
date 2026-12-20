@echo off
cd /d "%~dp0"
echo Optional Sharing Face Detection setup. Requires internet once.
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" -c "import cv2; print(cv2.__version__)" >nul 2>&1
if not errorlevel 1 goto ready
".venv\Scripts\python.exe" -m pip install --no-deps "opencv-python-headless==4.10.0.84"
if errorlevel 1 goto fail
:ready
".venv\Scripts\python.exe" -c "import cv2; print('OpenCV Ready',cv2.__version__)"
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Face detector setup failed. Sharing continues with conservative center zoom.
pause
exit /b 1
