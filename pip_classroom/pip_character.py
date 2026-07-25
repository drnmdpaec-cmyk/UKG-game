"""Pip — a sweet, innocent little chick who writes on the board and cheers."""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import (QBrush, QColor, QPaintEvent, QPainter, QPainterPath,
                         QImage, QPen, QPixmap, QPolygonF)
from PyQt6.QtWidgets import QWidget


class PipWidget(QWidget):
    """Hand-drawn chick mascot with idle bob, blink, writing wiggle and a happy jump."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(150, 170)
        self._phase = 0.0          # drives bob + wiggle (counter, no wall-clock needed)
        self._blink = 0.0          # 0..1 eyelid close amount
        self._blink_cd = 70
        self._drawing = False
        self._avatar: QPixmap | None = None
        self._jump = 0.0
        self._gaze_x = self._gaze_y = 0.0      # eased pupil offset (-1..1)
        self._gaze_tx = self._gaze_ty = 0.0    # target from the face tracker
        # --- talking lip-sync (drives the avatar's mouth / Pip's beak) ---
        self._talking = False
        self._mouth_open = 0.0                 # eased openness 0..1
        self._mouth_target = 0.0
        self._mouth_phase = 0.0                # babble oscillator while speaking
        self._mouth_xy = (0.5, 0.62)           # mouth centre, 0..1 of the avatar circle
        self._mouth_w = 0.34                   # mouth width as a fraction of the circle
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._step)
        self._timer.start()

    # ---- state -----------------------------------------------------------
    def set_drawing(self, on: bool) -> None:
        """Toggle the writing wiggle animation."""
        self._drawing = on

    def celebrate(self) -> None:
        """Make Pip hop with joy."""
        self._jump = 1.0
        self.set_drawing(False)

    def look_at(self, nx: float, ny: float) -> None:
        """Aim Pip's gaze at the child (nx, ny ~[-1, 1] from the face tracker)."""
        self._gaze_tx = max(-1.0, min(1.0, nx))
        self._gaze_ty = max(-1.0, min(1.0, ny))

    def look_away(self) -> None:
        """Return Pip's gaze to centre (face tracking off / no face)."""
        self._gaze_tx = self._gaze_ty = 0.0

    def set_talking(self, on: bool) -> None:
        """Start/stop the lip-sync (called as the Speaker starts/stops talking)."""
        self._talking = bool(on)
        if not on:
            self._mouth_target = 0.0

    def set_family_avatar(self, path: str) -> bool:
        """Load a local family photo and turn it into the classroom helper avatar."""
        src = QPixmap(path)
        if src.isNull():
            return False
        self._avatar = _make_cartoon_avatar(src)
        self._mouth_xy, self._mouth_w = _locate_mouth(src)   # so the face can talk
        self.update()
        return True

    def clear_family_avatar(self) -> None:
        """Return to the default Pip character."""
        self._avatar = None
        self._mouth_xy, self._mouth_w = (0.5, 0.62), 0.34
        self.update()

    # ---- animation -------------------------------------------------------
    def _step(self) -> None:
        self._phase += 0.12
        self._blink_cd -= 1
        if self._blink_cd <= 0:
            self._blink = min(1.0, self._blink + 0.34)
            if self._blink >= 1.0:
                self._blink_cd = 70
        elif self._blink > 0:
            self._blink = max(0.0, self._blink - 0.34)
        if self._jump > 0:
            self._jump = max(0.0, self._jump - 0.05)
        self._gaze_x += (self._gaze_tx - self._gaze_x) * 0.25   # ease toward target
        self._gaze_y += (self._gaze_ty - self._gaze_y) * 0.25
        if self._talking:
            # Babble: two out-of-phase sines never let the mouth sit fully shut,
            # so it reads as continuous speech rather than a metronome.
            self._mouth_phase += 0.9
            o = 0.5 + 0.5 * math.sin(self._mouth_phase)
            o *= 0.55 + 0.45 * (0.5 + 0.5 * math.sin(self._mouth_phase * 0.37 + 1.3))
            self._mouth_target = max(0.15, o)
        self._mouth_open += (self._mouth_target - self._mouth_open) * 0.5
        self.update()

    # ---- painting --------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt override)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        scale = min(self.width() / 170.0, self.height() / 175.0)
        bob = math.sin(self._phase) * 4.0
        jump = -26.0 * math.sin(self._jump * math.pi)
        wig = math.sin(self._phase * 4) * 3.0 if self._drawing else 0.0
        p.translate(self.width() / 2, self.height())
        p.scale(scale, scale)
        p.translate(0, bob + jump)
        p.rotate(wig)
        p.translate(self._gaze_x * 7.0, 0)         # gentle lean toward the child
        p.translate(-85, -170)
        if self._avatar is None:
            self._draw_pip(p)
        else:
            self._draw_avatar(p)
        p.end()

    def _draw_pip(self, p: QPainter) -> None:
        # shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 30))
        p.drawEllipse(QRectF(42, 162, 86, 14))
        # body
        body = QPainterPath()
        body.moveTo(85, 30)
        body.cubicTo(40, 30, 30, 72, 30, 100)
        body.cubicTo(30, 138, 56, 154, 85, 154)
        body.cubicTo(114, 154, 140, 138, 140, 100)
        body.cubicTo(140, 72, 130, 30, 85, 30)
        p.setBrush(QColor("#ffe14d"))
        p.setPen(QPen(QColor("#f0b800"), 3))
        p.drawPath(body)
        # tuft
        tuft = QPainterPath(QPointF(85, 30))
        tuft.cubicTo(83, 16, 91, 12, 89, 2)
        tuft.cubicTo(97, 8, 97, 20, 93, 28)
        p.drawPath(tuft)
        # wing holding marker
        wing = QPainterPath(QPointF(124, 92))
        wing.cubicTo(146, 86, 152, 106, 136, 116)
        wing.cubicTo(130, 120, 122, 118, 118, 110)
        p.setBrush(QColor("#ffd21f"))
        p.drawPath(wing)
        # marker
        p.save()
        p.translate(138, 110)
        p.rotate(34)
        p.setPen(QPen(QColor("#d63b3b"), 2))
        p.setBrush(QColor("#ff5a5a"))
        p.drawRoundedRect(QRectF(-5, -14, 10, 34), 3, 3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#3a3346"))
        p.drawPolygon(QPolygonF([QPointF(-5, 20), QPointF(5, 20), QPointF(0, 30)]))
        p.restore()
        # cheeks
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 179, 199, 200))
        p.drawEllipse(QPointF(56, 100), 9, 9)
        p.drawEllipse(QPointF(108, 100), 9, 9)
        # beak
        p.setPen(QPen(QColor("#e07e1d"), 2))
        p.setBrush(QColor("#ff9f43"))
        p.drawPolygon(QPolygonF([QPointF(77, 98), QPointF(93, 98), QPointF(85, 108)]))
        if self._mouth_open > 0.12:                 # little mouth under the beak while talking
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#7a3b2b"))
            p.drawEllipse(QPointF(85, 110), 5.5, 1.5 + self._mouth_open * 4.0)
        # eyes
        self._draw_eye(p, 69)
        self._draw_eye(p, 101)

    def _draw_eye(self, p: QPainter, cx: float) -> None:
        p.setPen(QPen(QColor("#e6a800"), 2))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(cx, 82), 11, 13)
        p.setPen(Qt.PenStyle.NoPen)
        gx, gy = self._gaze_x * 4.5, self._gaze_y * 4.0    # pupils follow the child
        p.setBrush(QColor("#3a3346"))
        p.drawEllipse(QPointF(cx + 2 + gx, 85 + gy), 6, 6)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(cx + 4 + gx, 82 + gy), 2, 2)
        if self._blink > 0.02:                       # eyelid drops down
            p.setBrush(QColor("#ffe14d"))
            p.drawRect(QRectF(cx - 12, 69, 24, 26 * self._blink))

    def _draw_avatar(self, p: QPainter) -> None:
        """Draw the uploaded face as Pip's animated classroom helper."""
        if self._avatar is None:
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 30))
        p.drawEllipse(QRectF(42, 162, 86, 14))

        p.setBrush(QColor("#7bdff2"))
        p.setPen(QPen(QColor("#3aa0ff"), 3))
        body = QPainterPath()
        body.moveTo(85, 84)
        body.cubicTo(52, 86, 36, 112, 38, 145)
        body.lineTo(132, 145)
        body.cubicTo(134, 112, 118, 86, 85, 84)
        p.drawPath(body)

        p.save()
        p.translate(138, 112)
        p.rotate(34)
        p.setPen(QPen(QColor("#d63b3b"), 2))
        p.setBrush(QColor("#ff5a5a"))
        p.drawRoundedRect(QRectF(-5, -14, 10, 34), 3, 3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#3a3346"))
        p.drawPolygon(QPolygonF([QPointF(-5, 20), QPointF(5, 20), QPointF(0, 30)]))
        p.restore()

        head = QRectF(31, 15, 108, 108)
        p.setBrush(QColor("#fff6df"))
        p.setPen(QPen(QColor("#ff7bbf"), 5))
        p.drawEllipse(head.adjusted(-5, -5, 5, 5))
        p.drawPixmap(QRect(31, 15, 108, 108), self._avatar)
        p.setBrush(QColor(255, 179, 199, 160))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(47, 91), 7, 6)
        p.drawEllipse(QPointF(123, 91), 7, 6)
        # animated mouth over the detected (or default) mouth spot -> "talking"
        mx = 31 + self._mouth_xy[0] * 108
        my = 15 + self._mouth_xy[1] * 108
        self._draw_mouth(p, mx, my, self._mouth_w * 108, self._mouth_open)

    def _draw_mouth(self, p: QPainter, cx: float, cy: float, w: float, o: float) -> None:
        """A simple drawn mouth that opens with *o* (0..1) — sits cleanly on the
        stylised face, no pixel-warping of the posterised photo."""
        half = max(6.0, w / 2)
        if o < 0.08:                                   # closed -> a soft smile line
            p.setPen(QPen(QColor("#a85a5a"), 2.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath(QPointF(cx - half, cy))
            path.quadTo(cx, cy + 3.5, cx + half, cy)
            p.drawPath(path)
            return
        h = 4 + o * w * 0.55                           # mouth height grows with openness
        rect = QRectF(cx - half, cy - h / 2, w, h)
        p.setPen(QPen(QColor("#8c3b3b"), 2))
        p.setBrush(QColor("#6e2b2b"))                  # dark interior
        p.drawRoundedRect(rect, half * 0.55, h * 0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#fff7ef"))                  # top teeth
        p.drawRoundedRect(QRectF(cx - half * 0.78, rect.top() + 1.6,
                                 w * 0.78, max(2.0, h * 0.26)), 3, 3)
        if o > 0.55:                                   # tongue when wide open
            p.setBrush(QColor("#d4727a"))
            p.drawEllipse(QPointF(cx, rect.bottom() - h * 0.16), half * 0.5, h * 0.2)


def _make_cartoon_avatar(src: QPixmap) -> QPixmap:
    """Posterize and frame a local photo into a round, kid-friendly avatar."""
    img = src.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    side = min(img.width(), img.height())
    crop = img.copy(QRect((img.width() - side) // 2, (img.height() - side) // 2, side, side))
    smooth = crop.scaled(116, 116, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    blocky = smooth.scaled(44, 44, Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    cartoon = blocky.scaled(116, 116, Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
    for y in range(cartoon.height()):
        for x in range(cartoon.width()):
            c = cartoon.pixelColor(x, y)
            h, s, l, a = c.getHsl()
            if h >= 0:
                s = min(255, int(s * 1.35))
                l = min(255, max(0, int((l - 128) * 1.08 + 136)))
                c.setHsl(h, s, l, a)
            c.setRed(min(255, round(c.red() / 32) * 32))
            c.setGreen(min(255, round(c.green() / 32) * 32))
            c.setBlue(min(255, round(c.blue() / 32) * 32))
            cartoon.setPixelColor(x, y, c)

    out = QPixmap(108, 108)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    clip = QPainterPath()
    clip.addEllipse(QRectF(0, 0, 108, 108))
    p.setClipPath(clip)
    p.drawPixmap(QRect(0, 0, 108, 108), QPixmap.fromImage(cartoon))
    p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 180), 4))
    p.drawArc(QRectF(10, 8, 70, 54), 70 * 16, 65 * 16)
    p.end()
    return out


def _locate_mouth(src: QPixmap) -> tuple[tuple[float, float], float]:
    """Find the mouth (centre + width, 0..1 of the centre-cropped square) so the
    avatar's drawn mouth lands on the real lips. Uses the already-installed,
    open-source MediaPipe FaceLandmarker on the still photo — one quick offline
    inference. Detects on the SAME centre square `_make_cartoon_avatar` crops, so
    the coords map straight onto the 108px avatar. Falls back to a sensible spot
    (centre, ~62% down) when no face is found or MediaPipe/numpy is unavailable."""
    default = ((0.5, 0.62), 0.34)
    try:
        import numpy as np
        import mediapipe as mp
        from mediapipe.tasks.python.core.base_options import BaseOptions
        from mediapipe.tasks.python.vision import (
            FaceLandmarker, FaceLandmarkerOptions, RunningMode)
        from . import config
        from .camera_worker import _FACE_MODEL, ensure_model
        ensure_model(_FACE_MODEL, config.FACE_MODEL_URL)
    except Exception:
        return default
    try:
        img = src.toImage().convertToFormat(QImage.Format.Format_RGB888)
        side = min(img.width(), img.height())
        sq = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
        w, h = sq.width(), sq.height()
        bpl = sq.bytesPerLine()
        ptr = sq.constBits()
        ptr.setsize(h * bpl)
        arr = np.frombuffer(ptr, np.uint8).reshape(h, bpl)[:, :w * 3].reshape(h, w, 3)
        arr = np.ascontiguousarray(arr)
        lm = FaceLandmarker.create_from_options(FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=_FACE_MODEL),
            running_mode=RunningMode.IMAGE, num_faces=1))
        res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=arr))
        lm.close()
    except Exception:
        return default
    if not res or not res.face_landmarks:
        return default
    f = res.face_landmarks[0]
    lc, rc, top, bot = f[61], f[291], f[13], f[14]    # mouth corners + inner lips
    cx = min(0.85, max(0.15, (lc.x + rc.x) / 2.0))
    cy = min(0.90, max(0.40, (top.y + bot.y) / 2.0))
    wfrac = min(0.50, max(0.18, abs(rc.x - lc.x) * 1.25))
    return ((cx, cy), wfrac)
