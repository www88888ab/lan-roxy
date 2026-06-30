#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Install LanProxy for Windows (GUI + Service + resources).

.DESCRIPTION
  - Creates venv under C:\Program Files\LanProxy
  - Installs Python package with GUI dependencies
  - Registers LanProxyService Windows Service
  - Copies resources (sing-box.exe, wintun.dll, icons)

  Prerequisites:
  - Python 3.11+ on PATH
  - resources\sing-box.exe (and wintun.dll for TUN mode)
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Resolve-Path (Join-Path $ScriptDir "..")
$InstallRoot = Join-Path ${env:ProgramFiles} "LanProxy"
$Venv = Join-Path $InstallRoot "venv"
$ServiceScript = Join-Path $ProjectRoot "service\LanProxyService.py"

function Require-Admin {
    $identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "请以管理员身份运行 PowerShell"
    }
}

Require-Admin

Write-Host "==> 创建安装目录 $InstallRoot"
New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null

Write-Host "==> 复制项目文件"
$Exclude = @("venv", ".venv", "__pycache__", ".git")
Get-ChildItem $ProjectRoot -Force | Where-Object {
    $_.Name -notin $Exclude
} | ForEach-Object {
    Copy-Item $_.FullName -Destination $InstallRoot -Recurse -Force
}

Write-Host "==> 创建 Python 虚拟环境"
python -m venv $Venv
& (Join-Path $Venv "Scripts\python.exe") -m pip install --upgrade pip
& (Join-Path $Venv "Scripts\python.exe") -m pip install -e "${InstallRoot}[gui]"

$SingBox = Join-Path $InstallRoot "resources\sing-box.exe"
if (-not (Test-Path $SingBox)) {
    Write-Warning "未找到 $SingBox — 请从 sing-box releases 下载 Windows amd64 版本并放入 resources\"
}

Write-Host "==> 注册 Windows 服务"
$PythonExe = Join-Path $Venv "Scripts\python.exe"
$ServicePy = Join-Path $InstallRoot "service\LanProxyService.py"

& $PythonExe $ServicePy stop 2>$null
& $PythonExe $ServicePy remove 2>$null
& $PythonExe $ServicePy install
& $PythonExe $ServicePy start

Write-Host "==> 创建开始菜单快捷方式"
$StartMenu = [Environment]::GetFolderPath("Programs")
$ShortcutDir = Join-Path $StartMenu "LanProxy"
New-Item -ItemType Directory -Force -Path $ShortcutDir | Out-Null
$Wsh = New-Object -ComObject WScript.Shell
$GuiLink = Join-Path $ShortcutDir "LanProxy.lnk"
$Shortcut = $Wsh.CreateShortcut($GuiLink)
$GuiExe = Join-Path $Venv "Scripts\lanproxy-gui.exe"
$Shortcut.TargetPath = $GuiExe
if (-not (Test-Path $Shortcut.TargetPath)) {
    $Shortcut.TargetPath = $PythonExe
    $Shortcut.Arguments = "-m gui.main"
}
$Shortcut.WorkingDirectory = $InstallRoot
$AppIcon = Join-Path $InstallRoot "resources\lanproxy.ico"
if (Test-Path $AppIcon) {
    $Shortcut.IconLocation = "$AppIcon,0"
}
$Shortcut.Save()

Write-Host ""
Write-Host "安装完成。"
Write-Host "  GUI: lanproxy-gui 或开始菜单 LanProxy"
Write-Host "  CLI: $(Join-Path $Venv 'Scripts\lanproxy.exe') status"
Write-Host "  服务: LanProxyService (已启动)"
Write-Host ""
Write-Host "下一步:"
Write-Host "  lanproxy init"
Write-Host "  lanproxy import `"<node-url>`""
Write-Host "  lanproxy start"
