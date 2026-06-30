"""IPC client for LanProxyService (named pipe)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("lanproxy")


@dataclass
class ServiceResponse:
    ok: bool
    data: dict[str, Any]
    error: str = ""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ServiceResponse:
        return cls(
            ok=bool(payload.get("ok")),
            data=payload.get("data") or {},
            error=str(payload.get("error") or ""),
        )


class ServiceClient:
    """Talk to LanProxyService over a named pipe."""

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def call(self, command: str, **params: Any) -> ServiceResponse:
        request = {"command": command, "params": params}
        payload = (json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8")
        return self._pipe_call(payload)

    def _pipe_call(self, payload: bytes) -> ServiceResponse:
        from lanproxy.paths import PIPE_NAME

        try:
            import win32file
            import pywintypes
        except ImportError as exc:
            raise RuntimeError(
                "缺少 pywin32，请运行: pip install pywin32"
            ) from exc

        handle = None
        try:
            handle = win32file.CreateFile(
                PIPE_NAME,
                win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                0,
                None,
                win32file.OPEN_EXISTING,
                0,
                None,
            )
            win32file.WriteFile(handle, payload)
            _result, raw = win32file.ReadFile(handle, 65536)
            text = raw.decode("utf-8", errors="replace").strip()
            if not text:
                return ServiceResponse(False, {}, "服务无响应")
            return ServiceResponse.from_dict(json.loads(text.splitlines()[-1]))
        except pywintypes.error as exc:
            if exc.winerror == 2:
                from lanproxy.service_ctl import is_installed

                if not is_installed():
                    return ServiceResponse(
                        False,
                        {},
                        "LanProxyService 未安装，请右键「安装 LanProxy.bat」以管理员身份运行",
                    )
                return ServiceResponse(
                    False,
                    {},
                    "LanProxyService 已安装但未运行",
                )
            if exc.winerror == 5:
                return ServiceResponse(
                    False,
                    {},
                    "无法连接后台服务（权限不足）。请重新运行「安装 LanProxy.bat」以管理员身份安装。",
                )
            logger.debug("服务调用失败: %s", exc)
            return ServiceResponse(False, {}, str(exc))
        finally:
            if handle is not None:
                try:
                    handle.Close()
                except Exception:
                    pass

    def call_with_service(self, command: str, **params: Any) -> ServiceResponse:
        """Ensure Windows service is running, then invoke command."""
        from lanproxy.service_ctl import ensure_service_running

        ok, msg = ensure_service_running()
        if not ok:
            return ServiceResponse(False, {}, msg)
        return self.call(command, **params)

    def ping(self) -> bool:
        return self.call("ping").ok

    def start(self, *, mode: str | None = None) -> ServiceResponse:
        from lanproxy.paths import DEFAULT_PROXY_MODE

        return self.call_with_service("start", mode=mode or DEFAULT_PROXY_MODE)

    def stop(self) -> ServiceResponse:
        return self.call_with_service("stop")

    def status(self) -> ServiceResponse:
        from lanproxy.service_ctl import service_state

        if service_state() != "running":
            return ServiceResponse(False, {}, "后台服务未运行")
        return self.call("status")

    def init(self) -> ServiceResponse:
        return self.call_with_service("init")

    def is_running(self) -> bool:
        resp = self.status()
        return resp.ok and bool(resp.data.get("running"))

    def generate_config(self, *, mode: str | None = None) -> ServiceResponse:
        from lanproxy.paths import DEFAULT_PROXY_MODE

        return self.call_with_service("generate_config", mode=mode or DEFAULT_PROXY_MODE)

    def check_config(self) -> ServiceResponse:
        return self.call_with_service("check_config")

    def get_logs(self, lines: int = 200) -> ServiceResponse:
        return self.call_with_service("get_logs", lines=lines)
