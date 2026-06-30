"""Filesystem paths for LanProxy on Windows."""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROGRAM_DATA = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "LanProxy"

NODES_FILE = PROGRAM_DATA / "nodes.json"
CURRENT_NODE_FILE = PROGRAM_DATA / "current_node.json"
SINGBOX_CONFIG_DIR = PROGRAM_DATA / "sing-box"
SINGBOX_CONFIG = SINGBOX_CONFIG_DIR / "config.json"
CONFIG_BACKUP_DIR = PROGRAM_DATA / "config-backups"
LOG_DIR = PROGRAM_DATA / "logs"
LOG_FILE = LOG_DIR / "lanproxy.log"
SERVICE_STATE_DIR = PROGRAM_DATA / "service"
SERVICE_STATE_FILE = SERVICE_STATE_DIR / "state.json"
LEGACY_SERVICE_STATE_FILE = PROGRAM_DATA / "service_state.json"
PROXY_SNAPSHOT_FILE = PROGRAM_DATA / "proxy_snapshot.json"

MIXED_LISTEN_HOST = "127.0.0.1"
MIXED_LISTEN_PORT = 7890

PROXY_OUTBOUND_TAG = "proxy"
TUN_INTERFACE = "LanProxy"

DEFAULT_PROXY_MODE = "tun"
FALLBACK_PROXY_MODE = "mixed"

SERVICE_NAME = "LanProxyService"
PIPE_NAME = r"\\.\pipe\LanProxyService"


def _read_project_name(pyproject: Path) -> str | None:
    try:
        text = pyproject.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("name") and "=" in stripped:
            return stripped.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def project_root_from_venv() -> Path | None:
    """Return project root when running from a local .venv."""
    prefix = Path(sys.prefix).resolve()
    if prefix.name != ".venv":
        return None
    root = prefix.parent
    marker = root / "pyproject.toml"
    if not marker.is_file():
        return None
    if _read_project_name(marker) == "lanproxy-windows":
        return root
    return None


def project_root() -> Path:
    """Return project root; survives folder rename when run from local .venv."""
    venv_root = project_root_from_venv()
    if venv_root is not None:
        return venv_root

    root = Path(__file__).resolve().parent.parent
    if (root / "pyproject.toml").is_file():
        return root

    for candidate in Path(__file__).resolve().parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return root


def resources_dir() -> Path:
    root = project_root() / "resources"
    if root.is_dir():
        return root
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "resources"
    return root


def singbox_binary() -> Path:
    bundled = resources_dir() / "sing-box.exe"
    if bundled.is_file():
        return bundled
    return Path("sing-box.exe")


def wintun_dll() -> Path:
    return resources_dir() / "wintun.dll"


def icons_dir() -> Path:
    bundled = resources_dir() / "icons"
    if bundled.is_dir():
        return bundled
    return PROGRAM_DATA / "icons"


def app_icon_path() -> Path:
    """Return the LanProxy application icon (.ico preferred on Windows)."""
    resources = resources_dir()
    ico = resources / "lanproxy.ico"
    if ico.is_file():
        return ico
    svg = resources / "lanproxy.svg"
    if svg.is_file():
        return svg
    return icons_dir() / "globe.svg"


def tun_available() -> bool:
    """True when wintun.dll is bundled for TUN global mode."""
    return wintun_dll().is_file()
