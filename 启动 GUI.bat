@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if exist "%PYW%" (
    start "" "%PYW%" "%~dp0LanProxy.pyw"
    exit /b 0
)

set "GUI=%~dp0.venv\Scripts\lanproxy-gui.exe"
if exist "%GUI%" (
    start "" "%GUI%"
    exit /b 0
)

echo 请先运行「安装 LanProxy.bat」
pause
