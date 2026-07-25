"""Choose the classroom helper: Pip the chick, or an uploaded family face.

Uploaded photos are cartoon-ified (same look Pip uses on screen) and kept in the
on-device faces gallery (SettingsStore), so each one shows up here as a reusable
*option* you can switch between — Pip is never thrown away, just one choice among
the rest.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QDialog, QFileDialog, QGridLayout, QInputDialog,
                             QLabel, QPushButton, QScrollArea, QToolButton,
                             QVBoxLayout, QWidget)

from .pip_character import _make_cartoon_avatar
from .settings_store import SettingsStore

_TILE = QSize(108, 132)
_ICON = QSize(92, 92)


def _pip_badge() -> QPixmap:
    """A round chick badge used as the Pip option's thumbnail."""
    pm = QPixmap(96, 96)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor("#ffe14d"))
    p.setPen(QPen(QColor("#f0b800"), 4))
    p.drawEllipse(6, 6, 84, 84)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#3a3346"))
    p.drawEllipse(35, 40, 9, 9)
    p.drawEllipse(56, 40, 9, 9)
    p.setBrush(QColor("#ff9f43"))
    p.drawPolygon(QPolygonF([QPointF(42, 56), QPointF(58, 56), QPointF(50, 66)]))
    p.end()
    return pm


class CharacterDialog(QDialog):
    """Grid of helper options (Pip + saved faces) plus an "Add a Face" tile."""

    chosen = pyqtSignal(str)   # "pip"  or  the saved face's path

    def __init__(self, store: SettingsStore, current: str = "pip",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._current = current
        self.setWindowTitle("Choose Your Helper 🧑‍🏫")
        self.setMinimumWidth(420)
        self.setStyleSheet(_STYLE)

        root = QVBoxLayout(self)
        head = QLabel("Pick who helps in the classroom.\nTap ➕ to add a family face!")
        head.setObjectName("hint")
        head.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setObjectName("scroll")
        self._holder = QWidget()
        self._grid = QGridLayout(self._holder)
        self._grid.setSpacing(10)
        self._grid.setContentsMargins(10, 10, 10, 10)
        scroll.setWidget(self._holder)
        root.addWidget(scroll, 1)

        self._live = QPushButton("🎭 Talk Live (realistic, on device)")
        self._live.setObjectName("live")
        self._live.clicked.connect(self._talk_live)
        root.addWidget(self._live)

        self._video = QPushButton("🎬 Make a Talking Video (keepsake)")
        self._video.setObjectName("video")
        self._video.clicked.connect(self._make_video)
        root.addWidget(self._video)

        close = QPushButton("Done")
        close.setObjectName("done")
        close.clicked.connect(self.reject)
        root.addWidget(close)

        self._rebuild()

    def _talk_live(self) -> None:
        """Open the realistic on-device talking avatar (Wav2Lip) for a saved face."""
        from .live_avatar_dialog import LiveAvatarDialog
        face = self._current if self._current != "pip" else ""
        LiveAvatarDialog(self._store, default_face=face,
                         voice_hint=self._store.get("voice_name") or "",
                         parent=self).exec()

    def _make_video(self) -> None:
        """Open the talking-photo video maker for the saved family faces."""
        from .talking_video_dialog import TalkingVideoDialog
        face = self._current if self._current != "pip" else ""
        TalkingVideoDialog(self._store, default_face=face, parent=self).exec()

    # ---- grid -------------------------------------------------------------
    def _rebuild(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        cols = 3
        tiles: list[QWidget] = [self._tile("pip", "Pip", _pip_badge(), removable=False)]
        for face in self._store.list_faces():
            src = QPixmap(face["path"])
            icon = _make_cartoon_avatar(src) if not src.isNull() else _pip_badge()
            tiles.append(self._tile(face["path"], face["name"], icon, removable=True))
        tiles.append(self._add_tile())
        for i, tile in enumerate(tiles):
            self._grid.addWidget(tile, i // cols, i % cols)

    def _tile(self, value: str, name: str, icon: QPixmap, removable: bool) -> QWidget:
        cell = QWidget()
        cell.setObjectName("tileSel" if value == self._current else "tile")
        box = QVBoxLayout(cell)
        box.setContentsMargins(4, 4, 4, 4)
        box.setSpacing(2)
        btn = QToolButton()
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        btn.setIcon(QIcon(icon))
        btn.setIconSize(_ICON)
        btn.setText(name)
        btn.setFixedSize(_TILE)
        btn.setObjectName("tilebtn")
        btn.clicked.connect(lambda _=False, v=value: self._pick(v))
        box.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        if removable:
            rm = QPushButton("✕ Remove")
            rm.setObjectName("rm")
            rm.clicked.connect(lambda _=False, v=value: self._remove(v))
            box.addWidget(rm, alignment=Qt.AlignmentFlag.AlignHCenter)
        return cell

    def _add_tile(self) -> QWidget:
        cell = QWidget()
        cell.setObjectName("tile")
        box = QVBoxLayout(cell)
        box.setContentsMargins(4, 4, 4, 4)
        btn = QToolButton()
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        btn.setText("➕\nAdd a Face")
        btn.setFixedSize(_TILE)
        btn.setObjectName("addbtn")
        btn.clicked.connect(self._add_face)
        box.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        return cell

    # ---- actions ----------------------------------------------------------
    def _pick(self, value: str) -> None:
        self._current = value
        self.chosen.emit(value)
        self.accept()

    def _add_face(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a family photo", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All files (*.*)")
        if not path:
            return
        if QPixmap(path).isNull():
            return
        name, ok = QInputDialog.getText(self, "Name this helper",
                                        "Who is this? (e.g. Mummy, Daddy)")
        self._store.add_face(path, (name or "Friend").strip())
        self._rebuild()

    def _remove(self, path: str) -> None:
        self._store.remove_face(path)
        if self._current == path:          # removed the active helper -> back to Pip
            self._current = "pip"
            self.chosen.emit("pip")
        self._rebuild()


_STYLE = """
QDialog { background:#fff6df; }
#hint { font-family:'Comic Sans MS'; font-size:14px; color:#8a7a55; padding:6px; }
#scroll { border:none; background:transparent; }
#tile { background:#fffdf6; border:3px solid #fffdf6; border-radius:16px; }
#tileSel { background:#fff2cc; border:3px solid #ff7bbf; border-radius:16px; }
#tilebtn, #addbtn { background:transparent; border:none;
       font-family:'Comic Sans MS'; font-size:13px; font-weight:bold; color:#2b2440; }
#tilebtn:hover, #addbtn:hover { background:#fff2cc; border-radius:12px; }
#addbtn { font-size:16px; color:#d6418f; }
#rm { background:transparent; border:none; color:#c46a6a;
      font-family:'Comic Sans MS'; font-size:11px; }
#rm:hover { color:#ff5a5a; }
#done { background:#3ec46d; color:white; border:none; border-radius:13px;
        min-height:36px; font-family:'Comic Sans MS'; font-size:15px; }
#video { background:#a06bff; color:white; border:none; border-radius:13px;
         min-height:36px; font-family:'Comic Sans MS'; font-size:14px; }
#live { background:#ff7bbf; color:white; border:none; border-radius:13px;
        min-height:36px; font-family:'Comic Sans MS'; font-size:14px; font-weight:bold; }
"""
