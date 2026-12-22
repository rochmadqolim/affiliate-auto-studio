@echo off
setlocal
cd /d "%~dp0"
echo =======================================
echo Affiliate Auto Studio - One-time setup
echo =======================================
set "PY=py -3.14"
%PY% -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14)" >nul 2>&1
if errorlevel 1 (
  set "PY=python"
  python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14)" >nul 2>&1
  if errorlevel 1 (
    echo Python 3.10-3.14 diperlukan. Rekomendasi: Python 3.14.
    echo winget install -e --id Python.Python.3.14
    goto :fail
  )
)
where node >nul 2>&1
if errorlevel 1 (
  echo Node.js belum terpasang. Instal Node.js LTS dari nodejs.org.
  goto :fail
)
node -e "if(Number(process.versions.node.split('.')[0])<20)process.exit(1)"
if errorlevel 1 (
  echo Gunakan Node.js 22 atau 24 LTS.
  goto :fail
)
where npm >nul 2>&1
if errorlevel 1 goto :fail
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo FFmpeg belum tersedia. Jalankan: winget install -e --id Gyan.FFmpeg
  echo Buka terminal baru setelah instalasi dan ulangi setup.
  goto :fail
)
where ffprobe >nul 2>&1
if errorlevel 1 (
  echo ffprobe tidak tersedia. Instal FFmpeg full build.
  goto :fail
)
ffmpeg -hide_banner -filters | findstr /C:" ass " >nul
if errorlevel 1 (
  echo FFmpeg tidak memiliki filter ass. Gunakan build lengkap dengan libass.
  goto :fail
)
ffmpeg -hide_banner -encoders | findstr /C:"libx264" >nul
if errorlevel 1 (
  echo FFmpeg tidak memiliki encoder libx264.
  goto :fail
)
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 goto :fail
)  
pushd frontend
call npm ci --no-audit --no-fund
if errorlevel 1 (popd & goto :fail)
call npm run build
if errorlevel 1 (popd & goto :fail)
popd
echo.
echo Download model Whisper? Small-ID INT8 disarankan untuk Bahasa Indonesia.
choice /C YN /M "Download model small-id sekarang"
if errorlevel 2 goto :done
call download-model.bat small-id
if errorlevel 1 goto :fail
:done
echo Setup selesai. Jalankan start.bat.
pause
exit /b 0
:fail
echo Setup belum selesai. Periksa pesan error di atas.
pause
exit /b 1

