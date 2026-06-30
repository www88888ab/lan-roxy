"""Shared utilities for Windows LanProxy."""

from __future__ import annotations

import json
import logging
import os
import stat
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

logger = logging.getLogger("lanproxy")


class CommandError(RuntimeError):
    def __init__(self, cmd: Sequence[str], returncode: int, stderr: str) -> None:
        self.cmd = list(cmd)
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(
            f"命令失败 (exit {returncode}): {' '.join(cmd)}\n{stderr.strip()}"
        )


class AdminRequiredError(PermissionError):
    """Raised when an operation requires administrator / service privileges."""


def is_admin() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def require_admin(action: str = "此操作") -> None:
    if not is_admin():
        raise AdminRequiredError(
            f"{action}需要管理员权限，请通过 LanProxyService 或「以管理员身份运行」执行"
        )


def run_cmd(
    cmd: Sequence[str],
    *,
    check: bool = True,
    capture: bool = True,
    text: bool = True,
    env: Mapping[str, str] | None = None,
    cwd: Path | str | None = None,
) -> subprocess.CompletedProcess[str]:
    logger.debug("执行命令: %s", " ".join(cmd))
    result = subprocess.run(
        list(cmd),
        check=False,
        capture_output=capture,
        text=text,
        env=None if env is None else dict(env),
        cwd=str(cwd) if cwd is not None else None,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if check and result.returncode != 0:
        stderr = result.stderr or ""
        raise CommandError(list(cmd), result.returncode, stderr)
    return result


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def ensure_program_data_acl(root: Path) -> None:
    """Allow LocalSystem service and normal users to read/write shared data."""
    ensure_dir(root)
    grants = (
        "NT AUTHORITY\\SYSTEM:(OI)(CI)F",
        "BUILTIN\\Administrators:(OI)(CI)F",
        "BUILTIN\\Users:(OI)(CI)M",
    )
    for grant in grants:
        subprocess.run(
            ["icacls", str(root), "/grant", grant, "/T", "/C"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


def _replace_file(tmp_path: Path, path: Path) -> None:
    try:
        os.replace(tmp_path, path)
        return
    except OSError:
        content = tmp_path.read_text(encoding="utf-8")
        if path.exists():
            try:
                path.chmod(stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
            try:
                with path.open("w", encoding="utf-8") as handle:
                    handle.write(content)
                tmp_path.unlink(missing_ok=True)
                return
            except OSError:
                pass
            try:
                path.unlink()
            except OSError as exc:
                raise PermissionError(
                    f"无法覆盖 {path}（可能被占用或无写入权限）"
                ) from exc
        os.replace(tmp_path, path)


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        _replace_file(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, data: Any, *, indent: int = 2) -> None:
    content = json.dumps(data, indent=indent, ensure_ascii=False) + "\n"
    atomic_write_text(path, content)


class JsonReadError(ValueError):
    """Raised when a JSON file cannot be parsed."""


def read_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except json.JSONDecodeError as exc:
        raise JsonReadError(f"JSON 解析失败: {path} ({exc})") from exc
