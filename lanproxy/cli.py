"""LanProxy Windows CLI."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from lanproxy import __version__
from lanproxy.config_generator import build_config
from lanproxy.node_store import NodeStore
from lanproxy.parser import import_source
from lanproxy.service_client import ServiceClient
from lanproxy.status import collect_status, format_status_text
from lanproxy.paths import DEFAULT_PROXY_MODE
from lanproxy.proxy_mode import resolve_start_mode


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lanproxy", description="LanProxy — Windows 全局代理")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init")
    imp = sub.add_parser("import", help="导入节点或订阅")
    imp.add_argument("source")

    n = sub.add_parser("node")
    ns = n.add_subparsers(dest="node_cmd", required=True)
    list_p = ns.add_parser("list")
    list_p.add_argument("--json", action="store_true")
    show_p = ns.add_parser("show")
    show_p.add_argument("node_id")
    del_p = ns.add_parser("delete")
    del_p.add_argument("node_id")
    use_p = ns.add_parser("use")
    use_p.add_argument("node_id")
    ren_p = ns.add_parser("rename")
    ren_p.add_argument("node_id")
    ren_p.add_argument("new_name")
    test_p = ns.add_parser("test")
    test_p.add_argument("node_id")

    cfg = sub.add_parser("config")
    cfg_sub = cfg.add_subparsers(dest="config_cmd", required=True)
    gen = cfg_sub.add_parser("generate")
    gen.add_argument("--mode", choices=("mixed", "tun"), default=DEFAULT_PROXY_MODE)

    start_p = sub.add_parser("start")
    start_p.add_argument("--mode", choices=("mixed", "tun"), default=DEFAULT_PROXY_MODE)
    sub.add_parser("stop")
    sub.add_parser("status")
    sub.add_parser("repair", help="修复移动目录后的安装路径")
    logs_p = sub.add_parser("logs")
    logs_p.add_argument("-n", "--lines", type=int, default=100)
    sub.add_parser("gui", help="启动图形界面")
    return p


def _client() -> ServiceClient:
    return ServiceClient()


def cmd_init(_: argparse.Namespace) -> int:
    resp = _client().init()
    if not resp.ok:
        print(f"错误: {resp.error}", file=sys.stderr)
        return 1
    print("LanProxy 初始化完成")
    print(f"  数据目录: {resp.data.get('program_data')}")
    print("下一步: lanproxy import \"<node-url>\"")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    store = NodeStore()
    nodes = import_source(args.source)
    added = store.add_many(nodes)
    for node in added:
        print(f"  + [{node.icon}] {node.name} ({node.type}) {node.server}:{node.port}  id={node.id[:8]}...")
    print(f"共导入 {len(added)} 个节点")
    return 0


def cmd_node(args: argparse.Namespace) -> int:
    store = NodeStore()
    current_id = store.get_current_id()

    if args.node_cmd == "list":
        nodes = store.list_nodes()
        if args.json:
            payload = [n.to_public_dict(selected=n.id == current_id) for n in nodes]
            print(json.dumps(payload, ensure_ascii=False))
            return 0
        if not nodes:
            print("暂无节点，请运行: lanproxy import \"<url>\"")
            return 0
        for node in nodes:
            sel = " *" if node.id == current_id else ""
            lat = f" {node.latency_ms}ms" if node.latency_ms is not None else ""
            print(
                f"{node.id[:8]}  [{node.icon:10}] [{node.type:6}] {node.name}  "
                f"{node.server}:{node.port}{lat}{sel}"
            )
        return 0

    if args.node_cmd == "test":
        node = store.get(args.node_id)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(build_config(node), tmp, indent=2)
            tmp_path = Path(tmp.name)
        try:
            from lanproxy.paths import singbox_binary
            from lanproxy.utils import run_cmd

            binary = singbox_binary()
            if not binary.is_file():
                raise FileNotFoundError(f"未找到 sing-box: {binary}")
            run_cmd([str(binary), "check", "-c", str(tmp_path)], check=True)
            print(f"节点校验通过: {node.name}")
        finally:
            tmp_path.unlink(missing_ok=True)
        return 0

    if args.node_cmd == "show":
        node = store.get(args.node_id)
        print(json.dumps(node.to_public_dict(selected=node.id == current_id), indent=2, ensure_ascii=False))
        return 0

    if args.node_cmd == "delete":
        store.delete(args.node_id)
        print(f"已删除节点: {args.node_id[:8]}...")
        return 0

    if args.node_cmd == "use":
        node = store.set_current(args.node_id)
        print(f"已选择节点: {node.name} ({node.id[:8]}...)")
        if _client().is_running():
            print("提示: 运行 lanproxy start 使新节点生效")
        return 0

    if args.node_cmd == "rename":
        node = store.rename(args.node_id, args.new_name)
        print(f"已重命名为: {node.name}")
        return 0

    raise ValueError(f"未知 node 子命令: {args.node_cmd}")


def cmd_config_generate(args: argparse.Namespace) -> int:
    resp = _client().generate_config(mode=args.mode)
    if not resp.ok:
        print(f"错误: {resp.error}", file=sys.stderr)
        return 1
    print(f"已生成配置 (节点: {resp.data.get('node')}, 模式: {resp.data.get('mode')})")
    return 0


def cmd_start(args: argparse.Namespace) -> int:
    mode, notice = resolve_start_mode(args.mode)
    if notice:
        print(notice, file=sys.stderr)
    resp = _client().start(mode=mode)
    if not resp.ok:
        print(f"错误: {resp.error}", file=sys.stderr)
        return 1
    print(f"代理已启动: {resp.data.get('node')} [{resp.data.get('mode')}]")
    return 0


def cmd_stop(_: argparse.Namespace) -> int:
    resp = _client().stop()
    if not resp.ok:
        print(f"错误: {resp.error}", file=sys.stderr)
        return 1
    print("代理已停止，系统代理已清理")
    return 0


def cmd_repair(_: argparse.Namespace) -> int:
    from lanproxy.install_repair import ensure_install_paths, refresh_shortcuts, relocation_issues

    issues = relocation_issues()
    if not issues:
        ok, msg = refresh_shortcuts()
        print(msg or "安装路径正常，无需修复。")
        return 0 if ok else 1
    ok, msg = ensure_install_paths(gui=True)
    print(msg)
    return 0 if ok else 1


def cmd_status(_: argparse.Namespace) -> int:
    print(format_status_text(collect_status()))
    return 0


def cmd_logs(args: argparse.Namespace) -> int:
    resp = _client().get_logs(lines=args.lines)
    if not resp.ok:
        print(f"错误: {resp.error}", file=sys.stderr)
        return 1
    print(resp.data.get("text", ""))
    return 0


def cmd_gui(_: argparse.Namespace) -> int:
    from gui.main import main as gui_main

    return gui_main()


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "import":
            return cmd_import(args)
        if args.command == "node":
            return cmd_node(args)
        if args.command == "config":
            return cmd_config_generate(args)
        return {
            "init": cmd_init,
            "start": cmd_start,
            "stop": cmd_stop,
            "status": cmd_status,
            "repair": cmd_repair,
            "logs": cmd_logs,
            "gui": cmd_gui,
        }[args.command](args)
    except (RuntimeError, FileNotFoundError, ValueError, PermissionError, JsonReadError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
