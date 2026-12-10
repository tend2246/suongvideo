# Cài mọi thứ còn thiếu cho Smart Video Factory v3.6 trên Windows. Chạy bằng file CAI_DAT.bat ở thư mục gốc.
# Mỗi bước tự kiểm tra; cái gì đã có thì bỏ qua. Bước nặng hoặc cần quyền admin sẽ hỏi trước.
# Nguồn cài: winget (Git.Git, OpenJS.NodeJS.LTS, Python.Python.3.12, Ollama.Ollama), npm (@fastmoss/cli),
# Ollama (qwen3.5:4b), WSL (Ubuntu), trình cài Claude Code chính thức (https://claude.ai/install.sh).

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Root = Split-Path -Parent $PSScriptRoot
$Summary = New-Object System.Collections.ArrayList

function Step($msg) { Write-Host "`n=== $msg" -ForegroundColor Cyan }
function Note($item, $status) { [void]$Summary.Add([pscustomobject]@{ Muc = $item; KetQua = $status }) }
function Ask($q) { (Read-Host "$q (y/N)").Trim().ToLower() -eq "y" }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
function Has($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Test-FastMossLogin {
    $out = (fastmoss whoami 2>&1 | Out-String)
    return ($LASTEXITCODE -eq 0) -and ($out -notmatch 'No API key|not logged|unauthori[sz]ed|"authenticated"\s*:\s*false')
}
function Winget-Install($id, $name) {
    if (-not (Has "winget")) {
        Write-Host "Không có winget. Cài 'App Installer' từ Microsoft Store rồi chạy lại." -ForegroundColor Yellow
        Note $name "THIẾU (không có winget)"
        return $false
    }
    Write-Host "Cài $name qua winget ($id)..."
    winget install --id $id -e --accept-source-agreements --accept-package-agreements | Out-Host
    Refresh-Path
    return $true
}

# ---------------------------------------------------------------- 1. Công cụ Windows
Step "1. Git, Node.js, Python, Ollama"
$tools = @(
    @{ cmd = "git";    id = "Git.Git";            name = "Git" },
    @{ cmd = "node";   id = "OpenJS.NodeJS.LTS";  name = "Node.js LTS" },
    @{ cmd = "ollama"; id = "Ollama.Ollama";      name = "Ollama" }
)
foreach ($t in $tools) {
    if (Has $t.cmd) {
        $v = (& $t.cmd --version 2>$null | Select-Object -First 1)
        Write-Host "$($t.name): đã có ($v)"
        Note $t.name "đã có"
    } else {
        if (Winget-Install $t.id $t.name) { Note $t.name ($(if (Has $t.cmd) { "đã cài" } else { "cài xong, mở lại cửa sổ nếu chưa nhận lệnh" })) }
    }
}
# Python: lệnh "python" có thể chỉ là lối tắt mở Microsoft Store, nên kiểm bằng phiên bản thật
$pyOk = $false
foreach ($c in @("py", "python")) {
    if (Has $c) {
        $out = (& $c --version 2>&1 | Out-String)
        if ($out -match "Python 3\.(1[0-9])") { $pyOk = $true; Write-Host "Python: đã có ($($out.Trim()))"; break }
    }
}
if ($pyOk) { Note "Python 3.10+" "đã có" }
elseif (Winget-Install "Python.Python.3.12" "Python 3.12") { Note "Python 3.12" "đã cài" }

# ---------------------------------------------------------------- 2. Model local
Step "2. Ollama và model qwen3.5:4b"
if (Has "ollama") {
    $up = $false
    try { Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 3 | Out-Null; $up = $true } catch {}
    if (-not $up) {
        Write-Host "Khởi động Ollama..."
        Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 6
    }
    $list = (ollama list 2>$null | Out-String)
    if ($list -match "qwen3\.5:4b") {
        Write-Host "qwen3.5:4b: đã có"; Note "qwen3.5:4b" "đã có"
    } else {
        Write-Host "Kéo qwen3.5:4b (≈ 3,4 GB)..."
        ollama pull qwen3.5:4b
        Note "qwen3.5:4b" ($(if ((ollama list 2>$null | Out-String) -match "qwen3\.5:4b") { "đã kéo" } else { "LỖI, chạy lại: ollama pull qwen3.5:4b" }))
    }
    if (-not ($list -match "qwen3\.5:9b") -and (Ask "Kéo thêm qwen3.5:9b làm dự phòng (≈ 6 GB, có thể bỏ qua)?")) {
        ollama pull qwen3.5:9b; Note "qwen3.5:9b" "đã kéo"
    }
    Write-Host "Digest để ghi vào configs/models.yaml (models.local_text.digest):"
    ollama list
} else {
    Note "Model local" "chưa kéo (thiếu Ollama)"
}

# ---------------------------------------------------------------- 3. FastMoss CLI
Step "3. FastMoss CLI"
if (Has "fastmoss") {
    Write-Host "FastMoss CLI: đã có ($(fastmoss --version))"; Note "FastMoss CLI" "đã có"
} elseif (Has "npm") {
    npm install -g "@fastmoss/cli@latest"
    Refresh-Path
    Note "FastMoss CLI" ($(if (Has "fastmoss") { "đã cài" } else { "cài xong, mở lại cửa sổ nếu chưa nhận lệnh" }))
} else {
    Note "FastMoss CLI" "THIẾU (chưa có npm; mở lại cửa sổ sau khi cài Node.js rồi chạy lại)"
}

# ---------------------------------------------------------------- 4. WSL
Step "4. WSL2 + Ubuntu"
$distros = ((wsl --list --quiet 2>$null | Out-String) -replace "`0", "").Split("`n") | ForEach-Object { $_.Trim() } | Where-Object { $_ }
$ubuntu = $distros | Where-Object { $_ -like "Ubuntu*" } | Select-Object -First 1
if ($ubuntu) {
    Write-Host "WSL: đã có $ubuntu"; Note "WSL Ubuntu" "đã có ($ubuntu)"
} elseif (Ask "Chưa có Ubuntu trong WSL. Cài ngay? (cần bấm đồng ý quyền admin; có thể phải khởi động lại máy)") {
    Start-Process -FilePath "wsl.exe" -ArgumentList "--install -d Ubuntu" -Verb RunAs -Wait
    Write-Host "Nếu Windows yêu cầu, khởi động lại máy. Sau đó mở 'Ubuntu' từ menu Start để tạo tên người dùng và mật khẩu, rồi chạy lại CAI_DAT.bat." -ForegroundColor Yellow
    Note "WSL Ubuntu" "đang cài; khởi động lại nếu được yêu cầu, tạo tài khoản Ubuntu, chạy lại CAI_DAT.bat"
} else {
    Note "WSL Ubuntu" "bỏ qua"
}

$cfg = Join-Path $env:USERPROFILE ".wslconfig"
$content = if (Test-Path $cfg) { Get-Content $cfg -Raw } else { "" }
if ($content -match "networkingMode\s*=\s*mirrored") {
    Note "WSL mirrored networking" "đã bật"
} elseif (Ask "Bật networkingMode=mirrored trong $cfg để code trong WSL gọi Ollama qua localhost?") {
    if ($content -notmatch "\[wsl2\]") { Add-Content $cfg "`n[wsl2]" }
    Add-Content $cfg "networkingMode=mirrored"
    wsl --shutdown
    Note "WSL mirrored networking" "đã bật (WSL đã khởi động lại)"
} else {
    Note "WSL mirrored networking" "bỏ qua"
}

# ---------------------------------------------------------------- 5. Repo và công cụ trong WSL
if ($ubuntu) {
    Step "5. Chép repo vào WSL (~/svf) và cài công cụ trong Ubuntu"
    $winPath = $Root -replace "\\", "/"
    $drive = $winPath.Substring(0, 1).ToLower()
    $wslSrc = "/mnt/$drive" + $winPath.Substring(2)
    $exists = (wsl -d $ubuntu -- bash -lc "test -d ~/svf && echo yes" 2>$null | Out-String).Trim()
    if ($exists -eq "yes") {
        Note "Repo trong WSL" "đã có ~/svf (không chép đè)"
    } elseif (Ask "Chép thư mục này vào WSL thành ~/svf?") {
        wsl -d $ubuntu -- bash -lc "cp -r '$wslSrc' ~/svf && echo copied"
        Note "Repo trong WSL" "đã chép vào ~/svf"
    }
    if (Ask "Chạy setup trong Ubuntu (FFmpeg, SQLite, uv, Claude Code, model embedding/ASR)? Sẽ hỏi mật khẩu sudo của Ubuntu") {
        wsl -d $ubuntu -- bash -lc "cd ~/svf && bash scripts/setup_wsl.sh"
        Note "Setup Ubuntu" "đã chạy (xem kết quả kiểm môi trường ở trên)"
    }
}

# ---------------------------------------------------------------- 6. Đăng nhập FastMoss
Step "6. Đăng nhập FastMoss"
if (Has "fastmoss") {
    if (-not (Test-FastMossLogin)) {
        if (Ask "Đăng nhập FastMoss ngay? (bạn tự nhập khóa, ký tự không hiện; không dán khóa vào chat)") { fastmoss login }
        Note "FastMoss login" ($(if (Test-FastMossLogin) { "đã đăng nhập" } else { "chưa đăng nhập" }))
    } else {
        Note "FastMoss login" "đã đăng nhập"
    }
}

# ---------------------------------------------------------------- Tổng kết
Step "Tổng kết"
$Summary | Format-Table -AutoSize
if (Test-Path (Join-Path $Root "claude_config")) {
    Write-Host "Còn một việc: xem claude_config\hooks rồi đổi tên claude_config thành .claude (trong WSL: cd ~/svf && mv claude_config .claude)." -ForegroundColor Yellow
}
Write-Host "Tiếp theo: làm ngày 1 trong scripts\fastmoss_trial\README.md." -ForegroundColor Green
