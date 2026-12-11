@echo off
chcp 65001 >nul
echo Smart Video Factory - Tai 100 video/ngay, dong ZIP va day len Google Drive (suongvideo)
echo.
set "FIRST=%~1"
if "%FIRST%"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\colab_windows.ps1" -Top 100
) else if "%FIRST:~0,1%"=="-" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\colab_windows.ps1" %*
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\colab_windows.ps1" -Top %*
)
echo.
pause
