@echo off
chcp 65001 >nul
title LanProxy 安装程序
cd /d "%~dp0"

REM 必须管理员权限，否则 pywin32 注册服务会静默失败
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo.
    echo  需要管理员权限，正在请求 UAC...
    echo  请在弹窗中点击「是」
    echo.
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs -Wait"
    exit /b %ERRORLEVEL%
)

echo.
echo  LanProxy 安装 / 注册程序（管理员）
echo.

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

"%PY%" "%~dp0setup\installer.py"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    echo.
    echo  安装失败，错误码 %RC%
    pause
)
exit /b %RC%
