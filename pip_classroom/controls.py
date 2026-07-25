"""Crayon palette, letter/number/shape buttons, and feature toggles."""
from __future__ import annotations

import string

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QButtonGroup, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QSlider, QStackedWidget, QVBoxLayout,
                             QWidget)

from . import config

_CRAYON_QSS = "QPushButton{border:3px solid white;border-radius:18px;}"


class ColorPalette(QWidget):
    """A row of crayon-colour buttons."""

    colorChosen = pyqtSignal(QColor)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)
        self._group = QButtonGroup(self)
        for name, hexv in config.COLORS:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setFixedSize(34, 34)
            btn.setToolTip(name)
            btn.setStyleSheet(f"QPushButton{{background:{hexv};border:3px solid white;border-radius:17px;}}"
                              f"QPushButton:checked{{border:3px solid {config.COLORS[-1][1]};}}")
            btn.clicked.connect(lambda _=False, h=hexv: self.colorChosen.emit(QColor(h)))
            if hexv == config.DEFAULT_COLOR:
                btn.setChecked(True)
            self._group.addButton(btn)
            lay.addWidget(btn)
        lay.addStretch(1)


class DrawButtons(QWidget):
    """Tabbed grids of letters, numbers and shapes."""

    drawRequested = pyqtSignal(str)
    shapeRequested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        tabs = QHBoxLayout()
        self._stack = QStackedWidget()
        self._tab_group = QButtonGroup(self)
        for i, label in enumerate(("🔤 ABC", "🔢 123", "⭐ Shapes")):
            t = QPushButton(label)
            t.setCheckable(True)
            t.setObjectName("tab")
            t.setChecked(i == 0)
            t.clicked.connect(lambda _=False, idx=i: self._stack.setCurrentIndex(idx))
            self._tab_group.addButton(t)
            tabs.addWidget(t)
        root.addLayout(tabs)
        root.addWidget(self._stack)

        self._stack.addWidget(self._grid(list(string.ascii_uppercase), False))
        self._stack.addWidget(self._grid([str(n) for n in range(21)], False))  # 0-20 for counting
        self._stack.addWidget(self._grid(config.SHAPES, True))

    def _grid(self, items: list, shapes: bool) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setSpacing(5)
        cols = 5 if shapes else 9
        for i, item in enumerate(items):
            label, key = (item if shapes else (item, item))
            b = QPushButton(label)
            b.setObjectName("gbtn")
            b.setMinimumHeight(40)
            if shapes:
                b.clicked.connect(lambda _=False, k=key: self.shapeRequested.emit(k))
            else:
                b.clicked.connect(lambda _=False, k=key: self.drawRequested.emit(k))
            g.addWidget(b, i // cols, i % cols)
        return w


class ToolBar(QWidget):
    """Mic / Camera / My-Turn / Numbers / Clear toggles + speed slider."""

    micToggled = pyqtSignal(bool)
    camToggled = pyqtSignal(bool)
    airToggled = pyqtSignal(bool)
    numToggled = pyqtSignal(bool)
    faceToggled = pyqtSignal(bool)
    avatarRequested = pyqtSignal()
    clearRequested = pyqtSignal()
    speedChanged = pyqtSignal(int)
    picStyleChanged = pyqtSignal(str)  # "cartoon" | "photo" | "off"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        grid = QGridLayout()
        self.btn_mic = self._toggle("🎤 Talk", lambda v: self.micToggled.emit(v))
        self.btn_cam = self._toggle("📷 Camera", lambda v: self.camToggled.emit(v))
        self.btn_air = self._toggle("✏️ My Turn", lambda v: self.airToggled.emit(v))
        self.btn_num = self._toggle("✋ Numbers", lambda v: self.numToggled.emit(v))
        self.btn_face = self._toggle("👀 Pip Sees Me", lambda v: self.faceToggled.emit(v))
        self.btn_avatar = QPushButton("🧑 Choose Helper")
        self.btn_avatar.setObjectName("ctrl")
        self.btn_avatar.setMinimumHeight(38)
        self.btn_avatar.clicked.connect(self.avatarRequested.emit)
        grid.addWidget(self.btn_mic, 0, 0)
        grid.addWidget(self.btn_cam, 0, 1)
        grid.addWidget(self.btn_air, 1, 0)
        grid.addWidget(self.btn_num, 1, 1)
        grid.addWidget(self.btn_face, 2, 0, 1, 2)
        grid.addWidget(self.btn_avatar, 3, 0, 1, 2)
        self._pic_styles = ("cartoon", "photo", "off")
        self._pic_i = 0
        self.btn_pic = QPushButton(self._pic_label())
        self.btn_pic.setObjectName("ctrl")
        self.btn_pic.setMinimumHeight(38)
        self.btn_pic.setCheckable(True)
        self.btn_pic.setChecked(True)   # "on" (green) whenever pictures aren't Off
        self.btn_pic.clicked.connect(self._cycle_pic)
        grid.addWidget(self.btn_pic, 4, 0, 1, 2)
        clear = QPushButton("🧽 Clean the Board")
        clear.setObjectName("clear")
        clear.setMinimumHeight(38)
        clear.clicked.connect(self.clearRequested.emit)
        grid.addWidget(clear, 5, 0, 1, 2)
        lay.addLayout(grid)

        row = QHBoxLayout()
        row.addWidget(QLabel("🐢"))
        self.speed = QSlider(Qt.Orientation.Horizontal)
        self.speed.setMinimum(500)
        self.speed.setMaximum(2600)
        self.speed.setValue(1800)
        # 🐢 left (slow, long duration) -> 🐇 right (fast). Emit duration in ms.
        self.speed.valueChanged.connect(lambda v: self.speedChanged.emit(3100 - v))
        row.addWidget(self.speed)
        row.addWidget(QLabel("🐇"))
        lay.addLayout(row)

    def _toggle(self, text: str, slot) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("ctrl")
        b.setCheckable(True)
        b.setMinimumHeight(38)
        b.toggled.connect(slot)
        return b

    _PIC_LABELS = {"cartoon": "🎨 Pictures: Cartoon",
                   "photo": "📷 Pictures: Photo", "off": "🚫 Pictures: Off"}

    def _pic_label(self) -> str:
        return self._PIC_LABELS[self._pic_styles[self._pic_i]]

    def _cycle_pic(self) -> None:
        """Step cartoon -> photo -> off -> cartoon and announce the new style."""
        self._pic_i = (self._pic_i + 1) % len(self._pic_styles)
        style = self._pic_styles[self._pic_i]
        self.btn_pic.setText(self._pic_label())
        self.btn_pic.setChecked(style != "off")
        self.picStyleChanged.emit(style)
