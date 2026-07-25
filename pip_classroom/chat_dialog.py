"""Ask Pip — a calm chat where Pip answers via the local LLM.

The child can SPEAK (mic → transcript → LLM) or a grown-up can TYPE. Pip's reply
is shown and spoken in the teacher voice. Heard speech is echoed back ("I heard:
…") so mis-transcriptions are obvious and language is modelled. The feature is
parent-enabled in Settings and OFF by default.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .llm_worker import ChatWorker
from .talk_mic import TranscribeOnce, dependencies_available
from .vlm_worker import VlmChatWorker

_MAX_TURNS = 8   # keep the last few exchanges for context (small models, short ctx)


class ChatDialog(QDialog):
    """Free-form, child-safe conversation with Pip.

    The brain is either the local Ollama model (llm_worker) or, when the parent
    has enabled it, the smarter cloud model Claude Fable 5 (vlm_worker) — which
    can also look at what the child draws on the whiteboard.
    """

    def __init__(self, speaker, store, mic_pause: Optional[Callable],
                 mic_resume: Optional[Callable], board=None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._speaker = speaker
        self._store = store
        self._mic_pause = mic_pause
        self._mic_resume = mic_resume
        self._board = board                      # WhiteboardWidget, or None
        self._messages: list[dict] = []
        self._worker = None
        self._listener: TranscribeOnce | None = None
        self._first_call = True
        self._think = QTimer(self)
        self._think.timeout.connect(self._tick_think)
        self._think_n = 0
        self.setModal(True)
        self.resize(560, 620)
        self.setWindowTitle("Ask Pip")
        self._build_ui()
        self._greet()

    # ---- UI ---------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        title = QLabel("🗣️ Ask Pip")
        title.setObjectName("title")
        root.addWidget(title)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setObjectName("scroll")
        inner = QWidget()
        self._log = QVBoxLayout(inner)
        self._log.addStretch(1)
        self._scroll.setWidget(inner)
        root.addWidget(self._scroll, 1)

        self._status = QLabel("")
        self._status.setObjectName("status")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._status)

        row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a question for Pip…")
        self._input.returnPressed.connect(self._on_send_clicked)
        # Only shown when the cloud brain is allowed to look at drawings.
        self._draw = QPushButton("🎨 Show drawing")
        self._draw.setObjectName("mic")
        self._draw.setCheckable(True)
        self._draw.setChecked(True)
        self._draw.setToolTip("Send my whiteboard drawing so Pip can talk about it")
        self._draw.setVisible(self._can_show_drawing())
        self._mic = QPushButton("🎤")
        self._mic.setObjectName("mic")
        self._mic.clicked.connect(self._on_mic)
        self._send = QPushButton("Send")
        self._send.setObjectName("send")
        self._send.clicked.connect(self._on_send_clicked)
        row.addWidget(self._input, 1)
        row.addWidget(self._draw)
        row.addWidget(self._mic)
        row.addWidget(self._send)
        root.addLayout(row)

        close = QPushButton("Close")
        close.setObjectName("ghost")
        close.clicked.connect(self.accept)
        crow = QHBoxLayout()
        crow.addStretch(1)
        crow.addWidget(close)
        root.addLayout(crow)
        self.setStyleSheet(_STYLE)

    # ---- which brain? -----------------------------------------------------
    def _vlm_active(self) -> bool:
        """True when the smarter cloud brain (Fable 5) is the active one."""
        return bool(self._store.get("vlm_enabled")
                    and self._store.get("vlm_provider") == "anthropic")

    def _brain_enabled(self) -> bool:
        """True when *some* brain (cloud or local) is turned on."""
        return bool(self._store.get("vlm_enabled") or self._store.get("llm_enabled"))

    def _can_show_drawing(self) -> bool:
        """True when the cloud brain is allowed to look at whiteboard drawings."""
        return bool(self._board is not None and self._vlm_active()
                    and self._store.get("vlm_see_drawings")
                    and self._store.get("vlm_consent"))

    def _greet(self) -> None:
        if not self._brain_enabled():
            self._add("pip", "Hi! Ask Pip is sleeping. A grown-up can turn it on "
                             "in ⚙️ Settings.")
            self._input.setEnabled(False)
            self._mic.setEnabled(False)
            self._send.setEnabled(False)
            return
        self._add("pip", "Hi! I'm Pip. Ask me anything — talk to me or type! 💛")
        self._speaker.say("Hi! I'm Pip. Ask me anything! You can talk to me, or type.")

    # ---- chat bubbles -----------------------------------------------------
    def _add(self, who: str, text: str) -> None:
        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setObjectName("you" if who == "you" else "pipmsg")
        wrap = QHBoxLayout()
        if who == "you":
            wrap.addStretch(1)
            wrap.addWidget(bubble)
        else:
            wrap.addWidget(bubble)
            wrap.addStretch(1)
        holder = QWidget()
        holder.setLayout(wrap)
        self._log.insertWidget(self._log.count() - 1, holder)
        QTimer.singleShot(30, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()))

    # ---- sending ----------------------------------------------------------
    def _on_send_clicked(self) -> None:
        self._send_text(self._input.text())

    def _send_text(self, text: str) -> None:
        text = (text or "").strip()
        if not text or self._worker is not None:
            return
        self._input.clear()
        self._add("you", text)
        self._messages.append({"role": "user", "content": text})
        self._messages = self._messages[-_MAX_TURNS:]
        self._set_busy(True)
        self._worker = self._make_worker(list(self._messages))
        self._worker.replied.connect(self._on_reply)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._clear_worker)
        self._worker.start()

    def _make_worker(self, messages: list):
        """Build the cloud (Fable 5) or local (Ollama) chat worker for this turn."""
        if self._vlm_active():
            drawing = None
            if self._can_show_drawing() and self._draw.isChecked() \
                    and not self._board.is_blank():
                drawing = self._board.board_png()
                if drawing:
                    self._add("you", "🎨 (showing my drawing)")
            return VlmChatWorker(self._store.get("vlm_api_key"),
                                 self._store.get("vlm_model"), messages, drawing)
        return ChatWorker(
            self._store.get("llm_url"), self._store.get("llm_model"),
            self._store.get("llm_key"), messages, self._first_call)

    def _on_reply(self, text: str) -> None:
        self._first_call = False
        self._set_busy(False)
        self._add("pip", text)
        self._messages.append({"role": "assistant", "content": text})
        self._messages = self._messages[-_MAX_TURNS:]
        self._speaker.say(text)

    def _on_failed(self, kid_line: str, diagnostic: str) -> None:
        self._set_busy(False)
        self._add("pip", kid_line)
        self._status.setText(f"⚠ {diagnostic}")
        self._speaker.say(kid_line)

    def _clear_worker(self) -> None:
        self._worker = None

    # ---- voice input ------------------------------------------------------
    def _on_mic(self) -> None:
        if self._listener is not None or not dependencies_available():
            if not dependencies_available():
                self._status.setText("⚠ Voice needs SpeechRecognition + PyAudio. You can type instead.")
            return
        if self._mic_pause:
            self._mic_pause()
        self._status.setText("🎧 Listening… speak to Pip!")
        self._listener = TranscribeOnce(window_s=8.0)
        self._listener.heard.connect(self._on_heard)
        self._listener.failed.connect(self._on_listen_failed)
        self._listener.finished.connect(self._clear_listener)
        self._listener.start()

    def _on_heard(self, text: str) -> None:
        self._status.setText("")
        if not text:
            self._on_listen_failed("not-understood")
            return
        # echo what we heard so mis-transcriptions are obvious + language is modelled
        self._speaker.say(f"I heard: {text}")
        self._send_text(text)

    def _on_listen_failed(self, _reason: str) -> None:
        self._status.setText("I didn't catch that — try again, or type it! 😊")

    def _clear_listener(self) -> None:
        self._listener = None
        if self._mic_resume:
            self._mic_resume()

    # ---- busy / thinking animation ---------------------------------------
    def _set_busy(self, busy: bool) -> None:
        self._send.setEnabled(not busy)
        self._mic.setEnabled(not busy)
        if busy:
            self._think_n = 0
            self._status.setText("Pip is thinking 🤔")
            self._think.start(450)
        else:
            self._think.stop()
            if self._status.text().startswith("Pip is thinking"):
                self._status.setText("")

    def _tick_think(self) -> None:
        self._think_n = (self._think_n + 1) % 4
        self._status.setText("Pip is thinking 🤔" + "." * self._think_n)

    # ---- teardown ---------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._think.stop()
        if self._listener is not None:
            self._listener.stop()
            self._listener.wait(1500)
        if self._worker is not None:
            self._worker.wait(2000)
        super().closeEvent(event)


_STYLE = """
QDialog { background:#fffdf6; }
#title { font-family:'Comic Sans MS'; font-size:20px; font-weight:bold; color:#b5577f; }
#scroll { background:#fbf4e4; border:none; border-radius:14px; }
#pipmsg { background:white; border:2px solid #3aa0ff; border-radius:14px; padding:8px 11px;
    font-family:'Comic Sans MS'; font-size:15px; color:#2a5f8f; max-width:380px; }
#you { background:#ffe0f0; border:2px solid #ff7bbf; border-radius:14px; padding:8px 11px;
    font-family:'Comic Sans MS'; font-size:15px; color:#a33b78; max-width:380px; }
#status { font-family:'Comic Sans MS'; font-size:12px; color:#9a7c5e; }
QLineEdit { border:2px solid #e3d8bd; border-radius:12px; padding:8px;
    font-family:'Comic Sans MS'; font-size:15px; }
QPushButton#send { background:#3ec46d; color:white; border:none; border-radius:12px;
    padding:8px 16px; font-family:'Comic Sans MS'; font-size:15px; }
QPushButton#mic { background:white; border:2px solid #e3d8bd; border-radius:12px;
    padding:6px 10px; font-size:18px; }
QPushButton#ghost { background:white; border:1px solid #e3d8bd; border-radius:12px;
    padding:7px 14px; font-family:'Comic Sans MS'; font-size:13px; color:#2b2440; }
"""
