"""Windows service install / status helpers."""

from __future__ import annotations

import subprocess
import sys
from enum import Enum

from pathlib import Path

from lanproxy.paths import SERVICE_NAME, project_root
from lanproxy.utils import is_admin


class InstallResult(Enum):
    OK = "ok"
    ELEVATED = "elevated"
    ERROR = "error"


def service_script() -> Path:
    return project_root() / "service" / "LanProxyService.py"


def install_script() -> Path:
    return project_root() / "scripts" / "install-service.ps1"


def is_installed() -> bool:
    result = subprocess.run(
        ["sc.exe", "query", SERVICE_NAME],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return result.returncode == 0


def service_state() -> str:
    """Return running | stopped | not_installed."""
    if not is_installed():
        return "not_installed"
    result = subprocess.run(
        ["sc.exe", "query", SERVICE_NAME],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    text = (result.stdout or "") + (result.stderr or "")
    if "RUNNING" in text:
        return "running"
    return "stopped"


def install_instructions() -> str:
    root = project_root()
    from lanproxy.install_repair import relocation_message, service_install_stale

    stale_msg = relocation_message(issues=["service"]) if service_install_stale() else ""
    base = (
        "LanProxyService 尚未安装或未启动。\n\n"
        "请右键「安装 LanProxy.bat」→ 以管理员身份运行。\n"
        f"目录: {root}"
    )
    if stale_msg:
        return stale_msg + "\n\n" + base
    return base


def _run_python_service(action: str, *, python: Path | None = None) -> tuple[bool, str]:
    script = service_script()
    if not script.is_file():
        return False, f"未找到服务脚本: {script}"
    py = python or Path(sys.executable)
    result = subprocess.run(
        [str(py), str(script), action],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    output = ((result.stdout or "") + (result.stderr or "")).strip()
    if "Error" in output and action in ("install", "remove", "start", "stop"):
        return False, output
    if result.returncode != 0:
        return False, output or f"命令失败: {action}"
    return True, output


def _run_sc(args: list[str]) -> tuple[bool, str]:
    result = subprocess.run(
        ["sc.exe", *args],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    output = ((result.stdout or "") + (result.stderr or "")).strip()
    return result.returncode == 0, output


def start_windows_service() -> tuple[bool, str]:
    """Start the installed LanProxyService Windows service."""
    if not is_installed():
        return False, "LanProxyService 未安装"
    if service_state() == "running":
        return True, ""

    ok, output = _run_sc(["start", SERVICE_NAME])
    if ok:
        return True, output

    if is_admin():
        ok, msg = _run_python_service("start")
        return ok, msg

    return False, output or "启动服务失败，需要管理员权限"


def elevate_start_service() -> bool:
    import ctypes

    start_ps1 = project_root() / "scripts" / "start-service.ps1"
    if start_ps1.is_file():
        args = f'-NoProfile -ExecutionPolicy Bypass -File "{start_ps1}"'
    else:
        args = f'-NoProfile -ExecutionPolicy Bypass -Command "Start-Service -Name {SERVICE_NAME}"'
    ret = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", "powershell.exe", args, str(project_root()), 1
    )
    return ret > 32


def wait_for_service(timeout: float = 15.0) -> bool:
    """Wait until named pipe responds to ping."""
    import time

    from lanproxy.service_client import ServiceClient

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if service_state() != "running":
            time.sleep(0.5)
            continue
        if ServiceClient().ping():
            return True
        time.sleep(0.5)
    return False


def ensure_service_running(*, allow_elevate: bool = True) -> tuple[bool, str]:
    """Ensure LanProxyService is running; start it if stopped."""
    from lanproxy.install_repair import relocation_message, service_install_stale

    if service_install_stale():
        return False, relocation_message(issues=["service"])

    state = service_state()
    if state == "not_installed":
        return False, "LanProxyService 未安装，请右键「安装 LanProxy.bat」以管理员身份运行"
    if state == "running":
        if wait_for_service(timeout=3):
            return True, ""
        if wait_for_service(timeout=12):
            return True, ""
        return False, (
            "LanProxyService 进程在运行，但 GUI 无法连接。\n"
            "请打开 services.msc → 找到「LanProxy Service」→ 右键重新启动，"
            "或右键「安装 LanProxy.bat」以管理员重新安装。"
        )

    ok, msg = start_windows_service()
    if not ok and allow_elevate and not is_admin():
        if elevate_start_service():
            if wait_for_service(timeout=20):
                return True, ""
            return False, "已请求管理员启动服务，请点 UAC「是」后重试"
        return False, msg or "无法启动后台服务"

    if ok and wait_for_service(timeout=15):
        return True, ""
    return False, msg or "后台服务启动超时，请查看 %ProgramData%\\LanProxy\\logs\\service.log"


def install_and_start_local() -> tuple[bool, str]:
    """Install + start when already running as admin."""
    script = service_script()
    if not script.is_file():
        return False, f"未找到服务脚本: {script}"

    for action in ("stop", "remove"):
        _run_python_service(action)

    ok, msg = _run_python_service("install")
    if not is_installed():
        detail = msg or "未知错误"
        return False, f"服务注册失败: {detail}\n请以管理员运行「安装 LanProxy.bat」"

    ok, msg = _run_python_service("start")
    if service_state() != "running":
        return False, f"服务已注册但启动失败: {msg or service_state()}"
    return True, "服务已安装并启动。"


def elevate_install_and_start() -> bool:
    """Trigger UAC elevation to install + start service."""
    import ctypes

    ps1 = install_script()
    if ps1.is_file():
        args = f'-NoProfile -ExecutionPolicy Bypass -File "{ps1}"'
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "powershell.exe", args, str(project_root()), 1
        )
        return ret > 32

    script = service_script()
    if not script.is_file():
        return False
    args = (
        f'/c ""{sys.executable}" "{script}" install && '
        f'"{sys.executable}" "{script}" start""'
    )
    ret = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", "cmd.exe", args, str(project_root()), 1
    )
    return ret > 32


def launch_installer() -> bool:
    """Open elevated install bat."""
    import ctypes

    bat = project_root() / "安装 LanProxy.bat"
    if not bat.is_file():
        return False
    ret = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", str(bat), "", str(project_root()), 1
    )
    return ret > 32


def install_and_start() -> tuple[InstallResult, str]:
    """Install service: elevate via UAC, or run directly if already admin."""
    if not service_script().is_file():
        return InstallResult.ERROR, f"未找到服务脚本: {service_script()}"

    if launch_installer():
        return (
            InstallResult.ELEVATED,
            "已弹出管理员安装窗口，请点 UAC「是」并等待「安装完成」。",
        )
    return InstallResult.ERROR, "无法启动安装程序，请右键「安装 LanProxy.bat」以管理员运行"
