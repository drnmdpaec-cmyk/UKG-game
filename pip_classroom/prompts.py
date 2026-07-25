"""Gentle, no-fail talk prompts — Pip invites the child to speak.

Evidence-led design for autistic (and all) learners:
  * First-Then structure with generous wait time,
  * errorless: ANY attempt (a tap OR any vocalisation) is a win,
  * tap-or-talk answers, never marks the child "wrong",
  * the answer is always modelled warmly if there's no response.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout, QWidget)

from . import config
from .talk_mic import AttemptListener, dependencies_available

_COLOR_HEX = {n.lower(): h for n, h in config.COLORS}


@dataclass
class Choice:
    """One tap-able answer: text, whether it's correct, and optional visuals."""
    label: str
    correct: bool
    color: str = ""          # hex -> render as a colour swatch button
    face: str = ""           # image path -> render as a round photo button


@dataclass
class Prompt:
    """A single thing to ask about: the answer word, question, and a visual."""
    say: str
    question: str
    visual_kind: str          # glyph | dots | swatch | emoji | face
    visual_value: str
    choices: list = field(default_factory=list)
    glyph_color: str = config.DEFAULT_COLOR


def _round_pixmap(path: str, size: int) -> QPixmap:
    """Load *path* as a circular pixmap of *size* px (for family faces)."""
    src = QPixmap(path)
    if src.isNull():
        return src
    src = src.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                     Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path_ = QPainterPath()
    path_.addEllipse(0, 0, size, size)
    p.setClipPath(path_)
    p.drawPixmap(0, 0, src)
    p.end()
    return out


def build_prompt(store) -> Prompt:
    """Pick a random letter / number / colour / shape / family-face prompt."""
    faces = store.list_faces()
    kinds = ["letter", "number", "color", "shape"]
    if faces:
        kinds += ["face", "face"]      # weight faces — high motivation
    kind = random.choice(kinds)

    if kind == "letter":
        L = random.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        opts = _sample("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 3, L)
        return Prompt(L, f"Look! {L} is for {config.FACTS[L]} {config.LETTER_EMOJI[L]}. "
                      f"Can you say… {L}?", "glyph", L,
                      [Choice(c, c == L) for c in opts])
    if kind == "number":
        N = random.randint(1, 9)
        opts = _sample("123456789", 3, str(N))
        return Prompt(str(N), f"How many? Count with me… Can you say {N}?", "dots", str(N),
                      [Choice(c, c == str(N)) for c in opts])
    if kind == "color":
        names = list(_COLOR_HEX)
        nm = random.choice(names)
        opts = _sample(names, 3, nm)
        return Prompt(nm, f"What colour is this? Can you say… {nm}?", "swatch", _COLOR_HEX[nm],
                      [Choice(c, c == nm, color=_COLOR_HEX[c]) for c in opts])
    if kind == "shape":
        keys = list(config.SHAPE_EMOJI)
        k = random.choice(keys)
        opts = _sample(keys, 3, k)
        return Prompt(k, f"What shape is this? Can you say… {k}?", "emoji",
                      config.SHAPE_EMOJI[k], [Choice(s, s == k) for s in opts])
    # face
    f = random.choice(faces)
    opts = _sample(faces, min(3, len(faces)), f, by_id=True)
    return Prompt(f["name"], f"Who is this? Can you say… {f['name']}?", "face", f["path"],
                  [Choice(o["name"], o is f, face=o["path"]) for o in opts])


def _sample(pool, n: int, must, by_id: bool = False) -> list:
    """Return *n* shuffled items from *pool* that always include *must*."""
    others = [x for x in pool if (x is not must if by_id else x != must)]
    random.shuffle(others)
    out = [must] + others[: max(0, n - 1)]
    random.shuffle(out)
    return out


class TalkPromptDialog(QDialog):
    """A calm pop-up that asks one question and rewards any attempt."""

    resolved = pyqtSignal()       # answered/modelled (a win) — schedule next
    dismissed = pyqtSignal()      # child chose "Maybe later"

    def __init__(self, prompt: Prompt, speaker, store, mic_pause: Optional[Callable],
                 mic_resume: Optional[Callable], from_story: bool = False,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._speaker = speaker
        self._store = store
        self._mic_pause = mic_pause
        self._mic_resume = mic_resume
        self._from_story = from_story
        self._stars = 0
        self._done = False
        self._listener: AttemptListener | None = None
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.timeout.connect(self._model_answer)
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._build_ui()
        self._present(prompt)

    # ---- UI ---------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        self._sheet = QFrame()
        self._sheet.setObjectName("sheet")
        outer.addWidget(self._sheet)
        lay = QVBoxLayout(self._sheet)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)

        ft = QLabel("First: look 👀   →   Then: say it 🗣️")
        ft.setObjectName("ft")
        ft.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._q = QLabel("…")
        self._q.setObjectName("q")
        self._q.setWordWrap(True)
        self._q.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._visual = QLabel()
        self._visual.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._visual.setMinimumHeight(150)
        self._listen_lbl = QLabel("🎧 I'm listening… take your time")
        self._listen_lbl.setObjectName("listen")
        self._listen_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._listen_lbl.hide()
        self._choices_box = QWidget()
        self._choices_lay = QHBoxLayout(self._choices_box)
        self._choices_lay.setSpacing(12)
        self._stars_lbl = QLabel("")
        self._stars_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._stars_lbl.setStyleSheet("font-size:24px;")

        actions = QHBoxLayout()
        self._skip = QPushButton("Maybe later")
        self._skip.setObjectName("ghost")
        self._skip.clicked.connect(self._on_skip)
        self._again = QPushButton("Another one! ✨")
        self._again.setObjectName("bigbtn")
        self._again.clicked.connect(self._on_again)
        self._again.hide()
        actions.addStretch(1)
        actions.addWidget(self._skip)
        actions.addWidget(self._again)
        actions.addStretch(1)

        for w in (ft, self._q, self._visual, self._listen_lbl, self._choices_box, self._stars_lbl):
            lay.addWidget(w)
        lay.addLayout(actions)
        self.setStyleSheet(_STYLE)
        self.resize(560, 560)

    def _present(self, prompt: Prompt) -> None:
        self._prompt = prompt
        self._done = False
        self._again.hide()
        self._skip.setText("Maybe later")
        self._q.setText(prompt.question)
        self._render_visual(prompt)
        # clear + rebuild choices
        while self._choices_lay.count():
            item = self._choices_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._buttons: list[QPushButton] = []
        for ch in prompt.choices:
            b = self._make_choice(ch)
            self._buttons.append(b)
            self._choices_lay.addWidget(b)
        self._speaker.say(prompt.question)
        self._wait.start(8000)
        self._start_listen()

    def _render_visual(self, p: Prompt) -> None:
        self._visual.setPixmap(QPixmap())
        if p.visual_kind == "glyph":
            self._visual.setStyleSheet(f"font-size:120px;font-weight:bold;color:{p.glyph_color};")
            self._visual.setText(p.visual_value)
        elif p.visual_kind == "dots":
            self._visual.setStyleSheet("font-size:40px;")
            self._visual.setText("🔵 " * int(p.visual_value))
        elif p.visual_kind == "swatch":
            self._visual.setStyleSheet("")
            self._visual.setText("")
            self._visual.setStyleSheet(
                f"background:{p.visual_value};border-radius:26px;min-height:130px;max-height:130px;"
                "margin-left:200px;margin-right:200px;")
        elif p.visual_kind == "emoji":
            self._visual.setStyleSheet("font-size:120px;")
            self._visual.setText(p.visual_value)
        elif p.visual_kind == "face":
            self._visual.setStyleSheet("")
            self._visual.setPixmap(_round_pixmap(p.visual_value, 150))

    def _make_choice(self, ch: Choice) -> QPushButton:
        b = QPushButton()
        b.setObjectName("choice")
        b.setMinimumSize(96, 96)
        if ch.face:
            b.setIcon(QIcon(_round_pixmap(ch.face, 74)))
            from PyQt6.QtCore import QSize
            b.setIconSize(QSize(74, 74))
        elif ch.color:
            b.setStyleSheet(f"QPushButton#choice{{background:{ch.color};}}")
        else:
            b.setText(config.SHAPE_EMOJI.get(ch.label, ch.label.upper()
                      if len(ch.label) == 1 else ch.label))
        b.clicked.connect(lambda _=False, c=ch, w=b: self._on_choice(c, w))
        return b

    # ---- no-fail resolution ----------------------------------------------
    def _on_choice(self, ch: Choice, btn: QPushButton) -> None:
        if self._done:
            return
        if ch.correct:
            self._resolve("tap", btn)
        else:                       # never "wrong" — model the right one, then win
            btn.setEnabled(False)
            btn.setStyleSheet(btn.styleSheet() + "QPushButton#choice{opacity:0.4;}")
            self._speaker.say(f"Good try! Look — this one is {self._prompt.say}.")
            QTimer.singleShot(950, lambda: self._resolve("tap"))

    def _model_answer(self) -> None:
        if self._done:
            return
        self._speaker.say(f"It's okay! This is {self._prompt.say}. "
                          f"Can you say it with me? {self._prompt.say}!")
        self._resolve("model")

    def _resolve(self, how: str, btn: Optional[QPushButton] = None) -> None:
        if self._done:
            return
        self._done = True
        self._wait.stop()
        self._stop_listen()
        right = btn or next((self._buttons[i] for i, c in enumerate(self._prompt.choices)
                             if c.correct), None)
        if right is not None:
            right.setStyleSheet("QPushButton#choice{background:#3ec46d;color:white;}")
        if how == "voice":
            self._speaker.say(f"{random.choice(config.PRAISE)} {self._prompt.say}!")
        elif how != "model":
            self._speaker.say(random.choice(config.PRAISE))
        self._stars = min(10, self._stars + 1)
        self._stars_lbl.setText("⭐" * self._stars)
        self._again.setVisible(not self._from_story)
        self._skip.setText("Back to story ▶" if self._from_story else "Maybe later")
        self.resolved.emit()

    # ---- mic --------------------------------------------------------------
    def _start_listen(self) -> None:
        if not self._store.get("mic_assist") or not dependencies_available():
            return
        if self._mic_pause:
            self._mic_pause()
        self._listen_lbl.show()
        self._listener = AttemptListener(window_s=8.0)
        self._listener.heard.connect(lambda: self._resolve("voice"))
        self._listener.start()

    def _stop_listen(self) -> None:
        self._listen_lbl.hide()
        if self._listener is not None:
            self._listener.stop()
            self._listener.wait(2500)
            self._listener = None
        if self._mic_resume:
            self._mic_resume()

    # ---- buttons ----------------------------------------------------------
    def _on_again(self) -> None:
        self._present(build_prompt(self._store))

    def _on_skip(self) -> None:
        self._stop_listen()
        self._wait.stop()
        self.dismissed.emit()
        self.accept()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._stop_listen()
        self._wait.stop()
        super().closeEvent(event)


_STYLE = """
#sheet { background:#fffdf6; border-radius:24px; }
#ft { font-family:'Comic Sans MS'; font-size:15px; color:#8a7c5e; }
#q  { font-family:'Comic Sans MS'; font-size:22px; font-weight:bold; color:#2a5f8f; }
#listen { font-family:'Comic Sans MS'; font-size:15px; color:#b5577f; }
QPushButton#choice { border:none; border-radius:20px; background:white;
    font-family:'Comic Sans MS'; font-size:26px; font-weight:bold; color:#2b2440; }
QPushButton#choice:pressed { background:#ffe49a; }
QPushButton#ghost { background:white; border:none; border-radius:16px; padding:10px 16px;
    font-family:'Comic Sans MS'; font-size:15px; color:#2b2440; }
QPushButton#bigbtn { background:#ff7bbf; color:white; border:none; border-radius:16px;
    padding:10px 16px; font-family:'Comic Sans MS'; font-size:15px; }
"""
