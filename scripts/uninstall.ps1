#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Uninstall LanProxy for Windows.

.PARAMETER Purge
  Also remove %ProgramData%\LanProxy (nodes and config).
#>
param(
    [switch]$Purge
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$InstallRoot = Join-Path ${env:ProgramFiles} "LanProxy"
$Venv = Join-Path $InstallRoot "venv"
$ServicePy = Join-Path $InstallRoot "service\LanProxyService.py"
$PythonExe = Join-Path $Venv "Scripts\python.exe"

function Require-Admin {
    $identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "请以管理员身份运行 PowerShell"
    }
}

Require-Admin

if (Test-Path $PythonExe) {
    Write-Host "==> 停止并移除服务"
    & $PythonExe $ServicePy stop 2>$null
    & $PythonExe $ServicePy remove 2>$null
}

$StartMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "LanProxy"
if (Test-Path $StartMenu) {
    Remove-Item $StartMenu -Recurse -Force
}

if (Test-Path $InstallRoot) {
    Write-Host "==> 删除 $InstallRoot"
    Remove-Item $InstallRoot -Recurse -Force
}

if ($Purge) {
    $Data = Join-Path $env:ProgramData "LanProxy"
    if (Test-Path $Data) {
        Write-Host "==> 删除数据目录 $Data"
        Remove-Item $Data -Recurse -Force
    }
}

Write-Host "卸载完成。"
