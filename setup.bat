@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto :existing
if exist ".venv" goto :broken
rem Prefer Python 3.12 for a fresh setup; keep existing compatible interpreters.
set "PY=py -3.12"
%PY% -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14)" >nul 2>&1
if not errorlevel 1 goto :run
set "PY=python"
%PY% -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14)" >nul 2>&1
if not errorlevel 1 goto :run
for %%V in (3.14 3.13 3.11 3.10) do (
  py -%%V -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14)" >nul 2>&1
  if not errorlevel 1 (
    set "PY=py -%%V"
    goto :run
  )
)
echo Python 3.10-3.14 diperlukan. Rekomendasi instalasi baru: Python 3.12 64-bit.
echo Instal Python dari python.org, buka terminal baru, lalu ulangi setup.
exit /b 1
:broken
echo Environment .venv tidak lengkap. Hentikan Studio dan pindahkan .venv ke folder cadangan secara manual, lalu ulangi setup.
exit /b 1
:existing
set "PY=.venv\Scripts\python.exe"
%PY% -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14) and sys.prefix != sys.base_prefix" >nul 2>&1
if errorlevel 1 goto :broken
:run
%PY% -m tools.first_run_setup %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Setup belum selesai. Periksa pesan di atas; ulangi setelah masalah diperbaiki.
exit /b %RC%
