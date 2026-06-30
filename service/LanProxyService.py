"""LanProxy Windows Service entry point."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Ensure project root is importable when running as script or service
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import servicemanager
import win32event
import win32service
import win32serviceutil

from lanproxy.paths import LOG_DIR, PROGRAM_DATA, SERVICE_NAME
from lanproxy.utils import ensure_dir, ensure_program_data_acl


def _setup_logging() -> None:
    ensure_dir(LOG_DIR)
    logging.basicConfig(
        filename=str(LOG_DIR / "service.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )


class LanProxyService(win32serviceutil.ServiceFramework):
    _svc_name_ = SERVICE_NAME
    _svc_display_name_ = "LanProxy Service"
    _svc_description_ = "LanProxy sing-box proxy service (system proxy / TUN)"

    def __init__(self, args) -> None:
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)
        self.core = None
        self.pipe_server = None

    def SvcStop(self) -> None:
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        try:
            if self.core is not None:
                self.core.handle("stop", {})
        except Exception:
            logging.exception("停止 sing-box 时出错")
        if self.pipe_server is not None:
            self.pipe_server.stop()
        win32event.SetEvent(self.stop_event)

    def SvcDoRun(self) -> None:
        _setup_logging()
        logging.info("LanProxyService 正在启动…")
        ensure_program_data_acl(PROGRAM_DATA)

        # 必须尽早通知 SCM，否则会报 1053 超时
        self.ReportServiceStatus(win32service.SERVICE_RUNNING)

        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, ""),
        )

        from service.ipc_server import PipeServer, ServiceCore

        try:
            self.core = ServiceCore()
            self.pipe_server = PipeServer(self.core)
            self.pipe_server.start()
            self.core.handle("init", {})
            logging.info("LanProxyService 已就绪")
        except Exception:
            logging.exception("服务初始化失败")
            self.ReportServiceStatus(win32service.SERVICE_STOPPED)
            return

        win32event.WaitForSingleObject(self.stop_event, win32event.INFINITE)
        logging.info("LanProxyService 已停止")


def main() -> None:
    if len(sys.argv) == 1:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(LanProxyService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(LanProxyService)


if __name__ == "__main__":
    main()
