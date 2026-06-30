"""Shadowsocks share link parser (SIP002 + legacy base64)."""

from __future__ import annotations

import base64
from urllib.parse import unquote, urlparse

from lanproxy.internal.node_parser import NodeInfo


def _b64decode(data: str) -> str:
    padding = (-len(data)) % 4
    return base64.urlsafe_b64decode(data + "=" * padding).decode("utf-8")


def parse_ss(uri: str) -> NodeInfo:
    parsed = urlparse(uri)
    name = unquote(parsed.fragment or "ss")
    method = ""
    password = ""
    server = parsed.hostname or ""
    port = parsed.port or 8388

    if parsed.username:
        userinfo = unquote(parsed.username)
        try:
            decoded = _b64decode(userinfo)
            if "@" in decoded:
                cred, hostport = decoded.rsplit("@", 1)
                method, password = cred.split(":", 1)
                if ":" in hostport:
                    server, port_str = hostport.rsplit(":", 1)
                    port = int(port_str)
            else:
                method, password = decoded.split(":", 1)
        except Exception:
            if ":" in userinfo:
                method, password = userinfo.split(":", 1)

    return NodeInfo(
        name=name,
        protocol="shadowsocks",
        server=server,
        port=port,
        method=method,
        password=password,
    )
