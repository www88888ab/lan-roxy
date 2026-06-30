"""Build resources/lanproxy.ico from resources/lanproxy.svg."""

from __future__ import annotations

import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "resources" / "lanproxy.svg"
ICO = ROOT / "resources" / "lanproxy.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def _write_ico(images: list[tuple[int, bytes]], path: Path) -> None:
    count = len(images)
    header_size = 6 + 16 * count
    offset = header_size
    entries: list[tuple[int, int, int, int]] = []
    for size, png_data in images:
        width = 0 if size >= 256 else size
        height = width
        entries.append((width, height, len(png_data), offset))
        offset += len(png_data)

    with path.open("wb") as handle:
        handle.write(struct.pack("<HHH", 0, 1, count))
        for width, height, png_len, data_offset in entries:
            handle.write(struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, png_len, data_offset))
        for _, png_data in images:
            handle.write(png_data)


def _render_png(svg_path: Path, size: int) -> bytes:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(svg_path))
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        if not image.save(str(tmp_path), "PNG"):
            raise RuntimeError(f"无法渲染 {size}x{size} PNG")
        return tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)


def build_icon(*, svg: Path = SVG, ico: Path = ICO) -> Path:
    if not svg.is_file():
        raise FileNotFoundError(f"未找到图标源文件: {svg}")

    images = [(size, _render_png(svg, size)) for size in SIZES]
    ico.parent.mkdir(parents=True, exist_ok=True)
    _write_ico(images, ico)
    return ico


def main() -> int:
    try:
        path = build_icon()
    except Exception as exc:
        print(f"生成图标失败: {exc}", file=sys.stderr)
        return 1
    print(f"已生成: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
