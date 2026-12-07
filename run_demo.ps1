#requires -Version 5.1
<#
  收官项目一键演示：跑 5 个场景并逐条断言。
  用法：双击 run_demo.cmd，或
        powershell -ExecutionPolicy Bypass -File run_demo.ps1
        powershell -ExecutionPolicy Bypass -File run_demo.ps1 --html
#>
param(
    [switch]$Html
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    Write-Host '[run] 缺少 .venv，先安装依赖：uv sync' -ForegroundColor Yellow
    & uv sync
    if (-not (Test-Path $py)) { throw '依赖安装失败，未生成 .venv' }
}

$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'

Write-Host ''
Write-Host ('=' * 66) -ForegroundColor DarkCyan
Write-Host ' 持仓体检周报 Agent · 五场景演示' -ForegroundColor Cyan
Write-Host ('=' * 66) -ForegroundColor DarkCyan

$args = @()
if ($Html) { $args += '--html' }

& $py demo.py @args 2>&1 | Tee-Object -FilePath (Join-Path $logs "demo-$stamp.log")
$code = $LASTEXITCODE

Write-Host ''
if ($code -eq 0) {
    Write-Host '[run] 全部场景通过。' -ForegroundColor Green
} else {
    Write-Host '[run] 有场景失败，请看上面的 FAIL 行与 transcript。' -ForegroundColor Red
}
Write-Host "[run] 日志：$logs\demo-$stamp.log"
exit $code
