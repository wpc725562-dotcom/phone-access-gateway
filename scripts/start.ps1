# ============================================================
# phone-access-gateway 启动脚本（Windows）
# 用法:
#   powershell -ExecutionPolicy Bypass -File scripts/start.ps1              # 适配 Reasonix
#   powershell -ExecutionPolicy Bypass -File scripts/start.ps1 -Service <URL> -Name <NAME>
#   powershell -ExecutionPolicy Bypass -File scripts/start.ps1 -Password xxx
# ============================================================
param(
    [string]$Service = "",      # 目标服务 URL（留空则适配 Reasonix）
    [string]$Name = "",         # 服务显示名称
    [string]$Password = "",     # 访问密码（留空=关闭）
    [int]$Port = 3082,          # 扫码页端口（默认 3082，3081 常被 DSH 占用）
    [int]$RxPort = 8787         # Reasonix Web UI 端口
)

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " phone-access-gateway 启动器" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $RepoRoot

# 检查依赖
python -c "import qrcode" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "⚠️ 安装 qrcode 依赖..." -ForegroundColor Yellow
    pip install -r requirements.txt
}

$pwArgs = @()
if ($Password) { $pwArgs = @("--password", $Password) }

if ($Service) {
    $nameArg = if ($Name) { @("--name", $Name) } else { @() }
    python gateway.py serve --target $Service @nameArg @pwArgs --port $Port
} else {
    python gateway.py reasonix @pwArgs --port $Port --rx-port $RxPort
}
