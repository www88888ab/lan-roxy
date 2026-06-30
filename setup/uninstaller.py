"""Uninstall LanProxy service (keep node data by default)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"
PYTHON = VENV / "Scripts" / "python.exe"
SERVICE_PY = ROOT / "service" / "LanProxyService.py"


def pause(msg: str = "按 Enter 关闭…") -> None:
    try:
        input(msg)
    except EOFError:
        pass


def is_admin() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> None:
    import ctypes

    script = Path(__file__).resolve()
    ret = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, f'"{script}"', str(ROOT), 1
    )
    if ret <= 32:
        print("无法请求管理员权限。")
        pause()
        sys.exit(1)
    sys.exit(0)


def main() -> int:
    os.chdir(ROOT)
    print("LanProxy 卸载服务")

    if not is_admin():
        print("需要管理员权限…")
        relaunch_as_admin()
        return 0

    if not PYTHON.is_file():
        print("未找到 .venv，跳过服务卸载。")
        pause()
        return 0

    import subprocess

    for action in ("stop", "remove"):
        subprocess.run([str(PYTHON), str(SERVICE_PY), action], cwd=ROOT)

    for path in (
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "LanProxy",
        Path.home() / "Desktop" / "LanProxy.lnk",
    ):
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            import shutil

            shutil.rmtree(path, ignore_errors=True)

    print("服务已卸载（节点数据保留在 %ProgramData%\\LanProxy）。")
    pause()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
