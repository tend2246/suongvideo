@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chưa cài. Chạy CAI_DAT.bat trước.
  pause
  exit /b 1
)
title Xưởng Dựng
if exist "..\.venv\media-tools\ffmpeg\binaries\bin\ffprobe.exe" set "PATH=%PATH%;%~dp0..\.venv\media-tools\ffmpeg\binaries\bin"
".venv\Scripts\python.exe" chay.py %*
if errorlevel 1 pause
