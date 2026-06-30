"""Node persistence for Windows (ProgramData)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from lanproxy.internal.icon_resolver import resolve_icon
from lanproxy.internal.node_record import NodeRecord
from lanproxy.paths import CURRENT_NODE_FILE, NODES_FILE
from lanproxy.utils import atomic_write_json, ensure_dir, read_json

logger = logging.getLogger("lanproxy")


class NodeStore:
    """CRUD for multi-node storage under %ProgramData%\\LanProxy."""

    def list_nodes(self) -> list[NodeRecord]:
        return self._load_all()

    def get(self, node_id: str) -> NodeRecord:
        if len(node_id) < 36:
            matches = [n for n in self._load_all() if n.id.startswith(node_id)]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise ValueError(f"节点 ID 不唯一，请使用完整 ID: {node_id}")
        for node in self._load_all():
            if node.id == node_id:
                return node
        raise ValueError(f"节点不存在: {node_id}")

    def add_many(self, nodes: list[NodeRecord]) -> list[NodeRecord]:
        existing = self._load_all()
        existing.extend(nodes)
        self._save_all(existing)
        if len(nodes) == 1 and not self.get_current_id():
            self.set_current(nodes[0].id)
        logger.info("已导入 %d 个节点", len(nodes))
        return nodes

    def delete(self, node_id: str) -> None:
        node = self.get(node_id)
        nodes = self._load_all()
        remaining = [n for n in nodes if n.id != node.id]

        current_id = self.get_current_id()
        if current_id == node.id:
            from lanproxy.service_client import ServiceClient

            if ServiceClient().is_running():
                raise RuntimeError(
                    f"节点 {node.name} 正在使用中，请先停止代理"
                )
            self._clear_current()

        self._save_all(remaining)
        logger.info("已删除节点: %s (%s)", node.name, node.id)

    def set_current(self, node_id: str) -> NodeRecord:
        node = self.get(node_id)
        ensure_dir(CURRENT_NODE_FILE.parent)
        atomic_write_json(
            CURRENT_NODE_FILE,
            {"id": node.id, "updated_at": datetime.now(UTC).isoformat()},
        )
        logger.info("当前节点: %s (%s)", node.name, node.id)
        return node

    def get_current(self) -> NodeRecord | None:
        node_id = self.get_current_id()
        if not node_id:
            return None
        try:
            return self.get(node_id)
        except ValueError:
            return None

    def get_current_id(self) -> str | None:
        if not CURRENT_NODE_FILE.is_file():
            return None
        data = read_json(CURRENT_NODE_FILE)
        return data.get("id")

    def rename(self, node_id: str, new_name: str) -> NodeRecord:
        nodes = self._load_all()
        for node in nodes:
            if node.id == node_id:
                node.name = new_name.strip()
                node.icon = resolve_icon(node.name, node.type)
                node.touch()
                self._save_all(nodes)
                logger.info("节点已重命名: %s -> %s", node_id, new_name)
                return node
        raise ValueError(f"节点不存在: {node_id}")

    def update_latency(self, node_id: str, latency_ms: int | None) -> NodeRecord:
        nodes = self._load_all()
        for node in nodes:
            if node.id == node_id:
                node.latency_ms = latency_ms
                node.touch()
                self._save_all(nodes)
                return node
        raise ValueError(f"节点不存在: {node_id}")

    def _load_all(self) -> list[NodeRecord]:
        if not NODES_FILE.is_file():
            return []
        data = read_json(NODES_FILE)
        return [NodeRecord.from_dict(item) for item in data.get("nodes", [])]

    def _save_all(self, nodes: list[NodeRecord]) -> None:
        ensure_dir(NODES_FILE.parent)
        atomic_write_json(
            NODES_FILE,
            {
                "updated_at": datetime.now(UTC).isoformat(),
                "nodes": [n.to_dict() for n in nodes],
            },
        )

    def _clear_current(self) -> None:
        if CURRENT_NODE_FILE.is_file():
            CURRENT_NODE_FILE.unlink()
