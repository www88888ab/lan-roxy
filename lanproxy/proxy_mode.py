"""Resolve which proxy mode to start."""

from __future__ import annotations

from lanproxy.paths import (
    DEFAULT_PROXY_MODE,
    FALLBACK_PROXY_MODE,
    wintun_dll,
    tun_available,
)

ProxyMode = str


def resolve_start_mode(requested: str | None = None) -> tuple[str, str | None]:
    """Pick start mode; warn when TUN is requested but wintun.dll is missing."""
    mode = requested or DEFAULT_PROXY_MODE
    if mode == "tun" and not tun_available():
        dll = wintun_dll()
        return FALLBACK_PROXY_MODE, (
            "未找到 wintun.dll，无法启用 TUN 全局模式。\n"
            f"请从 https://www.wintun.net/ 下载并将 wintun.dll 放入:\n"
            f"  {dll.parent}\n\n"
            "已临时改用系统代理模式启动。"
        )
    return mode, None
