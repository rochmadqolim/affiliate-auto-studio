@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Virtual environment tidak ditemukan. Jalankan setup.bat terlebih dahulu.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -m backend.launch %*
if errorlevel 1 (
 echo Gagal menjalankan Studio. Periksa pesan di atas.
 pause
 exit /b 1
)
endlocal
