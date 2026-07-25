"""One-time, parent-facing consent screen for the cloud teaching brain.

The app is private-by-default: family photos stay on the device and the AI
never receives raw images (mirrors the global rule). Turning on the *cloud*
teaching brain (Claude Fable 5 or a generic endpoint) sends data off-device, so
before that switch flips we show — in plain words — exactly what leaves the
machine and what never does. The parent must tick the box and press Agree.

`ask_consent()` returns True only on an explicit, informed agree; the caller
persists the result in SettingsStore ("vlm_consent") so it's asked once.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QDialog, QLabel, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget)


class ConsentDialog(QDialog):
    """Explain the data flow of the cloud teaching brain and collect agreement."""

    def __init__(self, provider: str, sees_drawings: bool,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._provider = provider
        self._sees_drawings = sees_drawings
        self.setWindowTitle("Turn on cloud helper — grown-up check")
        self.setModal(True)
        self.resize(560, 560)
        self._build_ui()

    # ---- what actually leaves the device, in plain words ------------------
    def _service_name(self) -> str:
        return "Anthropic (Claude Fable 5)" if self._provider == "anthropic" \
            else "the internet address you set in Settings"

    def _build_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)

        title = QLabel("🔐 Before you turn on the cloud helper")
        title.setObjectName("h2")
        title.setWordWrap(True)
        lay.addWidget(title)

        intro = QLabel(
            "Pip's normal helper works fully on this device. The <b>cloud "
            "helper</b> is smarter, but to do that it sends some things over the "
            "internet to <b>%s</b>. Here is exactly what happens." % self._service_name())
        intro.setObjectName("p")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        lay.addWidget(self._card(
            "✅ Stays on this device — never sent",
            ["Your family photos and the chosen helper face.",
             "The realistic talking-avatar video (made here on this machine).",
             "Your settings and voice choices."],
            good=True))

        sent = ["The words your child types or says to Pip (as text)."]
        if self._sees_drawings:
            sent.append("A picture of what your child DRAWS on the whiteboard — "
                        "so Pip can talk about it. (Only the drawing, never a face.)")
        lay.addWidget(self._card(
            "☁️ Sent to the cloud helper to answer",
            sent, good=False))

        note = QLabel(
            "The helper is a computer service, not a person. Replies are still "
            "passed through Pip's child-safe filter before your child hears them. "
            "You can turn the cloud helper off any time in ⚙️ Settings, and it "
            "stays off until you turn it on. You provide your own API key.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        self._agree_box = QCheckBox(
            "I'm the grown-up. I understand what is sent, and I agree.")
        self._agree_box.toggled.connect(self._sync_button)
        lay.addWidget(self._agree_box)

        self._ok = QPushButton("Agree & turn on")
        self._ok.setObjectName("done")
        self._ok.setEnabled(False)
        self._ok.clicked.connect(self.accept)
        lay.addWidget(self._ok)

        cancel = QPushButton("No thanks — keep it off")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)

        lay.addStretch(1)
        self.setStyleSheet(_STYLE)

    def _card(self, heading: str, items: list[str], good: bool) -> QWidget:
        card = QWidget()
        card.setObjectName("cardGood" if good else "cardSend")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 10, 14, 12)
        h = QLabel(heading)
        h.setObjectName("cardh")
        h.setWordWrap(True)
        box.addWidget(h)
        for it in items:
            row = QLabel("•  " + it)
            row.setObjectName("carditem")
            row.setWordWrap(True)
            box.addWidget(row)
        return card

    def _sync_button(self, checked: bool) -> None:
        self._ok.setEnabled(checked)


def ask_consent(provider: str, sees_drawings: bool,
                parent: Optional[QWidget] = None) -> bool:
    """Show the consent screen; return True only on an explicit, informed agree."""
    dlg = ConsentDialog(provider, sees_drawings, parent)
    return dlg.exec() == QDialog.DialogCode.Accepted


_STYLE = """
QDialog { background:#fffdf6; }
#h2 { font-family:'Comic Sans MS'; font-size:19px; font-weight:bold; color:#b5577f; }
#p { font-family:'Segoe UI'; font-size:13px; color:#3a3346; }
#hint { color:#8a7c5e; font-size:12px; }
#cardGood { background:#eafaf0; border:2px solid #b7e6c8; border-radius:14px; }
#cardSend { background:#fff3e6; border:2px solid #f2d3ab; border-radius:14px; }
#cardh { font-family:'Comic Sans MS'; font-size:14px; font-weight:bold; color:#3a3346; }
#carditem { font-family:'Segoe UI'; font-size:12.5px; color:#3a3346; }
QCheckBox { font-family:'Segoe UI'; font-size:13px; font-weight:bold; margin-top:6px; }
QPushButton#done { background:#3ec46d; color:white; border:none; border-radius:14px;
    padding:11px 18px; font-family:'Comic Sans MS'; font-size:15px; }
QPushButton#done:disabled { background:#bfe6cc; color:#eafaf0; }
QPushButton#ghost { background:white; border:1px solid #e3d8bd; border-radius:12px;
    padding:8px 14px; font-family:'Comic Sans MS'; font-size:13px; color:#2b2440; }
"""
