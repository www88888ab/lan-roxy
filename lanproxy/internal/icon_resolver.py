"""Resolve node icon from name and protocol."""

from __future__ import annotations

import re

REGION_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("usa", re.compile(r"美国|US\b|USA\b|🇺🇸", re.I)),
    ("japan", re.compile(r"日本|JP\b|Japan|🇯🇵", re.I)),
    ("hongkong", re.compile(r"香港|HK\b|Hong\s*Kong|🇭🇰", re.I)),
    ("singapore", re.compile(r"新加坡|SG\b|Singapore|🇸🇬", re.I)),
]

PROTOCOL_ICONS = {
    "vmess": "vmess",
    "vless": "vless",
    "trojan": "trojan",
    "ss": "ss",
    "shadowsocks": "ss",
}


def resolve_icon(name: str, node_type: str) -> str:
    for icon, pattern in REGION_RULES:
        if pattern.search(name):
            return icon
    return PROTOCOL_ICONS.get(node_type.lower(), "globe")
