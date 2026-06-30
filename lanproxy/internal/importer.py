"""Unified import: share links and HTTP(S) subscription/Clash YAML."""

from __future__ import annotations

import base64
import logging
import ssl
import urllib.error
import urllib.request

import yaml

from lanproxy.internal.icon_resolver import resolve_icon
from lanproxy.internal.node_record import NodeRecord

logger = logging.getLogger("lanproxy")

SHARE_PREFIXES = ("vmess://", "vless://", "trojan://", "ss://")

try:
    from lanproxy import __version__ as _APP_VERSION
except ImportError:
    _APP_VERSION = "0.1.0"

USER_AGENT = f"Clash/1.0 LanProxy/{_APP_VERSION}"


def import_source(source: str) -> list[NodeRecord]:
    source = source.strip()
    if source.startswith(SHARE_PREFIXES):
        return [NodeRecord.from_share_url(source)]
    if source.startswith(("http://", "https://")):
        return _import_from_url(source)
    raise ValueError(
        "无法识别输入，请提供节点链接 (ss/vmess/vless/trojan) 或 http(s) 订阅 URL"
    )


def _import_from_url(url: str) -> list[NodeRecord]:
    body = _fetch(url)
    text = body.strip()
    if text.startswith("{"):
        import json

        try:
            payload = json.loads(text)
            if "msg" in payload:
                raise RuntimeError(f"订阅服务端错误: {payload.get('msg')}")
        except json.JSONDecodeError:
            pass

    if not text.startswith("proxies:"):
        try:
            padding = (-len(text)) % 4
            text = base64.b64decode(text + "=" * padding).decode("utf-8")
        except Exception:
            pass

    return _parse_clash_yaml(text)


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=60, context=ctx) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="replace")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"拉取 URL 失败: {exc}") from exc


def _parse_clash_yaml(text: str) -> list[NodeRecord]:
    data = yaml.safe_load(text)
    if not isinstance(data, dict) or "proxies" not in data:
        raise ValueError("URL 内容不是有效的 Clash YAML 订阅")

    nodes: list[NodeRecord] = []
    for item in data.get("proxies") or []:
        node = _clash_proxy_to_record(item)
        if node:
            nodes.append(node)

    if not nodes:
        raise ValueError("订阅中未找到可用节点")
    logger.info("从订阅导入 %d 个节点", len(nodes))
    return nodes


def _clash_proxy_to_record(item: dict) -> NodeRecord | None:
    import uuid
    from datetime import UTC, datetime

    ptype = str(item.get("type", "")).lower()
    if ptype == "shadowsocks":
        ptype = "ss"
    if ptype not in {"ss", "vmess", "vless", "trojan"}:
        return None

    server = str(item.get("server", ""))
    port = int(item.get("port", 0) or 0)
    if not server or not port:
        return None

    name = str(item.get("name", f"{ptype}-{server}"))
    now = datetime.now(UTC).isoformat()
    network = str(item.get("network") or "tcp")
    ws_opts = item.get("ws-opts") or {}

    return NodeRecord(
        id=str(uuid.uuid4()),
        name=name,
        type=ptype,
        server=server,
        port=port,
        transport="ws" if network in {"ws", "websocket"} else network,
        tls=bool(item.get("tls")),
        sni=str(item.get("servername") or item.get("sni") or server),
        path=str(ws_opts.get("path") or item.get("path") or "/"),
        host=str(ws_opts.get("headers", {}).get("Host") or item.get("host") or ""),
        uuid=str(item.get("uuid", "")),
        password=str(item.get("password", "")),
        method=str(item.get("cipher") or item.get("method") or ""),
        alter_id=int(item.get("alterId") or 0),
        security=str(item.get("cipher") or "auto"),
        flow=str(item.get("flow") or ""),
        icon=resolve_icon(name, ptype),
        created_at=now,
        updated_at=now,
    )
