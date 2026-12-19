@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto :fail
".venv\Scripts\python.exe" -m unittest tests.test_visuals -v
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m unittest tests.test_motion -v
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m unittest tests.test_pipeline -v
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m unittest tests.test_asr_upgrade -v
if errorlevel 1 goto :fail
pushd frontend
call npm run build
if errorlevel 1 (popd & goto :fail)
popd
echo All tests completed.
pause
exit /b 0
:fail
echo Test failed. Read logs above.
pause
exit /b 1
