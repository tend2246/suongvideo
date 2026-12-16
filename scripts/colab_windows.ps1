param(
    [int]$Top = 100,
    [string]$Csv = "",
    [string]$Date = "",
    [string]$DriveDir = "suongvideo/batches",
    [string]$DriveRemote = "gdrive"
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$RepoRoot = Split-Path $PSScriptRoot -Parent
Set-Location $RepoRoot

function Refresh-EnvPath {
    $machine = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $extra = @(
        (Join-Path $env:USERPROFILE ".local\bin"),
        (Join-Path $env:LOCALAPPDATA "Programs\uv")
    ) -join ";"
    $env:Path = "$extra;$machine;$user"
}

function Find-WindowsDriveMount {
    foreach ($letter in @("D","E","F","G","H","I","J","K","L","M","N","O","P","Q","R","S","T","U","V","W","X","Y","Z")) {
        foreach ($name in @("My Drive", "Drive của tôi")) {
            $p = "${letter}:\$name"
            if (Test-Path $p) { return $p }
        }
    }
    return $null
}

function Ensure-DriveConnection {
    param([string]$Remote)

    # 1) Kiểm tra rclone remote
    if (Get-Command rclone -ErrorAction SilentlyContinue) {
        $remotes = rclone listremotes 2>$null
        if ($remotes -contains "${Remote}:") {
            Write-Host "[Drive] Đã sẵn sàng rclone remote: ${Remote}:" -ForegroundColor Green
            return $true
        }
    }

    # 2) Kiểm tra ổ Google Drive for Desktop; nếu đã cài mà chưa chạy thì tự bật
    $mount = Find-WindowsDriveMount
    if (-not $mount) {
        $driveExe = Get-ChildItem -Path "$env:ProgramFiles\Google\Drive File Stream", "${env:ProgramFiles(x86)}\Google\Drive File Stream" -Filter "GoogleDriveFS.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($driveExe) {
            Write-Host "[Drive] Đang tự khởi động Google Drive for Desktop..."
            Start-Process -FilePath $driveExe.FullName | Out-Null
            for ($i = 0; $i -lt 15; $i++) {
                Start-Sleep -Seconds 1
                $mount = Find-WindowsDriveMount
                if ($mount) { break }
            }
        }
    }

    if ($mount) {
        Write-Host "[Drive] Đã tự nhận ổ Google Drive: $mount" -ForegroundColor Green
        return $true
    }

    Write-Host ""
    Write-Host "[Drive] Chưa thấy Google Drive for Desktop hoặc rclone remote '${Remote}:'." -ForegroundColor Yellow
    Write-Host "  1 - Cài & cấu hình rclone (tự động qua winget + rclone config)"
    Write-Host "  2 - Vẫn tải & đóng ZIP ở máy, rồi tự upload tay lên Drive sau"
    $choice = Read-Host "Chọn (1/2) [mặc định 1]"
    if ($choice -ne "2") {
        if (-not (Get-Command rclone -ErrorAction SilentlyContinue)) {
            if (Get-Command winget -ErrorAction SilentlyContinue) {
                # Start-Process: gọi trần trong hàm thì stdout bị thu vào giá trị trả về, người dùng không thấy gì
                Start-Process -FilePath winget -ArgumentList "install","--id","Rclone.Rclone","-e" -NoNewWindow -Wait
                Refresh-EnvPath
            } else {
                Write-Host "Máy thiếu winget. Cài rclone hoặc Google Drive for Desktop rồi chạy lại." -ForegroundColor Red
                return $false
            }
        }
        if (Get-Command rclone -ErrorAction SilentlyContinue) {
            Write-Host "Mở rclone config - đặt tên remote là '$Remote', chọn Google Drive (drive), rồi đăng nhập trình duyệt." -ForegroundColor Cyan
            Start-Process -FilePath rclone -ArgumentList "config" -NoNewWindow -Wait
            $remotes = rclone listremotes 2>$null
            if ($remotes -contains "${Remote}:") {
                return $true
            }
        }
    }
    return $false
}

Refresh-EnvPath

Write-Host "== 1. Kiểm tra uv ==" -ForegroundColor Cyan
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Chưa có uv - đang cài tự động..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id astral-sh.uv -e
    } else {
        powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    }
    Refresh-EnvPath
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "Không tìm thấy uv sau khi cài. Hãy mở lại PowerShell rồi chạy lại file .bat."
    }
}
uv --version

Write-Host "== 2. Kiểm tra kết nối Google Drive ==" -ForegroundColor Cyan
$driveReady = Ensure-DriveConnection -Remote $DriveRemote

$today = if ($Date) { $Date } else { Get-Date -Format "yyyy-MM-dd" }

Write-Host "== 3. Chọn CSV ngày mới nhất ==" -ForegroundColor Cyan
$csvPath = $Csv
if (-not $csvPath) {
    $dateArg = if ($Date) { @("--date", $Date) } else { @() }
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $out = & uv run python scripts/latest_fastmoss_csv.py @dateArg 2>$null
    $csvExit = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($csvExit -eq 0 -and $out) {
        $csvPath = ($out | Select-Object -Last 1).Trim()
    } else {
        $dayDir = Join-Path "data\input" $today
        New-Item -ItemType Directory -Force $dayDir | Out-Null
        Write-Host "Chưa có file CSV video trong $dayDir." -ForegroundColor Yellow
        $ans = Read-Host "Gõ P để dùng tạm data\input\pilot_videos_fastmoss.csv, hoặc chép CSV vào $dayDir rồi nhấn Enter để chạy lại (Q để thoát)"
        if ($ans -match "^[Pp]$") {
            $csvPath = "data\input\pilot_videos_fastmoss.csv"
        } elseif ($ans -match "^[Qq]$") {
            exit 0
        } else {
            $prevPref = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            $out2 = & uv run python scripts/latest_fastmoss_csv.py @dateArg
            $csvExit2 = $LASTEXITCODE
            $ErrorActionPreference = $prevPref
            if ($csvExit2 -ne 0 -or -not $out2) {
                throw "Vẫn chưa thấy file CSV có cột tiktok_url trong $dayDir."
            }
            $csvPath = ($out2 | Select-Object -Last 1).Trim()
        }
    }
}
if (-not (Test-Path $csvPath)) {
    throw "Không tìm thấy file CSV: $csvPath"
}
Write-Host "Đang dùng CSV: $csvPath | Số lượng tối đa: $Top video"

$bundleDir = Join-Path "data\colab_bundles" $today
$cacheDir = Join-Path $bundleDir "cache"
$zipBase = "data/colab_bundles/colab_$today"
$zipFile = "data\colab_bundles\colab_$today.zip"
New-Item -ItemType Directory -Force $cacheDir | Out-Null

Write-Host "== 4. Tải tối đa $Top video (dùng data\factory.db chung chống trùng ngày cũ) ==" -ForegroundColor Cyan
$prevPref = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& uv run --extra videodl python -X utf8 -m src.orchestrator reference fetch `
    --db "data\factory.db" `
    --input-csv "$csvPath" `
    --top $Top `
    --downloader videodl `
    --cache-dir "$cacheDir" `
    --live
$fetchExit = $LASTEXITCODE
$ErrorActionPreference = $prevPref

if ($fetchExit -eq 2) {
    throw "Lệnh reference fetch dừng do lỗi tham số/CSV (mã $fetchExit)."
}

$downloadedCount = @(Get-ChildItem -Path $cacheDir -Recurse -Filter "*.mp4" -ErrorAction SilentlyContinue).Count
if ($downloadedCount -eq 0) {
    Write-Host "Không có video mới nào tải được hôm nay để đóng gói." -ForegroundColor Yellow
    exit 0
}

Write-Host "== 5. Đóng gói ZIP ($downloadedCount file MP4) ==" -ForegroundColor Cyan
if (Test-Path "data\factory.db") {
    Copy-Item "data\factory.db" (Join-Path $bundleDir "factory.db") -Force
}
& uv run python -c "import shutil; out = shutil.make_archive('$zipBase', 'zip', 'data/colab_bundles/$today'); print('Đã tạo ZIP:', out)"
if ($LASTEXITCODE -ne 0) {
    throw "Đóng gói ZIP thất bại."
}

Write-Host "== 6. Đẩy lên Google Drive thư mục '$DriveDir' ==" -ForegroundColor Cyan
& uv run python scripts/push_to_drive.py --zip "$zipFile" --drive-dir "$DriveDir" --remote "$DriveRemote" --optional

Write-Host ""
Write-Host "Hoàn tất! Mở notebook trên Colab để inspect bằng T4 GPU:" -ForegroundColor Green
Write-Host "https://colab.research.google.com/github/tend2246/suongvideo/blob/main/notebooks/colab_inspect.ipynb"
