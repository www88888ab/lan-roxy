"""Launch LanProxy GUI without a console window (double-click this file)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lanproxy.install_repair import ensure_install_paths

ensure_install_paths(gui=True)

from gui.main import main

if __name__ == "__main__":
    raise SystemExit(main())
