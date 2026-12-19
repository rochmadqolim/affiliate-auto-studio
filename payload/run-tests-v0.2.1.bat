@echo off
setlocal
cd /d "%~dp0"
set AAS_FFMPEG_THREADS=2
for %%T in (test_visuals test_v021 test_motion test_asr_upgrade test_pipeline) do (
  ".venv\Scripts\python.exe" -m unittest tests.%%T
  if errorlevel 1 goto :fail
)
echo Tests passed (optional model inference may be skipped).
pause
exit /b 0
:fail
echo Test failed. See output above.
pause
exit /b 1
