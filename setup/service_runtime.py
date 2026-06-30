"""Prepare pywin32 Windows service runtime DLLs in venv."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def _python_version_tag(python_exe: Path | None) -> str:
    if python_exe and python_exe.is_file():
        parts = subprocess.check_output(
            [str(python_exe), "-c", "import sys; print(sys.version_info.major, sys.version_info.minor)"],
            text=True,
        ).strip().split()
        major, minor = int(parts[0]), int(parts[1])
    else:
        major, minor = sys.version_info.major, sys.version_info.minor
    return f"{major}{minor}"


def _dll_candidates(python_exe: Path | None) -> list[str]:
    tag = _python_version_tag(python_exe)
    return [
        f"pywintypes{tag}.dll",
        f"pythoncom{tag}.dll",
        f"python{tag}.dll",
        "python3.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
    ]


def prepare_service_runtime(venv: Path, python_exe: Path | None = None) -> None:
    """Copy DLLs next to pythonservice.exe so SCM can start the service."""
    pythonservice = venv / "pythonservice.exe"
    if not pythonservice.is_file():
        return

    if python_exe and python_exe.is_file():
        base = Path(
            subprocess.check_output(
                [str(python_exe), "-c", "import sys; print(sys.base_prefix)"],
                text=True,
            ).strip()
        )
    else:
        base = Path(sys.base_prefix)

    pywin32_dir = venv / "Lib" / "site-packages" / "pywin32_system32"
    copied: list[str] = []
    for name in _dll_candidates(python_exe):
        dest = venv / name
        if dest.is_file():
            copied.append(name)
            continue
        for src in (pywin32_dir / name, base / name):
            if src.is_file():
                shutil.copy2(src, dest)
                copied.append(name)
                break

    if "pywintypes" not in "".join(copied):
        for src in pywin32_dir.glob("pywintypes*.dll"):
            shutil.copy2(src, venv / src.name)
            break
