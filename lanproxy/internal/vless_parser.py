"""VLESS share link parser."""

from __future__ import annotations

from urllib.parse import parse_qs, unquote, urlparse

from lanproxy.internal.node_parser import NodeInfo


def parse_vless(uri: str) -> NodeInfo:
    parsed = urlparse(uri)
    name = unquote(parsed.fragment or "vless")
    params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    security = params.get("security", "none")

    return NodeInfo(
        name=name,
        protocol="vless",
        server=parsed.hostname or "",
        port=parsed.port or 443,
        uuid=unquote(parsed.username or ""),
        flow=params.get("flow", ""),
        tls=security in {"tls", "reality"},
        sni=params.get("sni", "") or parsed.hostname or "",
        network=params.get("type", "tcp"),
        host=params.get("host", ""),
        path=unquote(params.get("path", "/")),
    )
