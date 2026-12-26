@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Cài Xưởng Dựng ===
if exist "..\.venv\media-tools\ffmpeg\binaries\bin\ffprobe.exe" set "PATH=%PATH%;%~dp0..\.venv\media-tools\ffmpeg\binaries\bin"

where python >nul 2>nul || (echo Máy chưa có Python. Cài từ https://www.python.org/downloads/ rồi chạy lại. & goto loi)
where git >nul 2>nul || (echo Máy chưa có Git. Cài từ https://git-scm.com/download/win rồi chạy lại. & goto loi)
where node >nul 2>nul || (echo Máy chưa có Node.js. Cài bản LTS từ https://nodejs.org rồi chạy lại. & goto loi)
where ffmpeg >nul 2>nul || (echo Máy chưa có ffmpeg. Mở PowerShell, chạy: winget install Gyan.FFmpeg rồi mở lại cửa sổ này. & goto loi)

if not exist ".venv\Scripts\python.exe" (
  echo Tạo môi trường Python...
  python -m venv .venv || goto loi
)
echo Cài thư viện...
".venv\Scripts\python.exe" -m ensurepip -q >nul 2>nul
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto loi

if exist "editor_dist\index.html" if exist "editor_src\apps\web\node_modules\@playwright\test" if /i not "%~1"=="lai" goto xong
echo Tải và build trình sửa video. Lần đầu mất vài phút, cần khoảng 2 GB trống...
".venv\Scripts\python.exe" editor\va.py || goto loi

:xong
echo.
echo Xong. Bấm đúp CHAY.bat để mở Xưởng Dựng.
if not defined XUONG_KHONG_DUNG pause
exit /b 0

:loi
echo.
echo Chưa cài xong. Chép dòng báo lỗi phía trên để tìm cách sửa.
if not defined XUONG_KHONG_DUNG pause
exit /b 1
