"""Normalized single-node model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NodeInfo:
    name: str
    protocol: str
    server: str
    port: int
    uuid: str = ""
    password: str = ""
    method: str = ""
    alter_id: int = 0
    security: str = "auto"
    flow: str = ""
    tls: bool = False
    sni: str = ""
    network: str = "tcp"
    host: str = ""
    path: str = "/"
    extra: dict[str, Any] = field(default_factory=dict)

    def masked(self) -> dict[str, Any]:
        data = {
            "name": self.name,
            "protocol": self.protocol,
            "server": self.server,
            "port": self.port,
            "tls": self.tls,
            "sni": self.sni,
            "network": self.network,
        }
        if self.password:
            data["password"] = "***"
        if self.uuid:
            data["uuid"] = self.uuid[:8] + "..." if len(self.uuid) > 8 else "***"
        if self.method:
            data["method"] = self.method
        return data


def parse_node_url(url: str) -> NodeInfo:
    """Parse a single node share link."""
    url = url.strip()
    if url.startswith("vmess://"):
        from lanproxy.internal.vmess_parser import parse_vmess

        return parse_vmess(url)
    if url.startswith("vless://"):
        from lanproxy.internal.vless_parser import parse_vless

        return parse_vless(url)
    if url.startswith("trojan://"):
        from lanproxy.internal.trojan_parser import parse_trojan

        return parse_trojan(url)
    if url.startswith("ss://"):
        from lanproxy.internal.ss_parser import parse_ss

        return parse_ss(url)
    raise ValueError(
        "不支持的节点链接，当前支持: ss:// vmess:// vless:// trojan://"
    )
