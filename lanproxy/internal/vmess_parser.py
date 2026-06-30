"""VMess share link parser.

Supports:
1. Standard vmess:// base64 JSON (V2RayN)
2. Shadowrocket / QuanX style: base64(security:uuid@host:port)?query
"""

from __future__ import annotations

import base64
import json
import re
from urllib.parse import parse_qs, unquote

from lanproxy.internal.node_parser import NodeInfo


def _b64decode(data: str) -> str:
    raw = data.strip()
    for decoder in (base64.urlsafe_b64decode, base64.b64decode):
        try:
            padding = (-len(raw)) % 4
            return decoder(raw + "=" * padding).decode("utf-8")
        except Exception:
            continue
    raise ValueError("invalid base64 in vmess link")


def _split_vmess_body(uri: str) -> tuple[str, str, str]:
    rest = uri[len("vmess://") :]
    fragment = ""
    if "#" in rest:
        rest, fragment = rest.split("#", 1)
    main, _, query = rest.partition("?")
    return main, query, unquote(fragment)


def parse_vmess(uri: str) -> NodeInfo:
    main, query, fragment = _split_vmess_body(uri)
    decoded = _b64decode(main)

    if decoded.lstrip().startswith("{"):
        return _parse_json_payload(decoded, fragment=fragment)

    return _parse_query_style(decoded, query=query, fragment=fragment)


def _parse_json_payload(decoded: str, *, fragment: str) -> NodeInfo:
    payload = json.loads(decoded)
    name = fragment or str(payload.get("ps") or payload.get("remark") or "vmess")
    tls = str(payload.get("tls", "")).lower() in {"tls", "1", "true"}
    network = str(payload.get("net") or "tcp").lower()

    return NodeInfo(
        name=name,
        protocol="vmess",
        server=str(payload.get("add", "")),
        port=int(payload.get("port", 443)),
        uuid=str(payload.get("id", "")),
        alter_id=int(payload.get("aid", 0) or 0),
        security=str(payload.get("scy") or "auto"),
        tls=tls,
        sni=str(payload.get("sni") or payload.get("host") or payload.get("add") or ""),
        network=network,
        host=str(payload.get("host") or ""),
        path=str(payload.get("path") or "/"),
    )


def _parse_query_style(decoded: str, *, query: str, fragment: str) -> NodeInfo:
    """Parse auto:uuid@host:port with ?path=&remarks=&obfs=websocket style."""
    params = {k: v[0] for k, v in parse_qs(query).items()}

    cred_host = decoded
    security = "auto"
    if "@" in decoded and ":" in decoded.split("@")[0]:
        security, cred_host = decoded.split(":", 1)

    uuid = cred_host
    server = ""
    port = 443
    if "@" in cred_host:
        uuid, hostport = cred_host.rsplit("@", 1)
        match = re.match(r"^(.+):(\d+)$", hostport)
        if match:
            server, port = match.group(1), int(match.group(2))

    name = fragment or unquote(params.get("remarks", "") or params.get("remark", "") or "vmess")
    obfs = params.get("obfs", "none").lower()
    network = "ws" if obfs in {"websocket", "ws"} else params.get("type", "tcp")
    tls = params.get("tls", "0") in {"1", "true", "tls"}

    host = params.get("host", "")
    obfs_param = params.get("obfsParam", "")
    if obfs_param.startswith("{"):
        try:
            obj = json.loads(obfs_param)
            host = obj.get("Host") or host
        except json.JSONDecodeError:
            host = obfs_param or host
    elif obfs_param:
        host = obfs_param

    sni = params.get("peer") or params.get("sni") or host or server

    return NodeInfo(
        name=name,
        protocol="vmess",
        server=server,
        port=port,
        uuid=uuid,
        alter_id=int(params.get("alterId") or params.get("aid") or 0),
        security=security,
        tls=tls,
        sni=sni,
        network=network,
        host=host,
        path=params.get("path") or "/",
    )
