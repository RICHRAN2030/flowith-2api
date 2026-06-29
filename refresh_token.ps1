[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  flowith-2api Token 刷新工具" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "请按照以下步骤操作：" -ForegroundColor Yellow
Write-Host ""
Write-Host "  1. 打开浏览器，登录 flowith.io"
Write-Host "  2. 按 F12 打开开发者工具"
Write-Host "  3. 点击 Console（控制台）标签"
Write-Host "  4. 粘贴以下代码并回车：" -ForegroundColor Green
Write-Host ""
Write-Host "     copy(JSON.parse(localStorage.getItem('sb-server-auth-token')).access_token)" -ForegroundColor White
Write-Host ""
Write-Host "  5. 看到 undefined 说明已复制成功"
Write-Host "  6. 回到这个窗口，按任意键继续"
Write-Host ""
Write-Host "  提示：上面那行代码会自动把 token 复制到剪贴板，" -ForegroundColor DarkGray
Write-Host "        你不需要手动选中复制。" -ForegroundColor DarkGray
Write-Host ""

$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

$newToken = Get-Clipboard
if ([string]::IsNullOrWhiteSpace($newToken)) {
    Write-Host ""
    Write-Host "[错误] 剪贴板为空！请确认已在浏览器控制台执行了上面的命令。" -ForegroundColor Red
    exit 1
}

$newToken = $newToken.Trim()

if (-not $newToken.StartsWith("eyJ")) {
    Write-Host ""
    Write-Host "[错误] 剪贴板内容不像有效的 token（应以 eyJ 开头）。" -ForegroundColor Red
    Write-Host "当前内容：$($newToken.Substring(0, [Math]::Min(30, $newToken.Length)))..." -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "请重新在浏览器控制台执行命令后再试。" -ForegroundColor Yellow
    exit 1
}

$envFile = Join-Path $PSScriptRoot ".env"
if (-not (Test-Path $envFile)) {
    Write-Host ""
    Write-Host "[错误] 找不到 .env 文件: $envFile" -ForegroundColor Red
    exit 1
}

$content = Get-Content $envFile -Raw -Encoding utf8
$content = $content -replace 'FLOWITH_AUTH_TOKEN=.*', "FLOWITH_AUTH_TOKEN=$newToken"
$content | Set-Content $envFile -Encoding utf8 -NoNewline

Write-Host ""
Write-Host "[成功] Token 已更新！" -ForegroundColor Green
Write-Host "Token 前20位：$($newToken.Substring(0, 20))..." -ForegroundColor DarkGray
Write-Host ""
Write-Host "如果服务正在运行，请重启 start.bat 使新 token 生效。" -ForegroundColor Yellow
Write-Host ""
