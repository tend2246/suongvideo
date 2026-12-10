@echo off
chcp 65001 >nul
echo Cai dat Smart Video Factory v3.6 - kiem tra va cai phan con thieu.
echo Cac buoc nang hoac can quyen admin se hoi truoc.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install_windows.ps1"
echo.
pause
