"""TCP connect latency measurement for proxy nodes."""

from __future__ import annotations

import socket
import time


def measure_tcp_latency(host: str, port: int, *, timeout: float = 5.0) -> int | None:
    """Return round-trip connect time in ms, or None on failure."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            pass
        return max(1, int((time.perf_counter() - start) * 1000))
    except OSError:
        return None
