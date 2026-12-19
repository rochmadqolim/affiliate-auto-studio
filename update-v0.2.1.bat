@echo off
setlocal
cd /d "%~dp0"
echo Affiliate Auto Studio v0.2.1
echo Stop server with Ctrl+C before continuing.
set /p "AAS_TARGET=Folder installation (e.g. D:\AffiliateAutoStudio-v0.1.0): "
if not defined AAS_TARGET goto :fail
set "AAS_TARGET=%AAS_TARGET:"=%"
if not exist "%AAS_TARGET%\.venv\Scripts\python.exe" goto :fail
"%AAS_TARGET%\.venv\Scripts\python.exe" "%~dp0install_patch.py" "%AAS_TARGET%"
if errorlevel 1 goto :fail
pause
exit /b 0
:fail
echo Update failed. Check message above. Do not delete project or model folders.
pause
exit /b 1
