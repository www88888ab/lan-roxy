"""Build sing-box JSON for Windows (TUN + mixed/system-proxy modes)."""

from __future__ import annotations

from typing import Any, Literal

from lanproxy.internal.node_record import NodeRecord
from lanproxy.internal.singbox_config_builder import (
    PROXY_OUTBOUND_TAG,
    bootstrap_domains,
    build_config as build_tun_config,
    build_dns_config,
    node_to_outbound,
)
from lanproxy.paths import (
    DEFAULT_PROXY_MODE,
    MIXED_LISTEN_HOST,
    MIXED_LISTEN_PORT,
    TUN_INTERFACE,
)

ProxyMode = Literal["tun", "mixed"]


def build_config(node: NodeRecord, *, mode: ProxyMode | None = None) -> dict[str, Any]:
    mode = mode or DEFAULT_PROXY_MODE  # type: ignore[assignment]
    if mode == "tun":
        return _build_tun_config(node)
    return _build_mixed_config(node)


def _build_tun_config(node: NodeRecord) -> dict[str, Any]:
    cfg = build_tun_config(node)
    inbounds = cfg.get("inbounds") or []
    if inbounds:
        inbound = dict(inbounds[0])
        inbound["interface_name"] = TUN_INTERFACE
        cfg["inbounds"] = [inbound]
    return cfg


def _build_mixed_config(node: NodeRecord) -> dict[str, Any]:
    info = node.to_node_info()
    proxy = node_to_outbound(info)
    proxy["tag"] = PROXY_OUTBOUND_TAG

    boot = bootstrap_domains(info)
    direct = [*boot, "dns.google"]

    return {
        "log": {"level": "info", "timestamp": True},
        "dns": build_dns_config(boot),
        "inbounds": [
            {
                "type": "mixed",
                "tag": "mixed-in",
                "listen": MIXED_LISTEN_HOST,
                "listen_port": MIXED_LISTEN_PORT,
                "set_system_proxy": True,
            }
        ],
        "outbounds": [
            proxy,
            {"type": "direct", "tag": "direct"},
            {"type": "block", "tag": "block"},
        ],
        "route": {
            "rules": [
                {"protocol": "dns", "action": "hijack-dns"},
                {"domain": direct, "outbound": "direct"},
                {"ip_is_private": True, "outbound": "direct"},
            ],
            "final": PROXY_OUTBOUND_TAG,
            "auto_detect_interface": True,
            "default_domain_resolver": "local",
        },
    }
