"""LanProxy Windows GUI with system tray."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from lanproxy import __version__
from lanproxy.node_store import NodeStore
from lanproxy.parser import import_source
from lanproxy.paths import DEFAULT_PROXY_MODE, app_icon_path, icons_dir
from lanproxy.proxy_mode import resolve_start_mode
from lanproxy.service_client import ServiceClient
from lanproxy.service_ctl import ensure_service_running, launch_installer, service_state
from lanproxy.status import collect_status

COLOR_CONNECTED = QColor("#22c55e")
COLOR_SELECTED = QColor("#f59e0b")
COLOR_STOPPED = QColor("#64748b")


class ImportDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("导入节点")
        self.resize(560, 220)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("粘贴节点链接或 Clash 订阅 URL："))
        self.source_edit = QTextEdit()
        self.source_edit.setMaximumHeight(100)
        layout.addWidget(self.source_edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def source(self) -> str:
        return self.source_edit.toPlainText().strip()


class WorkerThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None) -> None:
        super().__init__(parent)
        self.fn = fn

    def run(self) -> None:
        try:
            self.succeeded.emit(self.fn())
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"LanProxy {__version__}")
        self.resize(920, 560)
        self.client = ServiceClient()
        self.store = NodeStore()
        self._status: dict = {}
        self._workers: list[WorkerThread] = []
        self._build_ui()
        self._build_toolbar()
        self.setWindowIcon(self._app_icon())
        self.setStatusBar(QStatusBar())
        self.status_label = QLabel("就绪")
        self.statusBar().addWidget(self.status_label)
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self._check_relocation()
        self.refresh()

    def _check_relocation(self) -> None:
        from lanproxy.install_repair import ensure_install_paths, service_install_stale

        ok, msg = ensure_install_paths(gui=True)
        if ok and not msg:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("目录已变更")
        box.setText(msg or "安装路径已更新。")
        if service_install_stale():
            box.setInformativeText("需要重新注册 Windows 服务才能正常使用代理。")
            install_btn = box.addButton("以管理员重新安装", QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Ok)
            box.exec()
            if box.clickedButton() == install_btn:
                self._on_install_backend()
        else:
            box.addButton(QMessageBox.StandardButton.Ok)
            box.exec()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        header = QHBoxLayout()
        self.conn_dot = QLabel()
        self.conn_dot.setFixedSize(22, 22)
        self.conn_dot.setStyleSheet(f"background: {COLOR_STOPPED.name()}; border-radius: 4px;")
        header.addWidget(self.conn_dot)
        self.conn_label = QLabel("正在加载…")
        self.conn_label.setStyleSheet("font-size: 15px; font-weight: bold;")
        header.addWidget(self.conn_label, stretch=1)
        layout.addLayout(header)

        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", "名称", "协议", "服务器", "延迟", "说明"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self._on_use)
        layout.addWidget(self.table)

        row = QHBoxLayout()
        for text, slot in (
            ("使用", self._on_use),
            ("删除", self._on_delete),
            ("重命名", self._on_rename),
            ("测延迟", self._on_latency),
            ("校验", self._on_test),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        row.addStretch()
        layout.addLayout(row)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("主工具栏")
        self.addToolBar(toolbar)
        for text, slot in (
            ("安装后台", self._on_install_backend),
            ("导入", self._on_import),
            ("启动", self._on_start),
            ("停止", self._on_stop),
            ("日志", self._on_logs),
            ("刷新", self.refresh),
        ):
            action = QAction(text, self)
            action.triggered.connect(slot)
            toolbar.addAction(action)

    def _app_icon(self) -> QIcon:
        path = app_icon_path()
        if path.is_file():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
        return QIcon()

    def _icon(self, name: str) -> QIcon:
        path = icons_dir() / f"{name}.svg"
        return QIcon(str(path)) if path.is_file() else QIcon()

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _run(self, fn, *, busy: str, on_ok) -> None:
        self.setEnabled(False)
        self.status_label.setText(busy)
        worker = WorkerThread(fn, self)
        self._workers.append(worker)

        def done(result) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self.setEnabled(True)
            self.status_label.setText("就绪")
            on_ok(result)
            self.refresh()

        def fail(msg: str) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self.setEnabled(True)
            self.status_label.setText("就绪")
            self._show_error(msg)

        worker.succeeded.connect(done)
        worker.failed.connect(fail)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def refresh(self) -> None:
        if not self.isEnabled():
            return
        try:
            self._status = collect_status()
        except Exception as exc:
            self.summary.setText(f"加载失败: {exc}")
            return
        running = bool(self._status.get("running"))
        current = self._status.get("current_node")
        if running and current:
            color, title = COLOR_CONNECTED, "已连接"
        elif current:
            color, title = COLOR_SELECTED, "已选中，未启动"
        else:
            color, title = COLOR_STOPPED, "未连接"
        self.conn_dot.setStyleSheet(f"background: {color.name()}; border-radius: 4px;")
        name = current.get("name") if current else ""
        self.conn_label.setText(f"{title} · {name}" if name else title)
        self.summary.setText(
            f"模式: {self._mode_label()} | 后台: {self._service_label()} | "
            f"代理: {'已连接' if running else '未启动'} | 节点: {self._status.get('node_count', 0)}"
        )
        self._fill_table(self._status.get("nodes") or [], running=running)

    def _show_error(self, msg: str) -> None:
        from lanproxy.install_repair import service_install_stale

        if service_install_stale():
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Critical)
            box.setWindowTitle("需要重新安装后台服务")
            box.setText(msg or "项目目录已变更，Windows 服务仍指向旧路径。")
            box.setInformativeText(
                "请右键「安装 LanProxy.bat」→ 以管理员身份运行，或点击下方按钮。"
            )
            install_btn = box.addButton("以管理员重新安装", QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Ok)
            box.exec()
            if box.clickedButton() == install_btn:
                self._on_install_backend()
            return
        if "LanProxyService" in msg or "后台服务" in msg:
            from lanproxy.service_ctl import ensure_service_running

            ok, detail = ensure_service_running()
            if ok:
                self.refresh()
                return
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Critical)
            box.setWindowTitle("需要后台服务")
            box.setText(detail or msg)
            if service_state() == "not_installed":
                box.setInformativeText(
                    "请先右键「安装 LanProxy.bat」→ 以管理员身份运行。\n"
                    "或点击下方按钮自动请求管理员安装。"
                )
                install_btn = box.addButton("以管理员安装", QMessageBox.ButtonRole.AcceptRole)
                box.addButton(QMessageBox.StandardButton.Ok)
                box.exec()
                if box.clickedButton() == install_btn:
                    self._on_install_backend()
            else:
                box.addButton(QMessageBox.StandardButton.Ok)
                box.exec()
            return
        QMessageBox.critical(self, "错误", msg)

    def _on_install_backend(self) -> None:
        if service_state() == "running":
            QMessageBox.information(self, "后台服务", "LanProxyService 已在运行。")
            return
        if not launch_installer():
            QMessageBox.warning(
                self,
                "安装后台",
                "无法启动安装程序。\n\n请手动右键「安装 LanProxy.bat」→ 以管理员身份运行。",
            )
            return
        QMessageBox.information(
            self,
            "安装后台",
            "已弹出 UAC 和管理员安装窗口。\n"
            "请点击「是」，等待显示「安装完成」后，回到 GUI 点「刷新」再点「启动」。",
        )

    def _mode_label(self) -> str:
        mode = self._status.get("mode")
        if mode == "tun":
            return "全局 (TUN)"
        if mode == "mixed":
            return "系统代理"
        return "—"

    def _service_label(self) -> str:
        from lanproxy.install_repair import service_install_stale

        if service_install_stale():
            return "路径失效"
        state = service_state()
        if state == "running":
            return "运行中"
        if state == "stopped":
            return "已停止"
        return "未安装"

    def _fill_table(self, nodes: list[dict], *, running: bool) -> None:
        self.table.setRowCount(len(nodes))
        for row, node in enumerate(nodes):
            selected = bool(node.get("selected"))
            if selected and running:
                c, label = COLOR_CONNECTED, "已连接"
            elif selected:
                c, label = COLOR_SELECTED, "已选中"
            else:
                c, label = COLOR_STOPPED, ""
            status_item = QTableWidgetItem("")
            status_item.setBackground(QBrush(c))
            status_item.setData(Qt.ItemDataRole.UserRole, node)
            self.table.setItem(row, 0, status_item)
            name_item = QTableWidgetItem(str(node.get("name", "")))
            name_item.setIcon(self._icon(str(node.get("icon", "globe"))))
            self.table.setItem(row, 1, name_item)
            self.table.setItem(row, 2, QTableWidgetItem(str(node.get("type", ""))))
            self.table.setItem(row, 3, QTableWidgetItem(f"{node.get('server')}:{node.get('port')}"))
            latency = node.get("latency_ms")
            self.table.setItem(
                row,
                4,
                QTableWidgetItem(f"{latency}ms" if latency is not None else "—"),
            )
            self.table.setItem(row, 5, QTableWidgetItem(label))

    def _on_import(self) -> None:
        dialog = ImportDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        source = dialog.source()
        if not source:
            QMessageBox.warning(self, "提示", "请输入节点链接或订阅 URL")
            return

        def work():
            preview = import_source(source)
            added = self.store.add_many(preview)
            return added

        self._run(
            work,
            busy="正在导入…",
            on_ok=lambda nodes: QMessageBox.information(self, "完成", f"已导入 {len(nodes)} 个节点"),
        )

    def _on_start(self) -> None:
        def work():
            mode, notice = resolve_start_mode(DEFAULT_PROXY_MODE)
            resp = self.client.start(mode=mode)
            if not resp.ok:
                raise RuntimeError(resp.error)
            return notice or resp

        def on_ok(result) -> None:
            if isinstance(result, str) and result:
                QMessageBox.warning(self, "提示", result)
            QMessageBox.information(self, "完成", "代理已启动")

        self._run(work, busy="正在启动…", on_ok=on_ok)

    def _on_stop(self) -> None:
        def work():
            resp = self.client.stop()
            if not resp.ok:
                raise RuntimeError(resp.error)
            return resp

        self._run(work, busy="正在停止…", on_ok=lambda _: QMessageBox.information(self, "完成", "代理已停止"))

    def _on_use(self) -> None:
        node = self._selected()
        if not node:
            QMessageBox.information(self, "提示", "请先选择节点")
            return

        proxy_running = self.client.is_running()
        if proxy_running:
            answer = QMessageBox.question(
                self,
                "切换节点",
                f"代理运行中，切换为「{node['name']}」需要重启。\n是否立即重启？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        def work():
            self.store.set_current(node["id"])
            if proxy_running:
                stop = self.client.stop()
                if not stop.ok:
                    raise RuntimeError(stop.error)
                mode, _ = resolve_start_mode(DEFAULT_PROXY_MODE)
                start = self.client.start(mode=mode)
                if not start.ok:
                    raise RuntimeError(start.error)
            return node

        self._run(work, busy="切换节点…", on_ok=lambda _: None)

    def _on_delete(self) -> None:
        node = self._selected()
        if not node:
            return
        if QMessageBox.question(self, "确认", f"删除节点「{node['name']}」？") != QMessageBox.StandardButton.Yes:
            return

        def work():
            self.store.delete(node["id"])
            return node

        self._run(work, busy="删除中…", on_ok=lambda _: None)

    def _on_rename(self) -> None:
        node = self._selected()
        if not node:
            return
        new_name, ok = QInputDialog.getText(self, "重命名", "新名称：", text=node.get("name", ""))
        if not ok or not new_name.strip():
            return

        def work():
            return self.store.rename(node["id"], new_name.strip())

        self._run(work, busy="重命名…", on_ok=lambda _: None)

    def _on_latency(self) -> None:
        node = self._selected()
        if not node:
            QMessageBox.information(self, "提示", "请先选择节点")
            return

        def work():
            from lanproxy.latency import measure_tcp_latency

            record = self.store.get(node["id"])
            ms = measure_tcp_latency(record.server, record.port)
            updated = self.store.update_latency(record.id, ms)
            if ms is None:
                raise RuntimeError(f"无法连接 {record.server}:{record.port}")
            return updated

        self._run(
            work,
            busy="测延迟…",
            on_ok=lambda n: QMessageBox.information(self, "延迟", f"{n.name}: {n.latency_ms}ms"),
        )

    def _on_test(self) -> None:
        node = self._selected()
        if not node:
            return

        def work():
            from lanproxy.config_generator import build_config
            from lanproxy.paths import singbox_binary
            from lanproxy.utils import run_cmd
            import json
            import tempfile

            record = self.store.get(node["id"])
            binary = singbox_binary()
            if not binary.is_file():
                raise FileNotFoundError(f"未找到 sing-box: {binary}")
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
                json.dump(build_config(record), tmp, indent=2)
                path = Path(tmp.name)
            try:
                run_cmd([str(binary), "check", "-c", str(path)], check=True)
            finally:
                path.unlink(missing_ok=True)
            return record

        self._run(work, busy="校验中…", on_ok=lambda n: QMessageBox.information(self, "通过", n.name))

    def _on_logs(self) -> None:
        resp = self.client.get_logs(lines=300)
        dialog = QDialog(self)
        dialog.setWindowTitle("日志")
        dialog.resize(720, 480)
        layout = QVBoxLayout(dialog)
        edit = QTextEdit()
        edit.setReadOnly(True)
        if resp.ok:
            edit.setPlainText(resp.data.get("text", ""))
        else:
            edit.setPlainText(f"读取失败: {resp.error}")
        layout.addWidget(edit)
        dialog.exec()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("LanProxy")
    app.setApplicationVersion(__version__)

    window = MainWindow()
    tray = QSystemTrayIcon(window)
    tray_icon = window._app_icon()
    if tray_icon.isNull():
        tray_icon = window._icon("globe")
    if not tray_icon.isNull():
        tray.setIcon(tray_icon)
    else:
        tray.setIcon(app.style().standardIcon(app.style().StandardPixmap.SP_ComputerIcon))
    tray.setToolTip("LanProxy")

    from PySide6.QtWidgets import QMenu

    menu = QMenu()
    show_action = menu.addAction("显示窗口")
    start_action = menu.addAction("启动代理")
    stop_action = menu.addAction("停止代理")
    quit_action = menu.addAction("退出")
    tray.setContextMenu(menu)

    show_action.triggered.connect(window.show)
    start_action.triggered.connect(window._on_start)
    stop_action.triggered.connect(window._on_stop)
    quit_action.triggered.connect(app.quit)
    tray.activated.connect(
        lambda reason: window.show() if reason == QSystemTrayIcon.ActivationReason.Trigger else None
    )
    tray.show()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
