@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chưa cài. Chạy CAI_DAT.bat trước.
  pause
  exit /b 1
)
title Xưởng Dựng
".venv\Scripts\python.exe" chay.py %*
if errorlevel 1 pause
