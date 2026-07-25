"""The classroom whiteboard: persistent drawing surface + animated pen writing."""
from __future__ import annotations

from PyQt6.QtCore import (QElapsedTimer, QPointF, QRectF, Qt, QTimer, pyqtSignal)
from PyQt6.QtGui import (QColor, QImage, QMouseEvent, QPainter, QPainterPath,
                         QPaintEvent, QPen)
from PyQt6.QtWidgets import QWidget

from . import config, glyph_engine

_TRANSPARENT = Qt.GlobalColor.transparent


class WhiteboardWidget(QWidget):
    """A fixed-resolution board scaled to the widget; supports auto-draw + free-draw."""

    drawingStarted = pyqtSignal()
    drawingFinished = pyqtSignal(object)  # payload: ("text", str) or ("shape", str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(420, 300)
        self._committed = QImage(config.CANVAS_W, config.CANVAS_H, QImage.Format.Format_ARGB32)
        self._active = QImage(config.CANVAS_W, config.CANVAS_H, QImage.Format.Format_ARGB32)
        self._color = QColor(config.DEFAULT_COLOR)
        self._pen_pos: QPointF | None = None
        self._pen_visible = False
        self._empty = True
        self._jobs: list[dict] = []
        self._job_i = 0
        self._payload: object = None
        self._free_last: QPointF | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._clock = QElapsedTimer()
        self.duration_ms = 1300
        self.clear_board()

    # ---- public API -------------------------------------------------------
    def set_color(self, color: QColor) -> None:
        """Set the active marker colour."""
        self._color = QColor(color)

    def is_animating(self) -> bool:
        """True while Pip is mid-way through writing something."""
        return self._timer.isActive()

    def is_blank(self) -> bool:
        """True when nothing has been drawn/written on the board yet."""
        return self._empty

    def board_png(self, max_side: int = 768) -> bytes | None:
        """Return the current board as PNG bytes (downscaled), or None if blank.

        Used by the cloud teaching brain so Pip can talk about the child's
        drawing. Only ever the whiteboard — never a camera frame or family photo.
        """
        if self._empty:
            return None
        img = self._committed
        if max(img.width(), img.height()) > max_side:
            img = img.scaled(max_side, max_side, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        from PyQt6.QtCore import QBuffer
        buf = QBuffer()                       # owns its internal QByteArray
        buf.open(QBuffer.OpenModeFlag.WriteOnly)
        ok = img.save(buf, "PNG")
        data = bytes(buf.data())
        buf.close()
        return data if ok else None

    def clear_board(self) -> None:
        """Wipe the board back to clean white."""
        self._stop_anim()
        self._committed.fill(Qt.GlobalColor.white)
        self._active.fill(_TRANSPARENT)
        self._free_last = None
        self._empty = True
        self.update()

    def draw_text(self, text: str) -> None:
        """Animate Pip writing the letters/numbers in *text* across the board."""
        chars = [c for c in text.upper() if c.isalnum()]
        if not chars:
            return
        self._stop_anim()
        self._committed.fill(Qt.GlobalColor.white)
        self._empty = False
        region_w = config.CANVAS_W - 2 * config.REGION_PAD
        region_h = config.CANVAS_H - 2 * config.REGION_PAD - 30
        n = len(chars)
        cw = int(min(region_w / n, region_h * 0.85, region_w * 0.92))
        ch = int(min(region_h, cw * 1.25))
        x0 = config.REGION_PAD + (region_w - cw * n) / 2
        y0 = config.REGION_PAD + 30 + (region_h - ch) / 2
        self._jobs = []
        for i, char in enumerate(chars):
            img, mids = glyph_engine.render_glyph(char, cw, ch, self._color)
            self._jobs.append({"type": "glyph", "img": img, "mids": mids,
                               "cell": (x0 + i * cw, y0, cw, ch)})
        self._payload = ("text", "".join(chars))
        self._start_anim()

    def draw_shape(self, name: str) -> None:
        """Animate Pip drawing the outline of a shape."""
        pts = glyph_engine.shape_points(name)
        if not pts:
            return
        self._stop_anim()
        self._committed.fill(Qt.GlobalColor.white)
        self._empty = False
        seglen, total, prev = [], 0.0, pts[0]
        for p in pts[1:]:
            d = ((p.x() - prev.x()) ** 2 + (p.y() - prev.y()) ** 2) ** 0.5
            seglen.append(d)
            total += d
            prev = p
        self._jobs = [{"type": "shape", "pts": pts, "seglen": seglen,
                       "total": max(total, 1.0), "color": QColor(self._color)}]
        self._payload = ("shape", name)
        self._start_anim()

    def air_stroke(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """Draw one continuous air-draw segment (logical coords). The caller owns
        per-hand pen state, so this just inks (x0,y0)->(x1,y1)."""
        self._empty = False
        self._stroke(QPointF(x0, y0), QPointF(x1, y1))
        self.update()

    def air_cursor(self, lx: float, ly: float) -> None:
        """Show the floating pen at a fingertip (logical coords) without inking."""
        self._pen_visible = True
        self._pen_pos = QPointF(lx, ly)
        self.update()

    def air_point(self, lx: float, ly: float, drawing: bool) -> None:
        """Single-pen air-draw (legacy helper; the UI now drives air_stroke/air_cursor)."""
        self._pen_visible = True
        self._pen_pos = QPointF(lx, ly)
        if drawing:
            self._empty = False
            if self._free_last is not None:
                self._stroke(self._free_last, self._pen_pos)
            self._free_last = QPointF(lx, ly)
        else:
            self._free_last = None
        self.update()

    def air_clear(self) -> None:
        """Hide the air-draw cursor when the hand leaves the frame."""
        self._pen_visible = False
        self._free_last = None
        self.update()

    # ---- animation --------------------------------------------------------
    def _start_anim(self) -> None:
        self._job_i = 0
        self._pen_visible = True
        self._active.fill(_TRANSPARENT)
        self.drawingStarted.emit()
        self._clock.restart()
        self._timer.start()

    def _stop_anim(self) -> None:
        self._timer.stop()
        self._active.fill(_TRANSPARENT)
        self._pen_visible = False

    def _tick(self) -> None:
        job = self._jobs[self._job_i]
        t = min(1.0, self._clock.elapsed() / max(1, self.duration_ms))
        if job["type"] == "glyph":
            self._render_glyph(job, t)
        else:
            self._render_shape(job, t)
        self.update()
        if t >= 1.0:
            self._bake_active()
            self._job_i += 1
            if self._job_i >= len(self._jobs):
                self._finish()
            else:
                self._clock.restart()

    def _render_glyph(self, job: dict, t: float) -> None:
        self._active.fill(_TRANSPARENT)
        x, y, w, h = job["cell"]
        img = job["img"]
        p = QPainter(self._active)
        p.setOpacity(0.13)
        p.drawImage(QRectF(x, y, w, h), img)            # faint ghost template
        p.setOpacity(1.0)
        sw = img.width() * t
        p.drawImage(QRectF(x, y, w * t, h), img, QRectF(0, 0, sw, img.height()))
        p.end()
        mids = job["mids"]
        idx = min(len(mids) - 1, int(t * len(mids)))
        self._pen_pos = QPointF(x + w * t, y + mids[idx])

    def _render_shape(self, job: dict, t: float) -> None:
        self._active.fill(_TRANSPARENT)
        p = QPainter(self._active)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(job["color"], 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        pts, seg, total = job["pts"], job["seglen"], job["total"]
        target = t * total
        path = QPainterPath(pts[0])
        acc, last, i = 0.0, pts[0], 0
        while i < len(seg) and acc < target:
            nxt, d = pts[i + 1], seg[i]
            if acc + d <= target:
                path.lineTo(nxt); last = nxt; acc += d; i += 1
            else:
                f = (target - acc) / d if d else 1.0
                last = QPointF(last.x() + (nxt.x() - last.x()) * f, last.y() + (nxt.y() - last.y()) * f)
                path.lineTo(last); acc = target
        p.drawPath(path)
        p.end()
        self._pen_pos = last

    def _bake_active(self) -> None:
        p = QPainter(self._committed)
        p.drawImage(0, 0, self._active)
        p.end()
        self._active.fill(_TRANSPARENT)

    def _finish(self) -> None:
        self._timer.stop()
        self._pen_visible = False
        self.update()
        self.drawingFinished.emit(self._payload)

    def _stroke(self, a: QPointF, b: QPointF) -> None:
        p = QPainter(self._committed)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(self._color, 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(a, b)
        p.end()

    # ---- mapping + paint --------------------------------------------------
    def _target_rect(self) -> QRectF:
        ww, wh = self.width(), self.height()
        scale = min(ww / config.CANVAS_W, wh / config.CANVAS_H)
        dw, dh = config.CANVAS_W * scale, config.CANVAS_H * scale
        return QRectF((ww - dw) / 2, (wh - dh) / 2, dw, dh)

    def _to_logical(self, x: float, y: float) -> QPointF:
        r = self._target_rect()
        if r.width() <= 0:
            return QPointF(0, 0)
        return QPointF((x - r.x()) / r.width() * config.CANVAS_W,
                       (y - r.y()) / r.height() * config.CANVAS_H)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt override)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.fillRect(self.rect(), QColor("#fdfffb"))
        r = self._target_rect()
        p.drawImage(r, self._committed)
        p.drawImage(r, self._active)
        if self._empty and not self._timer.isActive():
            p.setPen(QColor("#bcae9a"))
            f = p.font(); f.setFamily(config.FONT_FAMILY); f.setPointSize(max(10, int(r.height() / 22)))
            p.setFont(f)
            p.drawText(r, int(Qt.AlignmentFlag.AlignCenter),
                       "Press a letter or number,\nor say “draw A” —\nand watch Pip write it! ✨")
        if self._pen_visible and self._pen_pos is not None:
            self._paint_pen(p, r)
        p.end()

    def _paint_pen(self, p: QPainter, r: QRectF) -> None:
        sx = r.x() + self._pen_pos.x() / config.CANVAS_W * r.width()
        sy = r.y() + self._pen_pos.y() / config.CANVAS_H * r.height()
        p.save()
        p.translate(sx, sy)
        p.rotate(33)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._color))
        p.drawRoundedRect(QRectF(-6, -34, 12, 30), 4, 4)   # marker barrel
        p.setBrush(QColor("#3a3346"))
        tip = QPainterPath(QPointF(-6, -4)); tip.lineTo(6, -4); tip.lineTo(0, 6); tip.closeSubpath()
        p.drawPath(tip)                                     # nib
        p.restore()

    # ---- free draw with mouse / touch ------------------------------------
    def mousePressEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if self._timer.isActive():
            return
        self._free_last = self._to_logical(e.position().x(), e.position().y())
        self._empty = False

    def mouseMoveEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if self._timer.isActive() or self._free_last is None:
            return
        cur = self._to_logical(e.position().x(), e.position().y())
        self._stroke(self._free_last, cur)
        self._free_last = cur
        self.update()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        self._free_last = None
