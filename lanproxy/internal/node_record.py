"""Node record model for storage and GUI."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from lanproxy.internal.icon_resolver import resolve_icon


@dataclass
class NodeRecord:
    id: str
    name: str
    type: str
    server: str
    port: int
    transport: str = "tcp"
    tls: bool = False
    sni: str = ""
    path: str = "/"
    host: str = ""
    udp: bool = True
    icon: str = "globe"
    uuid: str = ""
    password: str = ""
    method: str = ""
    alter_id: int = 0
    security: str = "auto"
    flow: str = ""
    latency_ms: int | None = None
    created_at: str = ""
    updated_at: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_share_url(cls, url: str) -> NodeRecord:
        from lanproxy.internal.node_parser import parse_node_url

        info = parse_node_url(url)
        now = datetime.now(UTC).isoformat()
        node_type = "ss" if info.protocol == "shadowsocks" else info.protocol
        icon = resolve_icon(info.name, node_type)
        transport = info.network if info.network not in ("tcp", "") else "tcp"
        if transport in ("websocket",):
            transport = "ws"

        return cls(
            id=str(uuid.uuid4()),
            name=info.name,
            type=node_type,
            server=info.server,
            port=info.port,
            transport=transport,
            tls=info.tls,
            sni=info.sni or info.server,
            path=info.path or "/",
            host=info.host or "",
            udp=True,
            icon=icon,
            uuid=info.uuid,
            password=info.password,
            method=info.method,
            alter_id=info.alter_id,
            security=info.security,
            flow=info.flow,
            created_at=now,
            updated_at=now,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NodeRecord:
        known = {f.name for f in cls.__dataclass_fields__.values()}
        fields = {k: v for k, v in data.items() if k in known}
        return cls(**fields)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_public_dict(self, *, selected: bool = False) -> dict[str, Any]:
        data = {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "server": self.server,
            "port": self.port,
            "transport": self.transport,
            "tls": self.tls,
            "sni": self.sni,
            "path": self.path,
            "udp": self.udp,
            "icon": self.icon,
            "latency_ms": self.latency_ms,
            "selected": selected,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        return data

    def touch(self) -> None:
        self.updated_at = datetime.now(UTC).isoformat()

    def to_node_info(self):
        from lanproxy.internal.node_parser import NodeInfo

        protocol = "shadowsocks" if self.type == "ss" else self.type
        network = self.transport
        if network == "ws":
            network = "ws"
        return NodeInfo(
            name=self.name,
            protocol=protocol,
            server=self.server,
            port=self.port,
            uuid=self.uuid,
            password=self.password,
            method=self.method,
            alter_id=self.alter_id,
            security=self.security,
            flow=self.flow,
            tls=self.tls,
            sni=self.sni,
            network=network,
            host=self.host,
            path=self.path,
        )
