"""Aggregate status for CLI and GUI."""

from __future__ import annotations

from lanproxy.config_generator import ProxyMode
from lanproxy.node_store import NodeStore
from lanproxy.paths import LOG_FILE, SINGBOX_CONFIG, singbox_binary
from lanproxy.service_client import ServiceClient
from lanproxy.service_ctl import service_state


def collect_status() -> dict:
    store = NodeStore()
    client = ServiceClient()
    svc = client.status()
    svc_data = svc.data if svc.ok else {}

    current = store.get_current()
    nodes = store.list_nodes()

    return {
        "win_service": service_state(),
        "service_reachable": svc.ok,
        "service_error": svc.error if not svc.ok else "",
        "running": bool(svc_data.get("running")),
        "mode": svc_data.get("mode"),
        "pid": svc_data.get("pid"),
        "singbox_path": str(singbox_binary()),
        "config_path": str(SINGBOX_CONFIG),
        "log_path": str(LOG_FILE),
        "node_count": len(nodes),
        "current_node": current.to_public_dict(selected=True) if current else None,
        "nodes": [
            n.to_public_dict(selected=current is not None and n.id == current.id)
            for n in nodes
        ],
    }


def format_status_text(data: dict) -> str:
    mode = data.get("mode")
    mode_label = "全局 (TUN)" if mode == "tun" else "系统代理" if mode == "mixed" else "—"
    lines = [
        "LanProxy 状态 (Windows):",
        f"  模式:     {mode_label}",
        f"  服务:     {'运行中' if data.get('running') else '已停止'}",
        f"  模式:     {data.get('mode') or '—'}",
        f"  sing-box: {data.get('singbox_path', '—')}",
        f"  节点数:   {data.get('node_count', 0)}",
    ]
    current = data.get("current_node")
    if current:
        lines.append(
            f"  当前节点: [{current.get('icon')}] {current.get('name')} ({current.get('type')})"
        )
    else:
        lines.append("  当前节点: 未选择")
    if data.get("service_error"):
        lines.append(f"  服务提示: {data['service_error']}")
    return "\n".join(lines)
