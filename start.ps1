[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  flowith-2api v1.5" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

# Check Python
try {
    $pyVer = python --version 2>&1
    Write-Host "[OK] $pyVer" -ForegroundColor Green
} catch {
    Write-Host "[错误] 未检测到 Python，请先安装 Python 3.10+" -ForegroundColor Red
    Write-Host "下载地址: https://www.python.org/downloads/"
    exit 1
}

# Install deps
Write-Host "[1/2] 检查并安装 Python 依赖..." -ForegroundColor Yellow
$reqFile = Join-Path $PSScriptRoot "requirements.txt"
pip install -r $reqFile -q 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[错误] 依赖安装失败，请检查网络连接" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] 依赖已就绪" -ForegroundColor Green

Write-Host ""
Write-Host "[2/2] 启动服务..." -ForegroundColor Yellow
Write-Host ""
Write-Host "  聊天接口: http://localhost:8088/v1/chat/completions" -ForegroundColor White
Write-Host "  生图接口: http://localhost:8088/v1/images/generations" -ForegroundColor White
Write-Host "  模型列表: http://localhost:8088/v1/models" -ForegroundColor White
Write-Host ""
Write-Host "  按 Ctrl+C 停止服务" -ForegroundColor DarkGray
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

Set-Location $PSScriptRoot
python main.py
