"""Manage sing-box child process on Windows."""

from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path

from lanproxy.paths import LOG_DIR, LOG_FILE, SINGBOX_CONFIG, singbox_binary, wintun_dll
from lanproxy.utils import ensure_dir, run_cmd

logger = logging.getLogger("lanproxy")


class SingBoxRunner:
    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None

    @property
    def pid(self) -> int | None:
        if self._proc and self._proc.poll() is None:
            return self._proc.pid
        return None

    def is_running(self) -> bool:
        return self.pid is not None

    def check_config(self, config_path: Path | None = None) -> None:
        binary = singbox_binary()
        if not binary.is_file():
            raise FileNotFoundError(f"未找到 sing-box: {binary}")
        cfg = config_path or SINGBOX_CONFIG
        if not cfg.is_file():
            raise FileNotFoundError(f"配置文件不存在: {cfg}")
        run_cmd([str(binary), "check", "-c", str(cfg)], check=True)
        logger.info("sing-box 配置校验通过")

    def start(self, *, mode: str) -> int:
        if self.is_running():
            raise RuntimeError("sing-box 已在运行")

        binary = singbox_binary()
        if not binary.is_file():
            raise FileNotFoundError(
                f"未找到 sing-box.exe，请将其放入 resources 目录: {binary}"
            )
        if not SINGBOX_CONFIG.is_file():
            raise FileNotFoundError(f"配置文件不存在: {SINGBOX_CONFIG}")

        ensure_dir(LOG_DIR)
        env = dict(**{k: v for k, v in __import__("os").environ.items()})
        wintun = wintun_dll()
        if wintun.is_file():
            env["PATH"] = f"{wintun.parent};{env.get('PATH', '')}"

        log_handle = LOG_FILE.open("a", encoding="utf-8")
        self._proc = subprocess.Popen(
            [str(binary), "run", "-c", str(SINGBOX_CONFIG)],
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        time.sleep(0.6)
        if self._proc.poll() is not None:
            self._proc = None
            raise RuntimeError(
                "sing-box 启动后立即退出，请查看 %ProgramData%\\LanProxy\\logs\\lanproxy.log"
            )
        logger.info("sing-box 已启动 pid=%s mode=%s", self._proc.pid, mode)
        return self._proc.pid

    def stop(self) -> None:
        if not self._proc:
            return
        proc = self._proc
        self._proc = None
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        logger.info("sing-box 已停止")

    def tail_log(self, lines: int = 200) -> str:
        if not LOG_FILE.is_file():
            return ""
        content = LOG_FILE.read_text(encoding="utf-8", errors="replace")
        return "\n".join(content.splitlines()[-lines:])
