"""Pip's Magic Classroom — main window wiring the whiteboard, Pip, camera & voice."""
from __future__ import annotations

import sys

# Allow `python pip_classroom/main.py` (direct run) as well as `python run.py`
# and `python -m pip_classroom`. A directly-run file has no package context, so
# relative imports fail; re-dispatch it through the package and exit.
if __package__ in (None, ""):
    import os
    import runpy

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    runpy.run_module("pip_classroom.main", run_name="__main__")
    raise SystemExit(0)

from PyQt6.QtCore import QElapsedTimer, Qt, QTimer
from PyQt6.QtGui import QColor, QCloseEvent, QImage, QPixmap
from PyQt6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel,
                             QMainWindow, QPushButton, QVBoxLayout, QWidget)

from . import camera_worker, config, controls, pictures, voice_worker
from .character_dialog import CharacterDialog
from .chat_dialog import ChatDialog
from .pip_character import PipWidget
from .prompts import TalkPromptDialog, build_prompt
from .settings_dialog import SettingsDialog
from .settings_store import SettingsStore
from .speech import Speaker
from .stories import StoryDialog
from .whiteboard import WhiteboardWidget

import random

_COLOR_BY_NAME = {n.lower(): h for n, h in config.COLORS}
_SHAPE_WORDS = {"circle": "circle", "round": "circle", "square": "square",
                "box": "square", "triangle": "triangle", "star": "star", "heart": "heart"}

# --- air-draw tuning (hand-gesture pen) ---
_AIR_MARGIN = 0.15       # map central camera zone [m, 1-m] -> full canvas (reach the edges)
_AIR_EMA = 0.5           # fingertip smoothing (higher = crisper, lower = smoother)
_AIR_LIFT_FRAMES = 3     # consecutive "not pointing" frames before the pen lifts (kills flicker)
_AIR_GRACE_FRAMES = 4    # tolerate this many missed frames before lifting (bridges tiny dropouts)
_AIR_DROP_FRAMES = 12    # forget a pen-track entirely after this many misses


class _FlashCard(QWidget):
    """A picture + caption shown under the board after Pip writes/draws something."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("flashcard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(2)
        self.pic = QLabel()
        self.pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cap = QLabel()
        self.cap.setObjectName("flashcap")
        self.cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.pic)
        lay.addWidget(self.cap)
        self.hide()

    def show_card(self, pixmaps: list, label: str) -> None:
        """Display the composed picture(s) and caption; collapse if nothing to show."""
        composed = pictures.compose(pixmaps)
        if composed is None and not label:
            self.clear()
            return
        if composed is not None:
            self.pic.setPixmap(composed)
            self.pic.show()
        else:
            self.pic.clear()
            self.pic.hide()
        self.cap.setText(label or "")
        self.show()

    def clear(self) -> None:
        """Hide the card (keeps the layout tidy)."""
        self.pic.clear()
        self.hide()


class MainWindow(QMainWindow):
    """Top-level window: assembles the UI and routes every input to the board."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Pip's Magic Classroom ✏️")
        self.resize(1180, 760)
        self._store = SettingsStore()
        self._speaker = Speaker(self._store, self)
        self._talk_on = False
        self._prompt_dlg: TalkPromptDialog | None = None
        self._voice_paused = False
        self._sched = QTimer(self)
        self._sched.setSingleShot(True)
        self._sched.timeout.connect(self._try_show_prompt)
        self._speed = 1300   # ms per glyph (matches the speed slider's default)
        self._air_on = False
        self._num_on = False
        self._face_on = False
        self._pic_style = "cartoon"             # flashcard picture style
        self._last_flash: tuple[str, str] | None = None
        self._cam: camera_worker.HandWorker | None = None
        self._voice: voice_worker.VoiceWorker | None = None
        self._count_clock = QElapsedTimer()
        self._stable_count = -1
        self._count_announced = False
        self._pens: dict[str, dict] = {}       # per-hand air-draw pen tracks (keyed on handedness)
        self._gesture = "None"                 # gesture-command debounce state
        self._gesture_frames = 0
        self._gesture_fired = False

        self._build_ui()
        self._wire()
        self._apply_modes()          # honour a saved Calm-mode preference at startup
        self._apply_saved_helper()   # restore the chosen helper (Pip or a family face)

    # ---- layout -----------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("wall")
        self._wall = central
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        header = QHBoxLayout()
        title = QLabel("Pip's Magic Classroom")
        title.setObjectName("title")
        header.addStretch(1)
        header.addWidget(title)
        header.addStretch(1)
        self.btn_talk = QPushButton("💬 Let's Talk")
        self.btn_talk.setObjectName("mode")
        self.btn_talk.setCheckable(True)
        self.btn_story = QPushButton("📖 Story Time")
        self.btn_story.setObjectName("mode")
        self.btn_chat = QPushButton("🗣️ Ask Pip")
        self.btn_chat.setObjectName("mode")
        self.btn_gear = QPushButton("⚙️")
        self.btn_gear.setObjectName("gear")
        for b in (self.btn_talk, self.btn_story, self.btn_chat, self.btn_gear):
            header.addWidget(b)
        outer.addLayout(header)

        row = QHBoxLayout()
        outer.addLayout(row, 1)

        # left: board + crayons + buttons
        left = QVBoxLayout()
        self.board = WhiteboardWidget()
        self.palette = controls.ColorPalette()
        self.draw_btns = controls.DrawButtons()
        self.flash = _FlashCard()
        left.addWidget(self._card(self.board), 1)
        left.addWidget(self.flash)
        left.addWidget(self._card(self.palette))
        left.addWidget(self._card(self.draw_btns))
        row.addLayout(left, 3)

        # right: Pip + bubble + camera + toolbar
        right = QVBoxLayout()
        self.bubble = QLabel("Hi! I'm Pip! 🐤")
        self.bubble.setObjectName("bubble")
        self.bubble.setWordWrap(True)
        self.bubble.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pip = PipWidget()
        self.cam_label = QLabel("Camera is napping 😴\nTap “Camera” to draw with your hand!")
        self.cam_label.setObjectName("cam")
        self.cam_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cam_label.setMinimumHeight(180)
        self.toolbar = controls.ToolBar()
        right.addWidget(self._card(self.bubble))
        right.addWidget(self._card(self.pip), 1)
        right.addWidget(self._card(self.cam_label))
        right.addWidget(self._card(self.toolbar))
        rw = QWidget()
        rw.setLayout(right)
        rw.setFixedWidth(320)
        row.addWidget(rw)

        self.setStyleSheet(_STYLE)

    def _card(self, inner: QWidget) -> QWidget:
        box = QWidget()
        box.setObjectName("card")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.addWidget(inner)
        return box

    # ---- signal wiring ----------------------------------------------------
    def _wire(self) -> None:
        self.palette.colorChosen.connect(self.board.set_color)
        self.draw_btns.drawRequested.connect(self._draw_text)
        self.draw_btns.shapeRequested.connect(self._draw_shape)
        self.board.drawingStarted.connect(self._on_drawing_started)
        self.board.drawingFinished.connect(self._on_finished)
        self.toolbar.clearRequested.connect(self._on_clear)
        self.toolbar.avatarRequested.connect(self._open_character_picker)
        self.toolbar.picStyleChanged.connect(self._set_pic_style)
        self.toolbar.micToggled.connect(self._toggle_mic)
        self.toolbar.camToggled.connect(self._toggle_cam)
        self.toolbar.airToggled.connect(self._toggle_air)
        self.toolbar.numToggled.connect(self._toggle_num)
        self.toolbar.faceToggled.connect(self._toggle_face)
        self.toolbar.speedChanged.connect(self._set_speed)
        self.btn_talk.toggled.connect(self._toggle_talk)
        self.btn_story.clicked.connect(self._open_story)
        self.btn_chat.clicked.connect(self._open_chat)
        self.btn_gear.clicked.connect(self._open_settings)
        # lip-sync: whatever speaks (praise, stories, Ask-Pip chat) moves the
        # helper's mouth — the parent's photo "talks", and so does Pip.
        self._speaker.speaking.connect(self.pip.set_talking)

    # ---- drawing helpers --------------------------------------------------
    def _set_speed(self, ms: int) -> None:
        self._speed = ms

    def _draw_text(self, text: str) -> None:
        self.board.duration_ms = self._speed
        self.board.draw_text(text)

    def _draw_shape(self, name: str) -> None:
        self.board.duration_ms = self._speed
        self.board.draw_shape(name)

    def _on_drawing_started(self) -> None:
        self.pip.set_drawing(True)
        self.flash.clear()           # hide the previous picture while Pip writes

    def _on_clear(self) -> None:
        self.board.clear_board()
        self._last_flash = None
        self.flash.clear()
        self._say("All clean! What shall we draw next? ✨")

    def _open_character_picker(self) -> None:
        """Let the grown-up pick Pip or an uploaded family face as the helper."""
        dlg = CharacterDialog(self._store, current=self._store.get("helper") or "pip",
                              parent=self)
        dlg.chosen.connect(self._apply_helper)
        dlg.exec()

    def _apply_helper(self, choice: str) -> None:
        """Switch the on-screen helper and remember the choice across sessions."""
        if choice == "pip":
            self.pip.clear_family_avatar()
            self._store.set("helper", "pip")
            self._say("Hi! Pip is back! 🐤")
        elif self.pip.set_family_avatar(choice):
            self._store.set("helper", choice)
            self._say("Yay! Your helper is ready! 🌟")
        else:
            self._say("I couldn't read that picture. Try another photo.")

    def _apply_saved_helper(self) -> None:
        """At startup, restore the saved helper (fall back to Pip if it's gone)."""
        choice = self._store.get("helper")
        if choice and choice != "pip" and not self.pip.set_family_avatar(choice):
            self._store.set("helper", "pip")

    def _set_pic_style(self, style: str) -> None:
        """Switch cartoon / photo / off and re-render the current card."""
        self._pic_style = style
        if self._last_flash:
            self._show_flash(*self._last_flash)
        else:
            self.flash.clear()

    def _show_flash(self, kind: str, val: str) -> None:
        """Show the matching picture for a finished letter / number / shape."""
        self._last_flash = (kind, val)
        if self._pic_style == "off" or not pictures.available():
            self.flash.clear()
            return
        if kind == "shape":
            res = pictures.flash_for_shape(val, self._pic_style)
        else:
            res = pictures.flash_for_text(list(val), self._pic_style)
        if res:
            self.flash.show_card(*res)
        else:
            self.flash.clear()

    def _on_finished(self, payload: object) -> None:
        self.pip.celebrate()
        kind, val = payload  # type: ignore[misc]
        if kind == "shape":
            phrases = {"circle": "A circle! Round and round!",
                       "square": "A square! Four straight sides!",
                       "triangle": "A triangle! It has three corners!",
                       "star": "A twinkly star!", "heart": "A heart! I love it!"}
            self._say(phrases.get(val, "Ta-da!"))
        else:
            chars = list(val)
            if len(chars) == 1:
                c = chars[0]
                if c.isalpha():
                    self._say(f"{c}! {c} is for {config.FACTS.get(c, c)}!")
                else:
                    self._say(f"Number {c}! Can you count to {c}?")
            else:
                self._say(f"{', '.join(chars)}. That spells {val}! Great job!")
        self._show_flash(kind, val)

    def _say(self, text: str) -> None:
        self.bubble.setText(text)
        self._speaker.say(text)

    # ---- talk prompts (gentle, no-fail) -----------------------------------
    def _toggle_talk(self, on: bool) -> None:
        self._talk_on = on
        if on:
            self._say("Let's talk together! I'll ask you some fun things. 💬")
            self._show_prompt()
        else:
            self._sched.stop()
            self._say("Okay! Talk time is resting. 😊")

    def _show_prompt(self) -> None:
        """Open one gentle no-fail prompt; schedule the next when it's done."""
        if self._prompt_dlg is not None or self.board.is_animating():
            self._schedule_next_prompt()
            return
        dlg = TalkPromptDialog(build_prompt(self._store), self._speaker, self._store,
                               self._mic_pause, self._mic_resume, parent=self)
        self._prompt_dlg = dlg
        dlg.resolved.connect(self.pip.celebrate)
        dlg.finished.connect(self._on_prompt_closed)
        dlg.show()

    def _on_prompt_closed(self, _result: int) -> None:
        self._prompt_dlg = None
        if self._talk_on:
            self._schedule_next_prompt()

    def _schedule_next_prompt(self) -> None:
        self._sched.stop()
        freq = self._store.get("freq")
        if not self._talk_on or freq == "off":
            return
        lo, hi = config.PROMPT_FREQ_MS.get(freq, config.PROMPT_FREQ_MS["gentle"])
        self._sched.start(random.randint(lo, hi))

    def _try_show_prompt(self) -> None:
        if not self._talk_on:
            return
        if self._prompt_dlg is not None or self.board.is_animating():
            self._sched.start(6000)   # never interrupt — try again soon
            return
        self._show_prompt()

    # ---- stories & settings ----------------------------------------------
    def _open_story(self) -> None:
        StoryDialog(self._speaker, self._store, self._mic_pause, self._mic_resume,
                    parent=self).exec()

    def _open_chat(self) -> None:
        ChatDialog(self._speaker, self._store, self._mic_pause, self._mic_resume,
                   board=self.board, parent=self).exec()

    def _open_settings(self) -> None:
        SettingsDialog(self._speaker, self._store, self._apply_modes, parent=self).exec()
        if self._talk_on:
            self._schedule_next_prompt()

    def _apply_modes(self) -> None:
        """Re-apply calm / reduce-motion choices (stories read `reduce` live)."""
        self._wall.setProperty("calm", "true" if self._store.get("calm") else "false")
        self._wall.style().unpolish(self._wall)
        self._wall.style().polish(self._wall)

    # ---- mic sharing (pause command-listening during a talk prompt) -------
    def _mic_pause(self) -> None:
        self._voice_paused = self._voice is not None
        if self._voice is not None:
            self._voice.stop()
            self._voice.wait(5000)
            self._voice = None

    def _mic_resume(self) -> None:
        if self._voice_paused and self.toolbar.btn_mic.isChecked():
            self._start_voice()
        self._voice_paused = False

    # ---- voice ------------------------------------------------------------
    def _start_voice(self) -> None:
        """Create and start the command-listening worker."""
        self._voice = voice_worker.VoiceWorker()
        self._voice.commandHeard.connect(self._on_command)
        self._voice.start()

    def _toggle_mic(self, on: bool) -> None:
        if on:
            ok, msg = voice_worker.dependencies_available()
            if not ok:
                self.toolbar.btn_mic.setChecked(False)
                self._say("I can't hear yet — but the buttons work great!")
                return
            self._start_voice()
            self._say("I'm listening! Say: draw A!")
        elif self._voice is not None:
            self._voice.stop()
            self._voice.wait(5000)   # must exceed listen()'s max blocking window
            self._voice = None
            self.bubble.setText("Mic off 🤫")

    def _on_command(self, text: str) -> None:
        for name, hexv in _COLOR_BY_NAME.items():
            if name in text:
                self.board.set_color(QColor(hexv))
                self._say(f"{name.capitalize()}!")
                return
        if any(w in text for w in ("clear", "clean", "erase", "rub", "wipe")):
            self._on_clear()
            return
        for word, key in _SHAPE_WORDS.items():
            if word in text:
                self._draw_shape(key)
                return
        for word, digit in config.NUMWORDS.items():
            if word in text.split():
                self._draw_text(str(digit))
                return
        for trigger in ("draw ", "write ", "spell ", "show ", "letter ", "number "):
            if trigger in text:
                rest = text.split(trigger, 1)[1]
                cleaned = "".join(c for c in rest if c.isalnum() or c == " ").strip()
                cleaned = cleaned.replace("a ", "").replace("the ", "").strip()
                if cleaned:
                    self._draw_text(cleaned)
                    return
        token = "".join(c for c in text if c.isalnum())
        if 1 <= len(token) <= 10:
            self._draw_text(token)

    # ---- camera -----------------------------------------------------------
    def _toggle_cam(self, on: bool) -> None:
        if on:
            ok, msg = camera_worker.dependencies_available()
            if not ok:
                self.toolbar.btn_cam.setChecked(False)
                self._say("Camera helper isn't installed yet.")
                self.cam_label.setText(msg)
                return
            self._cam = camera_worker.HandWorker()
            self._cam.face_on = self._face_on        # respect the face toggle
            self._cam.frameReady.connect(self._on_frame)
            self._cam.handResult.connect(self._on_hand)
            self._cam.gestureName.connect(self._on_gesture)
            self._cam.headMoved.connect(self._on_head)
            self._cam.statusChanged.connect(self._on_cam_status)
            self._cam.start()
            self.cam_label.setText("Waking up the camera… 📷\n(first time downloads a small model)")
            self._say("I can see you! Point one finger to draw! ☝️")
        elif self._cam is not None:
            self._cam.stop()
            self._cam.wait(1500)
            self._cam = None
            self._pens.clear()
            self.board.air_clear()
            self.pip.look_away()
            self.cam_label.setText("Camera is napping 😴")

    def _on_cam_status(self, msg: str) -> None:
        if msg != "ready":
            self.cam_label.setText(msg)

    def _on_frame(self, img: QImage) -> None:
        self.cam_label.setPixmap(QPixmap.fromImage(img).scaled(
            self.cam_label.width(), self.cam_label.height(),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def _on_hand(self, hands: object) -> None:
        """Drive air-draw (one continuous pen per hand) and finger-counting from
        the per-frame list of detected hands."""
        hands = hands or []
        if not hands:
            self._stable_count = -1
            if self._air_on:
                self._air_lost()
            return
        if self._air_on:
            seen = set()
            for hand in hands:
                if len(hand["lm"]) >= 13:
                    self._air_update_pen(hand)
                    seen.add(hand["label"])
            for label, pen in self._pens.items():     # hands missing this frame
                if label not in seen:
                    pen["miss"] += 1
            self._retire_pens()
            self._update_air_cursor()
        if self._num_on:
            # both hands count -> up to 10 fingers
            total = sum(_count_fingers(h["lm"]) for h in hands if len(h["lm"]) >= 21)
            self._handle_count(total)

    # ---- air-draw pen tracks (one per hand, keyed on handedness) -----------
    @staticmethod
    def _map_air(nx: float, ny: float) -> tuple[float, float]:
        """Map a normalised fingertip to board coords, expanding the comfortable
        central camera zone to the *whole* canvas (so the child can reach edges)."""
        m = _AIR_MARGIN
        span = 1.0 - 2 * m
        rx = min(1.0, max(0.0, (nx - m) / span))
        ry = min(1.0, max(0.0, (ny - m) / span))
        return rx * config.CANVAS_W, ry * config.CANVAS_H

    def _air_update_pen(self, hand: dict) -> None:
        """Update one hand's pen: smooth, debounce pen-down, ink a segment."""
        lm = hand["lm"]
        cx, cy = self._map_air(lm[8][0], lm[8][1])
        idx_up = lm[8][1] < lm[6][1]
        mid_up = lm[12][1] < lm[10][1]
        raw_down = idx_up and not mid_up
        pen = self._pens.get(hand["label"])
        if pen is None:
            pen = {"sx": cx, "sy": cy, "last": None, "down": False, "up": 0, "miss": 0}
            self._pens[hand["label"]] = pen
        else:
            a = _AIR_EMA
            pen["sx"] = a * cx + (1 - a) * pen["sx"]
            pen["sy"] = a * cy + (1 - a) * pen["sy"]
        pen["miss"] = 0
        if raw_down:                       # debounce: 1-frame flicker won't lift
            pen["up"] = 0
            pen["down"] = True
        else:
            pen["up"] += 1
            if pen["up"] >= _AIR_LIFT_FRAMES:
                pen["down"] = False
        if pen["down"]:
            if pen["last"] is not None:
                self.board.air_stroke(pen["last"][0], pen["last"][1], pen["sx"], pen["sy"])
            pen["last"] = (pen["sx"], pen["sy"])
        else:
            pen["last"] = None

    def _retire_pens(self) -> None:
        """Lift pens after a short grace (bridges tiny gaps), forget them later."""
        for label in list(self._pens):
            pen = self._pens[label]
            if pen["miss"] >= _AIR_GRACE_FRAMES:
                pen["down"] = False
                pen["last"] = None         # a returning hand starts a fresh stroke
            if pen["miss"] >= _AIR_DROP_FRAMES:
                del self._pens[label]

    def _air_lost(self) -> None:
        """No hands this frame: age every pen, then refresh the cursor."""
        for pen in self._pens.values():
            pen["miss"] += 1
        self._retire_pens()
        self._update_air_cursor()

    def _update_air_cursor(self) -> None:
        """Float the pen at the most-recently-active hand (or hide it)."""
        active = [p for p in self._pens.values() if p["miss"] == 0]
        if active:
            pen = next((p for p in active if p["down"]), active[0])
            self.board.air_cursor(pen["sx"], pen["sy"])
        else:
            self.board.air_clear()

    def _on_gesture(self, name: str) -> None:
        """Robust hand-gesture commands. Gated OFF while air-draw or Numbers mode
        is active (the recognized gesture must not fight the landmark-driven mode).
        Thumb_Up = a quick cheer; Victory must be HELD to wipe (destructive)."""
        if self._air_on or self._num_on:
            self._gesture, self._gesture_frames, self._gesture_fired = "None", 0, False
            return
        if name != self._gesture:                  # new gesture run starts here
            self._gesture, self._gesture_frames, self._gesture_fired = name, 1, False
            return
        self._gesture_frames += 1
        if self._gesture_fired:
            return
        if name == "Thumb_Up" and self._gesture_frames >= 3:
            self._gesture_fired = True
            self.pip.celebrate()
            self._say("Yay! Great job! 🌟")
        elif name == "Victory" and self._gesture_frames >= 8:   # hold-to-confirm
            self._gesture_fired = True
            self._on_clear()

    def _on_head(self, nx: float, ny: float, nz: float) -> None:
        if self._face_on:
            self.pip.look_at(nx, ny)

    def _toggle_face(self, on: bool) -> None:
        self._face_on = on
        if on and self._cam is None:
            self.toolbar.btn_cam.setChecked(True)   # starts the camera worker
        if self._cam is not None:
            self._cam.face_on = on
        if on:
            self._say("Peek-a-boo! Pip is watching you! 👀")
        else:
            self.pip.look_away()

    def _handle_count(self, count: int) -> None:
        self.cam_label.setToolTip(f"Fingers: {count}")
        if count != self._stable_count:
            self._stable_count = count
            self._count_clock.restart()
            self._count_announced = False
        elif (not self._count_announced and count >= 1
              and self._count_clock.elapsed() > 1100 and not self.board.is_animating()):
            self._count_announced = True
            self._say(f"I see {count} finger{'s' if count > 1 else ''}! Let's draw {count}!")
            self._draw_text(str(count))

    def _toggle_air(self, on: bool) -> None:
        self._air_on = on
        if on and self._cam is None:
            self.toolbar.btn_cam.setChecked(True)
        if on:
            self._say("Your turn! Point one finger and draw! ☝️")
        else:
            self._pens.clear()
            self.board.air_clear()

    def _toggle_num(self, on: bool) -> None:
        self._num_on = on
        if on and self._cam is None:
            self.toolbar.btn_cam.setChecked(True)
        if on:
            self._say("Show me your fingers! How many? ✋")

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt override)
        self._sched.stop()
        for worker in (self._cam, self._voice):
            if worker is not None:
                worker.stop()
                worker.wait(5000)   # voice listen() may block a couple of seconds
        self._speaker.shutdown()
        super().closeEvent(event)


def _count_fingers(pts: list) -> int:
    """Count extended fingers from 21 hand landmarks (thumb test is deliberately simple)."""
    count = 0
    for tip, pip in ((8, 6), (12, 10), (16, 14), (20, 18)):
        if pts[tip][1] < pts[pip][1]:
            count += 1
    d = lambda a, b: ((pts[a][0] - pts[b][0]) ** 2 + (pts[a][1] - pts[b][1]) ** 2) ** 0.5
    if d(4, 5) > d(3, 5) * 1.15:
        count += 1
    return count


_STYLE = """
#wall { background: qradialgradient(cx:0.5, cy:0, radius:1.2, fx:0.5, fy:0,
        stop:0 #fff6df, stop:0.5 #fce9c8, stop:1 #f6dca8); }
#wall[calm="true"] { background: #f3eee2; }   /* calm mode: flat, soft, low-stimulation */
#title { font-family:'Comic Sans MS'; font-size:28px; font-weight:bold; color:white;
         padding:4px; }
QPushButton#mode { background:white; border:none; border-radius:16px; padding:8px 14px;
       font-family:'Comic Sans MS'; font-size:14px; font-weight:bold; color:#2b2440; }
QPushButton#mode:checked { background:#ff7bbf; color:white; }
QPushButton#gear { background:white; border:none; border-radius:18px; font-size:18px;
       min-width:38px; min-height:38px; }
#card { background:#fffdf6; border-radius:18px; }
#bubble { background:white; border:3px solid #3aa0ff; border-radius:16px; padding:8px;
          font-family:'Comic Sans MS'; font-size:15px; color:#2a5f8f; min-height:38px; }
#cam { background:#2a2440; color:#cdbfe6; border-radius:12px;
       font-family:'Comic Sans MS'; font-size:14px; }
#flashcard { background:#fffdf6; border-radius:18px; border:3px solid #ff7bbf; }
#flashcap { font-family:'Comic Sans MS'; font-size:18px; font-weight:bold; color:#d6418f; }
QPushButton#gbtn { background:white; border:none; border-radius:12px;
       font-family:'Comic Sans MS'; font-size:18px; font-weight:bold; color:#2b2440; }
QPushButton#gbtn:hover { background:#fff2cc; }
QPushButton#gbtn:pressed { background:#ffe49a; }
QPushButton#tab { background:#f0e7d2; border:none; border-radius:13px; padding:6px 14px;
       font-family:'Comic Sans MS'; font-size:14px; color:#9a8a66; }
QPushButton#tab:checked { background:#ff7bbf; color:white; }
QPushButton#ctrl { background:white; border:none; border-radius:13px;
       font-family:'Comic Sans MS'; font-size:13px; color:#2b2440; }
QPushButton#ctrl:checked { background:#3ec46d; color:white; }
QPushButton#clear { background:#ff5a5a; color:white; border:none; border-radius:13px;
       font-family:'Comic Sans MS'; font-size:14px; }
"""


def main() -> int:
    """Launch the game."""
    app = QApplication(sys.argv)
    app.setApplicationName("Pip's Magic Classroom")
    win = MainWindow()
    win.show()
    win._say("Hi! I'm Pip! Tell me a letter or number, and I'll draw it!")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
