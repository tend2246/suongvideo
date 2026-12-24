@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PATH=%CD%\.venv\media-tools\ffmpeg\binaries\bin;%CD%\.venv\Scripts;%PATH%"
if not exist ".venv\Scripts\python.exe" (
  echo Hay chay CAI_DAT.bat truoc.
  pause
  exit /b 2
)
if "%~1"=="" (
  python -X utf8 -m src.orchestrator effects quick
) else (
  python -X utf8 -m src.orchestrator effects quick --input "%~f1"
)
set "result=%errorlevel%"
if "%result%"=="3" echo Ban nhap can duyet. Neu chua co video, xem summary.json.
pause
exit /b %result%
