"""Trojan share link parser."""

from __future__ import annotations

from urllib.parse import parse_qs, unquote, urlparse

from lanproxy.internal.node_parser import NodeInfo


def parse_trojan(uri: str) -> NodeInfo:
    parsed = urlparse(uri)
    name = unquote(parsed.fragment or "trojan")
    params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    security = params.get("security", "tls")

    return NodeInfo(
        name=name,
        protocol="trojan",
        server=parsed.hostname or "",
        port=parsed.port or 443,
        password=unquote(parsed.username or ""),
        tls=security in {"tls", "reality", "1", "true"},
        sni=params.get("sni", "") or parsed.hostname or "",
        network=params.get("type", "tcp"),
        host=params.get("host", ""),
        path=unquote(params.get("path", "/")),
    )
