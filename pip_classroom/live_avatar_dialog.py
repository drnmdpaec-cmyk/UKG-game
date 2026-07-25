"""Dialog: pick a family face + a line, lip-sync the photo with Wav2Lip on this
device, then play it. The heavy work runs in LiveAvatarWorker (off the UI thread).

Unlike the SadTalker "keepsake video" dialog, this renders on the CPU in a minute
or two for a short line — realistic enough to feel like the photo is talking with
the child — and the photo never leaves the machine.
"""
from __future__ import annotations

import os
import shutil

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QLineEdit, QProgressBar, QPushButton,
                             QVBoxLayout, QWidget)

from . import live_avatar
from .settings_store import SettingsStore

_DEFAULT_LINE = "Hello! Let's learn together!"


class LiveAvatarDialog(QDialog):
    """Choose a face, type a short line, lip-sync the photo on-device and play it."""

    def __init__(self, store: SettingsStore, default_face: str = "",
                 voice_hint: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._voice_hint = voice_hint
        self._worker: live_avatar.LiveAvatarWorker | None = None
        self._result_mp4 = ""
        self._player = None
        self.setWindowTitle("🎭 Talk Live (realistic)")
        self.setMinimumSize(540, 470)
        self.setStyleSheet(_STYLE)

        root = QVBoxLayout(self)
        root.addWidget(self._label("Choose a family face:"))
        self.faces = QComboBox()
        for f in store.list_faces():
            self.faces.addItem(QIcon(QPixmap(f["path"])), f["name"], f["path"])
        root.addWidget(self.faces)
        if default_face:
            i = self.faces.findData(default_face)
            if i >= 0:
                self.faces.setCurrentIndex(i)

        root.addWidget(self._label("What should they say? (keep it short!)"))
        self.line = QLineEdit(_DEFAULT_LINE)
        self.line.setMaxLength(120)
        root.addWidget(self.line)
        note = self._label("🔒 The photo stays on this device. It renders on the CPU, "
                           "so a short line (a few words) takes about a minute or two.")
        note.setWordWrap(True)
        root.addWidget(note)

        self.make = QPushButton("🎭 Make it talk")
        self.make.setObjectName("go")
        self.make.clicked.connect(self._start)
        root.addWidget(self.make)

        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.hide()
        root.addWidget(self.bar)

        self._video_area = QVBoxLayout()
        root.addLayout(self._video_area, 1)

        btns = QHBoxLayout()
        self.replay = QPushButton("▶ Play again")
        self.replay.clicked.connect(self._play)
        self.replay.hide()
        self.save = QPushButton("💾 Save…")
        self.save.clicked.connect(self._save)
        self.save.hide()
        close = QPushButton("Done")
        close.clicked.connect(self.reject)
        btns.addWidget(self.replay)
        btns.addWidget(self.save)
        btns.addStretch(1)
        btns.addWidget(close)
        root.addLayout(btns)

        ok, msg = live_avatar.available()
        if not ok:
            self.make.setEnabled(False)
            self.status.setText(msg)
        elif self.faces.count() == 0:
            self.make.setEnabled(False)
            self.status.setText("Add a family face first (use “Choose Helper”).")

    def _label(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("hint")
        return lab

    # ---- render -----------------------------------------------------------
    def _start(self) -> None:
        path = self.faces.currentData()
        text = self.line.text().strip()
        if not path or not text:
            return
        self.make.setEnabled(False)
        self.replay.hide()
        self.save.hide()
        self.bar.show()
        self._worker = live_avatar.LiveAvatarWorker(path, text, self._voice_hint)
        self._worker.progress.connect(self.status.setText)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_fail)
        self._worker.start()

    def _on_done(self, mp4: str) -> None:
        self._result_mp4 = mp4
        self.bar.hide()
        self.make.setEnabled(True)
        self.status.setText("Here you go! 🎉")
        self.replay.show()
        self.save.show()
        self._play()

    def _on_fail(self, msg: str) -> None:
        self.bar.hide()
        self.make.setEnabled(True)
        self.status.setText(msg)

    # ---- playback ---------------------------------------------------------
    def _play(self) -> None:
        if not self._result_mp4 or not os.path.isfile(self._result_mp4):
            return
        try:
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PyQt6.QtMultimediaWidgets import QVideoWidget
            if self._player is None:
                self._video = QVideoWidget()
                self._video.setMinimumHeight(220)
                self._video_area.addWidget(self._video)
                self._player = QMediaPlayer()
                self._audio = QAudioOutput()
                self._player.setAudioOutput(self._audio)
                self._player.setVideoOutput(self._video)
            self._player.setSource(QUrl.fromLocalFile(self._result_mp4))
            self._player.play()
        except Exception:
            try:
                os.startfile(self._result_mp4)
            except Exception:
                self.status.setText("Made the video, but couldn't play it here.")

    def _save(self) -> None:
        if not self._result_mp4:
            return
        dest, _ = QFileDialog.getSaveFileName(self, "Save talking avatar",
                                              "pip_talking_avatar.mp4", "Video (*.mp4)")
        if dest:
            try:
                shutil.copyfile(self._result_mp4, dest)
            except Exception:
                self.status.setText("Couldn't save there — try another folder.")

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            self._worker.stop()
            self._worker.wait(3000)
        if self._player is not None:
            self._player.stop()
        super().closeEvent(event)


_STYLE = """
QDialog { background:#fff6df; }
#hint { font-family:'Comic Sans MS'; font-size:13px; color:#8a7a55; }
#status { font-family:'Comic Sans MS'; font-size:13px; color:#2a5f8f; }
QComboBox, QLineEdit { font-family:'Comic Sans MS'; font-size:14px; padding:6px;
       border:2px solid #ffd9a8; border-radius:10px; background:white; }
QPushButton { font-family:'Comic Sans MS'; font-size:14px; padding:7px 12px;
       border:none; border-radius:12px; background:white; color:#2b2440; }
QPushButton#go { background:#a06bff; color:white; font-size:16px; font-weight:bold; }
QPushButton#go:disabled { background:#d3c2ef; color:#fff; }
"""
