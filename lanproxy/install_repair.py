"""Detect and repair stale install paths after moving the project directory."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

from lanproxy.paths import project_root

logger = logging.getLogger("lanproxy")

_DIST_NAME = "lanproxy_windows-0.1.0.dist-info"


def editable_install_root() -> Path | None:
    """Return the project root recorded by pip editable install, if any."""
    direct_url = (
        Path(sys.prefix)
        / "Lib"
        / "site-packages"
        / _DIST_NAME
        / "direct_url.json"
    )
    if not direct_url.is_file():
        return None
    try:
        data = json.loads(direct_url.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    url = data.get("url", "")
    if not url.startswith("file:///"):
        return None
    raw = unquote(url.removeprefix("file:///"))
    return Path(raw.replace("/", "\\"))


def editable_install_stale() -> bool:
    """True when pip editable install still points at an old directory."""
    recorded = editable_install_root()
    if recorded is None:
        return False
    try:
        return recorded.resolve() != project_root().resolve()
    except OSError:
        return True


def registered_service_image() -> Path | None:
    """Return pythonservice.exe path from SCM registry, if installed."""
    try:
        import winreg
    except ImportError:
        return None

    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\LanProxyService",
        )
        image_path, _ = winreg.QueryValueEx(key, "ImagePath")
        winreg.CloseKey(key)
    except OSError:
        return None
    return Path(str(image_path).strip('"'))


def registered_service_script() -> Path | None:
    """Return LanProxyService.py path from SCM PythonClass registry."""
    try:
        import winreg
    except ImportError:
        return None

    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\LanProxyService\PythonClass",
        )
        python_class, _ = winreg.QueryValueEx(key, "")
        winreg.CloseKey(key)
    except OSError:
        return None
    # e.g. D:\path\service\LanProxyService.LanProxyService
    module_path = str(python_class).rsplit(".", 1)[0].replace(".", "\\") + ".py"
    return Path(module_path)


def service_install_stale() -> bool:
    """True when Windows service still references an old project directory."""
    root = project_root().resolve()
    expected_runtime = root / ".venv" / "pythonservice.exe"
    expected_script = root / "service" / "LanProxyService.py"

    image = registered_service_image()
    if image is not None:
        try:
            if image.resolve() != expected_runtime.resolve():
                return True
        except OSError:
            return True

    script = registered_service_script()
    if script is not None:
        try:
            if script.resolve() != expected_script.resolve():
                return True
        except OSError:
            return True

    return False


def relocation_issues() -> list[str]:
    """Return human-readable issue labels for stale install paths."""
    issues: list[str] = []
    if editable_install_stale():
        issues.append("editable")
    if service_install_stale():
        issues.append("service")
    return issues


def relocation_message(*, issues: list[str] | None = None) -> str:
    """Explain what broke and how to fix it after moving the project folder."""
    issues = issues if issues is not None else relocation_issues()
    if not issues:
        return ""

    root = project_root()
    lines = [
        "检测到项目目录已移动或重命名，部分安装路径仍指向旧位置：",
        f"  当前目录: {root}",
    ]
    recorded = editable_install_root()
    if "editable" in issues and recorded is not None:
        lines.append(f"  Python 包注册: {recorded}")
    if "service" in issues:
        image = registered_service_image()
        if image is not None:
            lines.append(f"  Windows 服务: {image}")
    lines.append("")
    if "editable" in issues:
        lines.append("将自动刷新 Python 包注册。")
    if "service" in issues:
        lines.append("Windows 服务需重新注册：请右键「安装 LanProxy.bat」→ 以管理员身份运行。")
    return "\n".join(lines)


def repair_editable_install(*, gui: bool = False) -> tuple[bool, str]:
    """Re-run pip editable install for the current project directory."""
    root = project_root()
    extras = "[gui]" if gui else ""
    cmd = [sys.executable, "-m", "pip", "install", "-e", f"{root}{extras}"]
    logger.info("刷新 editable 安装: %s", " ".join(cmd))
    result = subprocess.run(
        cmd,
        cwd=str(root),
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    output = ((result.stdout or "") + (result.stderr or "")).strip()
    if result.returncode != 0:
        return False, output or f"pip install 失败 (exit {result.returncode})"
    return True, "Python 包注册已更新"


def refresh_shortcuts() -> tuple[bool, str]:
    """Update desktop/start-menu shortcuts to use the current app icon."""
    try:
        from setup.installer import create_shortcuts

        create_shortcuts()
        return True, "桌面与开始菜单快捷方式图标已更新"
    except Exception as exc:
        return False, f"更新快捷方式失败: {exc}"


def ensure_install_paths(*, gui: bool = False, repair_editable: bool = True) -> tuple[bool, str]:
    """Repair editable install when stale; report service issues that need admin."""
    issues = relocation_issues()
    if not issues:
        return True, ""

    messages: list[str] = []
    if repair_editable and "editable" in issues:
        ok, msg = repair_editable_install(gui=gui)
        messages.append(msg)
        if not ok:
            return False, relocation_message(issues=issues) + "\n\n" + msg
        issues = relocation_issues()

    if issues:
        return False, relocation_message(issues=issues)

    ok, shortcut_msg = refresh_shortcuts()
    if shortcut_msg:
        messages.append(shortcut_msg)
    if not ok:
        return False, "\n".join(messages)

    return True, "\n".join(messages)
