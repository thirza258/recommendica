"""Turning images Word cannot embed directly (SVG, WebP) into PNG."""

from __future__ import annotations

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt6.QtGui import QImage, QPainter

MAX_WIDTH = 2000


def qt_rasterize(data: bytes, media_type: str) -> bytes | None:
    """PNG bytes for an SVG or WebP image, or None when Qt cannot read it.
    Safe to call from a worker thread (QImage, not QPixmap)."""
    if media_type == "image/svg+xml":
        from PyQt6.QtSvg import QSvgRenderer

        renderer = QSvgRenderer(QByteArray(data))
        if not renderer.isValid():
            return None
        size = renderer.defaultSize()
        width, height = max(1, size.width()), max(1, size.height())
        scale = min(4.0, MAX_WIDTH / width)
        image = QImage(int(width * scale), int(height * scale), QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
    else:
        image = QImage.fromData(data)
        if image.isNull():
            return None
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())
