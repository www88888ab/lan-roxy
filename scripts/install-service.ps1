#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Install and start LanProxyService (development / local use).
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Pause-Exit($Code) {
    if ($Code -ne 0) {
        Write-Host ""
        Write-Host "安装失败，请截图此窗口内容。" -ForegroundColor Red
    } else {
        Write-Host ""
        Write-Host "安装成功。可关闭此窗口并重新打开 LanProxy GUI。" -ForegroundColor Green
    }
    Read-Host "按 Enter 关闭"
    exit $Code
}

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = (Get-Command python -ErrorAction Stop).Source
}
$ServicePy = Join-Path $Root "service\LanProxyService.py"

Write-Host "==> 项目目录: $Root"
Write-Host "==> Python:   $Python"
Write-Host "==> 安装 LanProxyService"

& $Python $ServicePy stop 2>$null
& $Python $ServicePy remove 2>$null
& $Python $ServicePy install
if ($LASTEXITCODE -ne 0) { Pause-Exit $LASTEXITCODE }

& $Python $ServicePy start
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "启动失败。查看日志: $env:ProgramData\LanProxy\logs\service.log" -ForegroundColor Yellow
    Pause-Exit $LASTEXITCODE
}

Start-Sleep -Seconds 2
$Query = sc.exe query LanProxyService
Write-Host $Query

Pause-Exit 0
