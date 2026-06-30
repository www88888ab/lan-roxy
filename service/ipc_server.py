"""Named pipe IPC server for LanProxyService."""

from __future__ import annotations

import json
import logging
import shutil
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from lanproxy.config_generator import ProxyMode, build_config
from lanproxy.node_store import NodeStore
from lanproxy.paths import (
    CONFIG_BACKUP_DIR,
    DEFAULT_PROXY_MODE,
    LOG_DIR,
    PROGRAM_DATA,
    SERVICE_STATE_DIR,
    SINGBOX_CONFIG,
    SINGBOX_CONFIG_DIR,
    icons_dir,
)
from lanproxy.utils import atomic_write_json, ensure_dir, ensure_program_data_acl, read_json

logger = logging.getLogger("lanproxy")


class ServiceCore:
    """Business logic executed inside LanProxyService."""

    def __init__(self) -> None:
        from service.proxy_registry import clear_system_proxy, save_snapshot
        from service.singbox_runner import SingBoxRunner

        self.runner = SingBoxRunner()
        self.store = NodeStore()
        self._save_snapshot = save_snapshot
        self._clear_system_proxy = clear_system_proxy
        self._state: dict[str, Any] = {}
        self._load_persisted_state()

    def handle(self, command: str, params: dict[str, Any]) -> dict[str, Any]:
        handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "ping": self._cmd_ping,
            "init": self._cmd_init,
            "start": self._cmd_start,
            "stop": self._cmd_stop,
            "status": self._cmd_status,
            "generate_config": self._cmd_generate_config,
            "check_config": self._cmd_check_config,
            "get_logs": self._cmd_get_logs,
        }
        handler = handlers.get(command)
        if handler is None:
            return {"ok": False, "error": f"未知命令: {command}", "data": {}}
        try:
            return handler(params)
        except Exception as exc:
            logger.exception("命令 %s 失败", command)
            return {"ok": False, "error": str(exc), "data": {}}

    def _cmd_ping(self, _: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "data": {"message": "pong"}}

    def _cmd_init(self, _: dict[str, Any]) -> dict[str, Any]:
        for path in (PROGRAM_DATA, SERVICE_STATE_DIR, SINGBOX_CONFIG_DIR, CONFIG_BACKUP_DIR, LOG_DIR):
            ensure_dir(path)
        ensure_program_data_acl(PROGRAM_DATA)
        dst_icons = PROGRAM_DATA / "icons"
        src_icons = icons_dir()
        if src_icons.is_dir() and not dst_icons.exists():
            shutil.copytree(src_icons, dst_icons)
        return {"ok": True, "data": {"program_data": str(PROGRAM_DATA)}}

    def _cmd_generate_config(self, params: dict[str, Any]) -> dict[str, Any]:
        from lanproxy.proxy_mode import resolve_start_mode

        mode, _ = resolve_start_mode(str(params.get("mode") or DEFAULT_PROXY_MODE))
        node = self._require_current_node()
        self._backup_config()
        atomic_write_json(SINGBOX_CONFIG, build_config(node, mode=mode))  # type: ignore[arg-type]
        self.runner.check_config(SINGBOX_CONFIG)
        return {"ok": True, "data": {"config": str(SINGBOX_CONFIG), "node": node.name, "mode": mode}}

    def _cmd_check_config(self, _: dict[str, Any]) -> dict[str, Any]:
        self.runner.check_config(SINGBOX_CONFIG)
        return {"ok": True, "data": {}}

    def _cmd_start(self, params: dict[str, Any]) -> dict[str, Any]:
        from lanproxy.proxy_mode import resolve_start_mode

        mode_str, _ = resolve_start_mode(str(params.get("mode") or DEFAULT_PROXY_MODE))
        mode: ProxyMode = "tun" if mode_str == "tun" else "mixed"
        node = self._require_current_node()
        self._backup_config()
        atomic_write_json(SINGBOX_CONFIG, build_config(node, mode=mode))
        self.runner.check_config(SINGBOX_CONFIG)

        if mode == "mixed":
            try:
                self._save_snapshot()
            except OSError as exc:
                logger.warning("无法保存系统代理快照: %s", exc)
        try:
            pid = self.runner.start(mode=mode)
        except Exception as exc:
            if mode == "mixed":
                self._clear_system_proxy()
            raise RuntimeError(f"启动失败: {exc}") from exc
        self._write_state(running=True, mode=mode, pid=pid, node_id=node.id)
        return {"ok": True, "data": {"pid": pid, "mode": mode, "node": node.name}}

    def _cmd_stop(self, _: dict[str, Any]) -> dict[str, Any]:
        state = self._read_state()
        self.runner.stop()
        if state.get("mode") == "mixed":
            self._clear_system_proxy()
        self._write_state(running=False, mode=None, pid=None, node_id=self.store.get_current_id())
        return {"ok": True, "data": {"stopped": True}}

    def _sync_if_crashed(self) -> dict[str, Any]:
        state = self._read_state()
        if not self.runner.is_running() and state.get("running"):
            logger.warning("sing-box 已退出，清理代理状态")
            if state.get("mode") == "mixed":
                self._clear_system_proxy()
            self._write_state(
                running=False,
                mode=None,
                pid=None,
                node_id=state.get("node_id"),
            )
            return self._read_state()
        return state

    def _cmd_status(self, _: dict[str, Any]) -> dict[str, Any]:
        state = self._sync_if_crashed()
        running = self.runner.is_running()
        return {
            "ok": True,
            "data": {
                "running": running,
                "pid": self.runner.pid,
                "mode": state.get("mode"),
                "node_id": state.get("node_id"),
            },
        }

    def _cmd_get_logs(self, params: dict[str, Any]) -> dict[str, Any]:
        lines = int(params.get("lines") or 200)
        return {"ok": True, "data": {"text": self.runner.tail_log(lines)}}

    def _require_current_node(self):
        node = self.store.get_current()
        if node is None:
            nodes = self.store.list_nodes()
            if not nodes:
                raise FileNotFoundError("无节点，请先导入节点")
            node = self.store.set_current(nodes[0].id)
        return node

    def _backup_config(self) -> None:
        if not SINGBOX_CONFIG.is_file():
            return
        ensure_dir(CONFIG_BACKUP_DIR)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        dest = CONFIG_BACKUP_DIR / f"config.json.{stamp}.bak"
        dest.write_text(SINGBOX_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
        (CONFIG_BACKUP_DIR / "latest").write_text(dest.name, encoding="utf-8")

    def _load_persisted_state(self) -> None:
        from lanproxy.paths import LEGACY_SERVICE_STATE_FILE, SERVICE_STATE_FILE

        for path in (SERVICE_STATE_FILE, LEGACY_SERVICE_STATE_FILE):
            if not path.is_file():
                continue
            try:
                self._state = read_json(path)
                return
            except Exception as exc:
                logger.warning("读取状态文件失败 %s: %s", path, exc)

    def _write_state(
        self,
        *,
        running: bool,
        mode: str | None,
        pid: int | None,
        node_id: str | None,
    ) -> None:
        from lanproxy.paths import SERVICE_STATE_FILE

        self._state = {
            "running": running,
            "mode": mode,
            "pid": pid,
            "node_id": node_id,
            "updated_at": datetime.now(UTC).isoformat(),
        }
        try:
            ensure_dir(SERVICE_STATE_FILE.parent)
            atomic_write_json(SERVICE_STATE_FILE, self._state)
        except OSError as exc:
            logger.warning("状态文件写入失败（已保留内存状态）: %s", exc)

    def _read_state(self) -> dict[str, Any]:
        return dict(self._state)


class PipeServer:
    def __init__(self, core: ServiceCore) -> None:
        self.core = core
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._serve_loop, name="LanProxyPipe", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _serve_loop(self) -> None:
        import win32file
        import win32pipe
        import pywintypes

        from lanproxy.paths import PIPE_NAME

        security = None
        try:
            from lanproxy.pipe_acl import pipe_security_attributes

            security = pipe_security_attributes()
            logger.info("命名管道 ACL 已配置")
        except Exception:
            logger.exception("命名管道 ACL 配置失败，使用默认权限（GUI 可能无法连接）")

        while not self._stop.is_set():
            pipe = None
            try:
                pipe = win32pipe.CreateNamedPipe(
                    PIPE_NAME,
                    win32pipe.PIPE_ACCESS_DUPLEX,
                    win32pipe.PIPE_TYPE_MESSAGE
                    | win32pipe.PIPE_READMODE_MESSAGE
                    | win32pipe.PIPE_WAIT,
                    win32pipe.PIPE_UNLIMITED_INSTANCES,
                    65536,
                    65536,
                    0,
                    security,
                )
                win32pipe.ConnectNamedPipe(pipe, None)
                _result, raw = win32file.ReadFile(pipe, 65536)
                text = raw.decode("utf-8", errors="replace").strip()
                request = json.loads(text.splitlines()[0]) if text else {}
                response = self.core.handle(
                    str(request.get("command", "")),
                    dict(request.get("params") or {}),
                )
                payload = (json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8")
                win32file.WriteFile(pipe, payload)
                win32file.FlushFileBuffers(pipe)
                win32pipe.DisconnectNamedPipe(pipe)
            except pywintypes.error as exc:
                if exc.winerror != 109:  # pipe ended
                    logger.error("命名管道错误: %s", exc)
                self._stop.wait(0.2)
            except Exception as exc:
                logger.exception("管道请求处理失败: %s", exc)
                if pipe is not None:
                    try:
                        err = {"ok": False, "error": str(exc), "data": {}}
                        win32file.WriteFile(pipe, (json.dumps(err) + "\n").encode("utf-8"))
                        win32pipe.DisconnectNamedPipe(pipe)
                    except Exception:
                        pass
            finally:
                if pipe is not None:
                    try:
                        win32file.CloseHandle(pipe)
                    except Exception:
                        pass
