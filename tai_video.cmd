@echo off
rem Bam dup file nay de tai video source cua kenh @tainghehovan va dong goi cho Colab (D-060, D-062).
rem Video da tai roi thi tu bo qua; moi lan chay chi tai link moi.
setlocal
cd /d "%~dp0"
if not exist data\input mkdir data\input
set "CSV=data\input\tainghehovan.csv"
if not exist "%CSV%" (echo tiktok_url)> "%CSV%"

echo.
echo  1. Notepad se mo ra. Dan link video source xuong duoi dong tiktok_url,
echo     moi dong mot link. Link cu cu de nguyen. Bam Ctrl+S de luu.
echo  2. Quay lai cua so nay va bam phim bat ky de bat dau tai.
echo.
start "" notepad "%CSV%"
pause

set "QUYEN="
set /p "QUYEN= Chu kenh dong y o dau, ngay nao? (vi du: Zalo 16/12): "
if not defined QUYEN (
  echo.
  echo  Chua ghi chu kenh dong y o dau nen khong tai.
  pause
  exit /b 2
)
set "WSLENV=QUYEN/u:%WSLENV%"

echo.
echo  Dang tai, moi video cach nhau 15 giay. Dung tat cua so nay.
echo.
wsl --cd "%~dp0." -e bash -lic "export UV_PROJECT_ENVIRONMENT=$HOME/.cache/svf-venv; make %SVF_MAKE_FLAGS% footage-download N=200 CSV=data/input/tainghehovan.csv KENH=@tainghehovan PRODUCT=tainghe QUYEN=\"$QUYEN\""
if errorlevel 1 (
  echo.
  echo  Co loi. Chup hoac copy cac dong phia tren gui cho Claude.
  pause
  exit /b 1
)

echo.
echo  Xong. Keo file footage_tainghe.zip len Drive: suongvideo/footage/
if exist data\colab_bundles\footage_tainghe.zip explorer /select,"%~dp0data\colab_bundles\footage_tainghe.zip"
pause
