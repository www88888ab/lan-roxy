"""LanProxy Windows one-click setup (register service + deps)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
VENV = ROOT / ".venv"
PYTHON = VENV / "Scripts" / "python.exe"
SERVICE_PY = ROOT / "service" / "LanProxyService.py"
SINGBOX = ROOT / "resources" / "sing-box.exe"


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
    params = " ".join(f'"{a}"' for a in sys.argv[1:])
    cmd = f'"{script}" {params}'.strip()
    ret = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, cmd, str(ROOT), 1
    )
    if ret <= 32:
        print("无法请求管理员权限，请右键「以管理员身份运行」。")
        pause()
        sys.exit(1)
    sys.exit(0)


def run(cmd: list[str], *, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    print(f"  > {' '.join(str(c) for c in cmd)}")
    result = subprocess.run(
        cmd,
        cwd=str(cwd or ROOT),
        text=True,
        capture_output=True,
    )
    if result.stdout:
        print(result.stdout.rstrip())
    if result.stderr:
        print(result.stderr.rstrip())
    if check and result.returncode != 0:
        raise RuntimeError(f"命令失败 (exit {result.returncode})")
    return result


def step(title: str) -> None:
    print()
    print(f"==> {title}")


def find_python() -> str:
    for candidate in (sys.executable, shutil.which("python"), shutil.which("python3")):
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError("未找到 Python，请先安装 Python 3.11+")


def ensure_venv() -> None:
    step("创建 Python 虚拟环境")
    py = find_python()
    if not VENV.is_dir():
        run([py, "-m", "venv", str(VENV)])
    run([str(PYTHON), "-m", "pip", "install", "--upgrade", "pip"])


def install_package() -> None:
    step("安装 LanProxy 依赖")
    run([str(PYTHON), "-m", "pip", "install", "-e", f"{ROOT}[gui]"])


def postinstall_pywin32() -> None:
    step("配置 pywin32 服务运行环境")
    from setup.service_runtime import prepare_service_runtime

    prepare_service_runtime(VENV, PYTHON)
    postinstall = VENV / "Scripts" / "pywin32_postinstall.py"
    if postinstall.is_file():
        run([str(PYTHON), str(postinstall), "-install"], check=False)


def register_service() -> None:
    step("注册 Windows 服务 LanProxyService")
    run([str(PYTHON), str(SERVICE_PY), "stop"], check=False)
    run([str(PYTHON), str(SERVICE_PY), "remove"], check=False)
    run([str(PYTHON), str(SERVICE_PY), "install"], check=False)
    sys.path.insert(0, str(ROOT))
    from lanproxy.service_ctl import is_installed

    if not is_installed():
        raise RuntimeError(
            "服务注册失败（需要管理员权限）。\n"
            "请右键「安装 LanProxy.bat」→ 以管理员身份运行"
        )
    print("  服务已注册")


def start_service() -> bool:
    step("启动 LanProxyService")
    run([str(PYTHON), str(SERVICE_PY), "start"], check=False)
    from lanproxy.service_ctl import service_state

    state = service_state()
    if state == "not_installed":
        raise RuntimeError("服务未注册，无法启动")
    if state == "running":
        print("  服务已运行")
        return True
    print(f"  警告: 服务状态为 {state}，请稍后手动启动")
    return False


def wait_service(timeout: float = 30.0) -> bool:
    step("等待服务就绪")
    sys.path.insert(0, str(ROOT))
    deadline = time.monotonic() + timeout
    last_state = ""
    while time.monotonic() < deadline:
        try:
            from lanproxy.service_ctl import service_state, wait_for_service as wait_pipe

            state = service_state()
            if state != last_state:
                print(f"  服务状态: {state}")
                last_state = state
            if state == "running" and wait_pipe(timeout=5):
                print("  服务已就绪")
                return True
        except Exception as exc:
            print(f"  等待中… ({exc})")
        time.sleep(1)
    print("  超时。请查看日志: %ProgramData%\\LanProxy\\logs\\service.log")
    return False


def init_data() -> None:
    step("初始化数据目录")
    sys.path.insert(0, str(ROOT))
    from lanproxy.paths import PROGRAM_DATA
    from lanproxy.utils import ensure_program_data_acl

    ensure_program_data_acl(PROGRAM_DATA)
    from lanproxy.service_client import ServiceClient

    resp = ServiceClient().init()
    if not resp.ok:
        print(f"  警告: {resp.error}")


def ensure_app_icon() -> Path | None:
    ico = ROOT / "resources" / "lanproxy.ico"
    if ico.is_file():
        return ico
    builder = ROOT / "scripts" / "build_app_icon.py"
    if not builder.is_file():
        return None
    try:
        run([str(PYTHON), str(builder)], check=False)
    except Exception:
        return None
    return ico if ico.is_file() else None


def create_shortcuts() -> None:
    step("创建快捷方式")
    icon = ensure_app_icon()
    pyw = VENV / "Scripts" / "pythonw.exe"
    launcher = ROOT / "LanProxy.pyw"
    if pyw.is_file() and launcher.is_file():
        target = str(pyw)
        args = f'"{launcher}"'
    else:
        target = str(PYTHON)
        args = "-m gui.main"
    workdir = str(ROOT)

    start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "LanProxy"
    start_menu.mkdir(parents=True, exist_ok=True)
    _create_lnk(start_menu / "LanProxy.lnk", target, args, workdir, icon)

    desktop = Path.home() / "Desktop"
    if desktop.is_dir():
        _create_lnk(desktop / "LanProxy.lnk", target, args, workdir, icon)
        print(f"  桌面快捷方式: {desktop / 'LanProxy.lnk'}")


def _create_lnk(
    path: Path,
    target: str,
    arguments: str,
    workdir: str,
    icon: Path | None = None,
) -> None:
    try:
        import win32com.client

        shell = win32com.client.Dispatch("WScript.Shell")
        link = shell.CreateShortCut(str(path))
        link.TargetPath = target
        if arguments:
            link.Arguments = arguments
        link.WorkingDirectory = workdir
        if icon and icon.is_file():
            link.IconLocation = f"{icon},0"
        link.Save()
        print(f"  快捷方式: {path}")
    except Exception as exc:
        print(f"  跳过快捷方式 ({exc})")


def check_resources() -> None:
    if SINGBOX.is_file():
        print(f"  sing-box: {SINGBOX}")
    else:
        print("  警告: 未找到 resources\\sing-box.exe，启动代理前请先放入该文件。")


def main() -> int:
    os.chdir(ROOT)
    print("=" * 50)
    print("  LanProxy Windows 安装 / 注册程序")
    print("=" * 50)
    print(f"  目录: {ROOT}")

    from lanproxy.install_repair import relocation_message, relocation_issues

    issues = relocation_issues()
    if issues:
        print()
        print(relocation_message(issues=issues))

    if not is_admin():
        print("\n需要管理员权限，正在请求 UAC…")
        relaunch_as_admin()
        return 0

    try:
        ensure_venv()
        install_package()
        postinstall_pywin32()
        register_service()
        started = start_service()
        if started and wait_service(timeout=30):
            print("  后台服务已就绪")
        elif started:
            print("  警告: 服务已启动但管道未就绪，打开 GUI 后点「刷新」重试")
        else:
            print("  警告: 服务已注册，请手动运行 scripts\\start-service.ps1")
        init_data()
        create_shortcuts()
        check_resources()

        print()
        print("=" * 50)
        print("  安装完成！")
        print("=" * 50)
        print("  下一步:")
        print("    1. 双击桌面/开始菜单「LanProxy」打开 GUI")
        print("    2. 点击「导入」添加节点")
        print("    3. 点击「启动」开启代理")
        print()
        print(f"  或运行: {VENV}\\Scripts\\pythonw.exe LanProxy.pyw")
        pause()
        return 0
    except Exception as exc:
        print()
        print(f"安装失败: {exc}")
        pause()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
