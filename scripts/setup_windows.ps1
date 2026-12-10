# Cài phần chạy trên Windows: Ollama + model local, FastMoss CLI, WSL mirrored networking.
# Chạy trong PowerShell (không cần quyền admin):  powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
# Thêm -With9b để kéo thêm qwen3.5:9b (dự phòng, ≈ 6 GB).
param([switch]$With9b)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }

Step "1. Ollama"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Chưa có Ollama. Tải bản Windows tại https://ollama.com/download rồi chạy lại script." -ForegroundColor Yellow
    exit 1
}
ollama --version
Write-Host "Kéo qwen3.5:4b (≈ 3,4 GB) cho mọi tác vụ chữ và ảnh..."
ollama pull qwen3.5:4b
if ($With9b) { ollama pull qwen3.5:9b }
Write-Host "Digest để ghi vào configs/models.yaml (models.local_text.digest):"
ollama list

Step "2. FastMoss CLI"
if (Get-Command npm -ErrorAction SilentlyContinue) {
    if (-not (Get-Command fastmoss -ErrorAction SilentlyContinue)) { npm install -g "@fastmoss/cli@latest" }
    fastmoss --version
    Write-Host "Đăng nhập (nhập khóa khi được hỏi, không dán vào chat): fastmoss login" -ForegroundColor Yellow
} else {
    Write-Host "Chưa có Node.js/npm. Cài Node.js LTS tại https://nodejs.org rồi chạy: npm install -g @fastmoss/cli@latest" -ForegroundColor Yellow
}

Step "3. WSL mirrored networking (để code trong WSL gọi Ollama trên Windows qua localhost)"
$cfg = Join-Path $env:USERPROFILE ".wslconfig"
$content = if (Test-Path $cfg) { Get-Content $cfg -Raw } else { "" }
if ($content -match "networkingMode\s*=\s*mirrored") {
    Write-Host "Đã bật networkingMode=mirrored trong $cfg"
} else {
    $ans = Read-Host "Thêm networkingMode=mirrored vào $cfg ? (y/N)"
    if ($ans -eq "y") {
        if ($content -notmatch "\[wsl2\]") { Add-Content $cfg "`n[wsl2]" }
        Add-Content $cfg "networkingMode=mirrored"
        Write-Host "Đã thêm. Chạy 'wsl --shutdown' rồi mở lại WSL để áp dụng."
    } else {
        Write-Host "Bỏ qua. Khi đó đặt OLLAMA_BASE_URL trong .env bằng địa chỉ IP của Windows nhìn từ WSL, và đặt OLLAMA_HOST=0.0.0.0 cho Ollama."
    }
}

Step "4. Kiểm Ollama trả lời"
try {
    $r = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 5
    Write-Host ("Ollama chạy, có {0} model." -f $r.models.Count)
} catch {
    Write-Host "Ollama chưa chạy. Mở ứng dụng Ollama rồi thử lại." -ForegroundColor Yellow
}

Write-Host "`nXong phần Windows. Tiếp theo: mở WSL và chạy scripts/setup_wsl.sh" -ForegroundColor Green
