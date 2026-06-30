#Requires -RunAsAdministrator
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = (Get-Command python).Source }
$ServicePy = Join-Path $Root "service\LanProxyService.py"

Write-Host "==> 启动 LanProxyService"
try {
    Start-Service -Name LanProxyService -ErrorAction Stop
    Start-Sleep -Seconds 2
    sc.exe query LanProxyService
    Write-Host "启动成功" -ForegroundColor Green
} catch {
    Write-Host "Start-Service 失败，尝试 python start..." -ForegroundColor Yellow
    & $Python $ServicePy start
    if ($LASTEXITCODE -ne 0) {
        Write-Host "失败。日志: $env:ProgramData\LanProxy\logs\service.log" -ForegroundColor Red
        Read-Host "按 Enter 关闭"
        exit 1
    }
}
Read-Host "按 Enter 关闭"
