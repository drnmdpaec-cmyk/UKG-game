"""Glyph rendering + shape paths for the animated 'pen writing' effect.

Letters/numbers are rendered to an offscreen QImage and revealed left-to-right
while a pen follows the ink; shapes are drawn as animated outline strokes.
"""
from __future__ import annotations

import math

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

from . import config


def render_glyph(char: str, w: int, h: int, color: QColor) -> tuple[QImage, list[float]]:
    """Render *char* centered in a (w, h) transparent image in *color*.

    Returns the image and a per-column list of vertical mid-points (in image
    pixels) so the pen can ride the leading edge of the ink as it is revealed.
    """
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    font = QFont(config.FONT_FAMILY)
    font.setBold(True)
    size = int(h * 0.82)
    font.setPixelSize(max(8, size))
    # Shrink until the glyph fits the cell width (wide letters like 'W', 'M').
    while size > 8:
        font.setPixelSize(size)
        if QFontMetrics(font).horizontalAdvance(char) <= w * 0.88:
            break
        size -= 2
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QRectF(0, 0, w, h), int(Qt.AlignmentFlag.AlignCenter), char)
    painter.end()

    return img, _column_midpoints(img)


def _column_midpoints(img: QImage) -> list[float]:
    """Compute, per pixel column, the vertical centre of inked pixels."""
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    # IMPORTANT: reshape by bytesPerLine (rows may be padded), then crop to width.
    arr = np.frombuffer(ptr, np.uint8).reshape((h, img.bytesPerLine() // 4, 4))
    alpha = arr[:, :w, 3]  # ARGB32 little-endian is laid out B,G,R,A in memory

    mids: list[float] = []
    last = h / 2.0
    for x in range(w):
        rows = np.nonzero(alpha[:, x] > 40)[0]
        if rows.size:
            last = (int(rows[0]) + int(rows[-1])) / 2.0
        mids.append(last)
    return mids


def shape_points(name: str) -> list[QPointF]:
    """Return a dense polyline tracing *name* within the board's draw region."""
    cx = config.CANVAS_W / 2.0
    cy = config.REGION_PAD + 30 + (config.CANVAS_H - 2 * config.REGION_PAD - 30) / 2.0
    region = min(config.CANVAS_W - 2 * config.REGION_PAD,
                 config.CANVAS_H - 2 * config.REGION_PAD - 30)
    r = region * 0.42
    pts: list[QPointF] = []

    def seg(a: tuple[float, float], b: tuple[float, float], n: int = 22) -> None:
        for i in range(n + 1):
            t = i / n
            pts.append(QPointF(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))

    if name == "circle":
        steps = 90
        for i in range(steps + 1):
            a = -math.pi / 2 + (2 * math.pi) * i / steps
            pts.append(QPointF(cx + math.cos(a) * r, cy + math.sin(a) * r))
    elif name == "square":
        c = [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r), (cx - r, cy - r)]
        for i in range(len(c) - 1):
            seg(c[i], c[i + 1])
    elif name == "triangle":
        v = [(cx, cy - r), (cx + r * 0.95, cy + r * 0.78), (cx - r * 0.95, cy + r * 0.78), (cx, cy - r)]
        for i in range(len(v) - 1):
            seg(v[i], v[i + 1])
    elif name == "star":
        corners = []
        for i in range(11):
            a = -math.pi / 2 + i * math.pi / 5
            rad = r * 0.45 if i % 2 else r
            corners.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        for i in range(len(corners) - 1):
            seg(corners[i], corners[i + 1], 14)
    elif name == "heart":
        steps = 110
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            x = 16 * math.sin(a) ** 3
            y = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
            pts.append(QPointF(cx + x * (r / 17.0), cy - y * (r / 17.0)))
    return pts
