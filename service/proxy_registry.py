"""Windows system proxy registry helpers."""

from __future__ import annotations

import json
import logging
import winreg

from lanproxy.paths import MIXED_LISTEN_HOST, MIXED_LISTEN_PORT, PROXY_SNAPSHOT_FILE
from lanproxy.utils import atomic_write_json, read_json

logger = logging.getLogger("lanproxy")

INTERNET_SETTINGS = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
PROXY_SERVER = f"{MIXED_LISTEN_HOST}:{MIXED_LISTEN_PORT}"


def _open_settings(*, write: bool = False) -> winreg.HKEYType:
    access = winreg.KEY_READ | winreg.KEY_WRITE if write else winreg.KEY_READ
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, INTERNET_SETTINGS, 0, access)


def read_proxy_state() -> dict:
    with _open_settings() as key:
        proxy_enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
        try:
            proxy_server = winreg.QueryValueEx(key, "ProxyServer")[0]
        except FileNotFoundError:
            proxy_server = ""
        try:
            proxy_override = winreg.QueryValueEx(key, "ProxyOverride")[0]
        except FileNotFoundError:
            proxy_override = ""
    return {
        "ProxyEnable": int(proxy_enable),
        "ProxyServer": str(proxy_server),
        "ProxyOverride": str(proxy_override),
    }


def save_snapshot() -> None:
    atomic_write_json(PROXY_SNAPSHOT_FILE, read_proxy_state())


def restore_snapshot() -> None:
    if not PROXY_SNAPSHOT_FILE.is_file():
        logger.warning("无系统代理快照，跳过恢复")
        return
    data = read_json(PROXY_SNAPSHOT_FILE)
    with _open_settings(write=True) as key:
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, int(data.get("ProxyEnable", 0)))
        if data.get("ProxyServer"):
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, str(data["ProxyServer"]))
        if "ProxyOverride" in data:
            winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, str(data["ProxyOverride"]))
    _notify_settings_changed()
    logger.info("已恢复系统代理设置")


def set_system_proxy(*, enable: bool = True) -> None:
    with _open_settings(write=True) as key:
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1 if enable else 0)
        if enable:
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, PROXY_SERVER)
            winreg.SetValueEx(
                key,
                "ProxyOverride",
                0,
                winreg.REG_SZ,
                "localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;172.20.*;"
                "172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;172.26.*;172.27.*;"
                "172.28.*;172.29.*;172.30.*;172.31.*;192.168.*;<local>",
            )
    _notify_settings_changed()
    logger.info("系统代理已%s", "启用" if enable else "关闭")


def clear_system_proxy() -> None:
    restore_snapshot()


def _notify_settings_changed() -> None:
    import ctypes

    internet_option_settings_changed = 39
    internet_option_refresh = 37
    wininet = ctypes.windll.wininet
    wininet.InternetSetOptionW(0, internet_option_settings_changed, 0, 0)
    wininet.InternetSetOptionW(0, internet_option_refresh, 0, 0)
