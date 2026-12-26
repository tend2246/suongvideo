@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chạy CAI_DAT.bat trước.
  pause
  exit /b 1
)
if exist "..\.venv\media-tools\ffmpeg\binaries\bin\ffprobe.exe" set "PATH=%PATH%;%~dp0..\.venv\media-tools\ffmpeg\binaries\bin"
if "%~1"=="" (
  echo Kéo một file ZIP tách lớp vào AUTO_EDIT.bat hoặc chạy AUTO_EDIT.bat "duong-dan.zip"
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m xuong.auto_xuat %*
set "RESULT=%ERRORLEVEL%"
if not defined XUONG_KHONG_DUNG pause
exit /b %RESULT%
