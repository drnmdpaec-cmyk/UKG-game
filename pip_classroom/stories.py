"""Story Time — short tales with simple animated scenes and gentle talk.

Each page paints a calm scene (sky + ground + an actor and a prop), is narrated
in the teacher voice, and may pause for a no-fail "can you say…?" moment that
reuses the talk-prompt dialog. The child advances at their own pace with Next.
Family faces, when added, star as the story's hero.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, Qt,
                          pyqtSignal)
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from . import config
from .prompts import Choice, Prompt, TalkPromptDialog, _COLOR_HEX, _round_pixmap


def _story_prompt(talk: tuple) -> Prompt:
    """Turn a story page's `talk` tuple into a no-fail Prompt."""
    say, question, kind, value, options = talk
    if kind == "color":
        choices = [Choice(o, o == say, color=_COLOR_HEX.get(o, "#ccc")) for o in options]
        return Prompt(say, question, "swatch", _COLOR_HEX.get(value, "#ccc"), choices)
    if kind == "number":
        return Prompt(say, question, "dots", value,
                      [Choice(o, o == say) for o in options])
    # shape_emoji or generic emoji visual with word choices
    return Prompt(say, question, "emoji", value, [Choice(o, o == say) for o in options])


class _Scene(QFrame):
    """The painted stage: sky gradient, green ground, an actor and a prop."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("scene")
        self.setMinimumHeight(300)
        self._ground = QLabel(self)
        self._ground.setObjectName("ground")
        self._actor = QLabel(self)
        self._actor.setStyleSheet("font-size:64px;background:transparent;")
        self._prop = QLabel(self)
        self._prop.setStyleSheet("font-size:44px;background:transparent;")
        self._anims: list[QPropertyAnimation] = []

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        h = self.height()
        self._ground.setGeometry(0, int(h * 0.74), self.width(), int(h * 0.26))
        super().resizeEvent(event)

    def show_page(self, sky: str, actor_pix, actor_text: str, prop: str, reduce: bool) -> None:
        """Place the actor + prop for a page (with a gentle drift unless reduced)."""
        self.setStyleSheet(f"#scene{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                           f"stop:0 {sky}, stop:1 #ffffff);border-radius:0;}}"
                           "#ground{background:#8fd66f;}")
        self._anims.clear()
        w, h = max(self.width(), 400), max(self.height(), 300)
        if actor_pix is not None and not actor_pix.isNull():
            self._actor.setPixmap(actor_pix)
        else:
            self._actor.setText(actor_text)
        self._actor.adjustSize()
        ay = int(h * 0.52)
        self._actor.move(int(w * 0.12), ay)
        self._prop.setText(prop)
        self._prop.adjustSize()
        self._prop.move(int(w * 0.70), int(h * 0.30))
        self._prop.setVisible(bool(prop))
        if not reduce:
            self._drift(self._actor, QPoint(int(w * 0.12), ay), QPoint(int(w * 0.20), ay))

    def _drift(self, w: QLabel, a: QPoint, b: QPoint) -> None:
        anim = QPropertyAnimation(w, b"pos", self)
        anim.setDuration(1100)
        anim.setStartValue(a)
        anim.setEndValue(b)
        anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        anim.start()
        self._anims.append(anim)


class StoryDialog(QDialog):
    """Picks a story then plays it page by page with narration + gentle talk."""

    def __init__(self, speaker, store, mic_pause: Optional[Callable],
                 mic_resume: Optional[Callable], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._speaker = speaker
        self._store = store
        self._mic_pause = mic_pause
        self._mic_resume = mic_resume
        self._story: dict | None = None
        self._page = 0
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._build_ui()

    # ---- UI ---------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        sheet = QFrame()
        sheet.setObjectName("sheet")
        outer.addWidget(sheet)
        self._stack = QStackedWidget()
        QVBoxLayout(sheet).addWidget(self._stack)
        self._stack.addWidget(self._build_pick())
        self._stack.addWidget(self._build_play())
        self.setStyleSheet(_STYLE)
        self.resize(720, 560)

    def _build_pick(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        title = QLabel("📖 Pick a story")
        title.setObjectName("title")
        lay.addWidget(title)
        grid = QGridLayout()
        for i, s in enumerate(config.STORIES):
            b = QPushButton(f"{s['emoji']}\n{s['title']}")
            b.setObjectName("storycard")
            b.setMinimumHeight(90)
            b.setStyleSheet(f"QPushButton#storycard{{background:{s['color']};color:white;}}")
            b.clicked.connect(lambda _=False, st=s: self._play(st))
            grid.addWidget(b, i // 2, i % 2)
        lay.addLayout(grid)
        close = QPushButton("Close")
        close.setObjectName("ghost")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        return w

    def _build_play(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._scene = _Scene()
        self._text = QLabel("…")
        self._text.setObjectName("storytext")
        self._text.setWordWrap(True)
        self._text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._text.setMinimumHeight(54)
        nav = QHBoxLayout()
        nav.setContentsMargins(16, 10, 16, 14)
        stop = QPushButton("✖ Stop")
        stop.setObjectName("ghost")
        stop.clicked.connect(self._end)
        self._next = QPushButton("Next ▶")
        self._next.setObjectName("nextbtn")
        self._next.clicked.connect(self._on_next)
        nav.addWidget(stop)
        nav.addStretch(1)
        nav.addWidget(self._next)
        lay.addWidget(self._scene, 1)
        lay.addWidget(self._text)
        lay.addLayout(nav)
        return w

    # ---- playback ---------------------------------------------------------
    def _hero_name(self) -> str:
        faces = self._store.list_faces()
        return faces[0]["name"] if faces else "a little friend"

    def _hero_pix(self) -> Optional[QPixmap]:
        faces = self._store.list_faces()
        return _round_pixmap(faces[0]["path"], 64) if faces else None

    def _play(self, story: dict) -> None:
        self._story = story
        self._page = 0
        self._stack.setCurrentIndex(1)
        self._render()

    def _render(self) -> None:
        s, pg = self._story, self._story["pages"][self._page]
        reduce = bool(self._store.get("reduce"))
        actor_pix = self._hero_pix() if pg.get("actor") == "🧒" else None
        self._scene.show_page(pg["sky"], actor_pix, pg.get("actor", ""), pg.get("prop", ""), reduce)
        text = pg["text"].replace("{hero}", self._hero_name())
        self._text.setText(text)
        last = self._page >= len(s["pages"]) - 1
        self._next.setText("The End ✨" if last else "Next ▶")
        self._speaker.say_async(text, self._after_narration)

    def _after_narration(self) -> None:
        if self._story is None:
            return
        talk = self._story["pages"][self._page].get("talk")
        if talk:
            dlg = TalkPromptDialog(_story_prompt(talk), self._speaker, self._store,
                                   self._mic_pause, self._mic_resume, from_story=True, parent=self)
            dlg.exec()

    def _on_next(self) -> None:
        if self._story is None:
            return
        if self._page >= len(self._story["pages"]) - 1:
            self._end()
            return
        self._page += 1
        self._render()

    def _end(self) -> None:
        self._speaker.stop()
        self._story = None
        self._speaker.say("What a lovely story! 💛")
        self.accept()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._speaker.stop()
        super().closeEvent(event)


_STYLE = """
#sheet { background:#fffdf6; border-radius:24px; }
#title { font-family:'Comic Sans MS'; font-size:20px; font-weight:bold; color:#b5577f; }
#storytext { font-family:'Comic Sans MS'; font-size:18px; color:#2b2440;
    background:#fffdf6; padding:10px 16px; }
QPushButton#storycard { border:none; border-radius:18px; font-family:'Comic Sans MS';
    font-size:16px; font-weight:bold; }
QPushButton#ghost { background:white; border:1px solid #e3d8bd; border-radius:14px;
    padding:9px 16px; font-family:'Comic Sans MS'; font-size:14px; color:#2b2440; }
QPushButton#nextbtn { background:#3ec46d; color:white; border:none; border-radius:14px;
    padding:9px 18px; font-family:'Comic Sans MS'; font-size:15px; }
#scene { border-top-left-radius:24px; border-top-right-radius:24px; }
"""
