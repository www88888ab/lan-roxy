"""Build sing-box JSON for single-node TUN global proxy."""

from __future__ import annotations

from typing import Any

from lanproxy.internal.node_parser import NodeInfo

PROXY_OUTBOUND_TAG = "proxy"
TUN_INTERFACE = "LanProxy"


def build_config(node) -> dict[str, Any]:
    from lanproxy.internal.node_record import NodeRecord

    if isinstance(node, NodeRecord):
        node = node.to_node_info()
    return _build_config(node)


def _build_config(node: NodeInfo) -> dict[str, Any]:
    proxy = node_to_outbound(node)
    proxy["tag"] = PROXY_OUTBOUND_TAG
    proxy["domain_resolver"] = "local"

    bootstrap_domains = _bootstrap_domains(node)
    direct_domains = [*bootstrap_domains, "dns.google"]

    return {
        "log": {"level": "info", "timestamp": True},
        "dns": _conservative_dns(bootstrap_domains),
        "inbounds": [
            {
                "type": "tun",
                "tag": "tun-in",
                "interface_name": TUN_INTERFACE,
                "address": ["172.19.0.1/30"],
                "auto_route": True,
                "strict_route": False,
                "stack": "mixed",
            }
        ],
        "outbounds": [
            proxy,
            {"type": "direct", "tag": "direct", "domain_resolver": "local"},
            {"type": "block", "tag": "block"},
        ],
        "route": {
            "rules": [
                {"inbound": "tun-in", "action": "sniff"},
                {"protocol": "dns", "action": "hijack-dns"},
                {"domain": direct_domains, "outbound": "direct"},
                {"ip_is_private": True, "outbound": "direct"},
                {"ip_cidr": ["224.0.0.0/3", "ff00::/8"], "outbound": "direct"},
            ],
            "final": PROXY_OUTBOUND_TAG,
            "auto_detect_interface": True,
            "default_domain_resolver": "local",
        },
    }


def bootstrap_domains(node: NodeInfo) -> list[str]:
    """Domains that must resolve/connect directly to avoid proxy bootstrap loops."""
    return _bootstrap_domains(node)


def _bootstrap_domains(node: NodeInfo) -> list[str]:
    domains: list[str] = []
    for value in (node.server, node.sni, node.host):
        if value and not _looks_like_ip(value) and value not in domains:
            domains.append(value)
    return domains


def _looks_like_ip(value: str) -> bool:
    import ipaddress

    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _conservative_dns(bootstrap_domains: list[str]) -> dict[str, Any]:
    rules: list[dict[str, Any]] = []
    if bootstrap_domains:
        rules.append({"domain": bootstrap_domains, "server": "local"})
    rules.append({"domain_suffix": [".cn"], "server": "local"})
    rules.append({"domain": ["dns.google"], "server": "local"})
    return {
        "servers": [
            {"type": "local", "tag": "local"},
            {
                "type": "https",
                "tag": "remote",
                "server": "dns.google",
                "domain_resolver": "local",
                "detour": PROXY_OUTBOUND_TAG,
            },
        ],
        "rules": rules,
        "final": "remote",
        "strategy": "ipv4_only",
    }


def build_dns_config(bootstrap_domains: list[str], *, tun_mode: bool = False) -> dict[str, Any]:
    """Shared DNS builder; tun_mode kept for API compatibility."""
    return _conservative_dns(bootstrap_domains)


def node_to_outbound(node: NodeInfo) -> dict[str, Any]:
    if node.protocol == "shadowsocks":
        return {
            "type": "shadowsocks",
            "server": node.server,
            "server_port": node.port,
            "method": node.method or "aes-256-gcm",
            "password": node.password,
        }

    if node.protocol == "vmess":
        outbound: dict[str, Any] = {
            "type": "vmess",
            "server": node.server,
            "server_port": node.port,
            "uuid": node.uuid,
            "security": node.security,
            "alter_id": node.alter_id,
        }
        _apply_transport(outbound, node)
        return outbound

    if node.protocol == "vless":
        outbound = {
            "type": "vless",
            "server": node.server,
            "server_port": node.port,
            "uuid": node.uuid,
        }
        if node.flow:
            outbound["flow"] = node.flow
        _apply_transport(outbound, node)
        return outbound

    if node.protocol == "trojan":
        outbound = {
            "type": "trojan",
            "server": node.server,
            "server_port": node.port,
            "password": node.password,
        }
        _apply_transport(outbound, node)
        return outbound

    raise ValueError(f"不支持的协议: {node.protocol}")


def _apply_transport(outbound: dict[str, Any], node: NodeInfo) -> None:
    if node.tls or node.sni:
        outbound["tls"] = {
            "enabled": True,
            "server_name": node.sni or node.server,
        }

    network = (node.network or "tcp").lower()
    if network in {"ws", "websocket"}:
        headers = {"Host": node.host} if node.host else {}
        outbound["transport"] = {
            "type": "ws",
            "path": node.path or "/",
            "headers": headers,
        }
    elif network == "grpc":
        outbound["transport"] = {
            "type": "grpc",
            "service_name": node.path or node.host or "",
        }
    elif network in {"h2", "http"}:
        outbound["transport"] = {
            "type": "http",
            "host": [node.host] if node.host else [],
            "path": node.path or "/",
        }
