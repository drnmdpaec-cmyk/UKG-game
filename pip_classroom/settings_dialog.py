"""Grown-up Settings — teacher voice, prompt pacing, calm/senses, family faces.

Mirrors the web version's settings sheet. Family photos are imported into the
on-device gallery (see settings_store) and never leave the machine.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog,
                             QFileDialog, QFrame, QHBoxLayout, QInputDialog,
                             QLabel, QLineEdit, QPushButton, QScrollArea,
                             QSlider, QVBoxLayout, QWidget)

from .consent_dialog import ask_consent
from .llm_worker import ChatWorker
from .prompts import _round_pixmap
from .vlm_worker import VlmChatWorker

_FREQS = [("Off", "off"), ("Gentle", "gentle"), ("Medium", "medium"), ("Lots", "lots")]


class SettingsDialog(QDialog):
    """Parent-facing controls; every change is saved and applied immediately."""

    def __init__(self, speaker, store, on_modes_changed: Callable[[], None],
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._speaker = speaker
        self._store = store
        self._on_modes = on_modes_changed
        self.setWindowTitle("Grown-up Settings")
        self.setModal(True)
        self.resize(560, 680)
        self._build_ui()

    def _build_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(8)

        lay.addWidget(self._h2("⚙️ Grown-up Settings"))

        # ---- teacher voice ----
        lay.addWidget(self._h3("Teacher voice"))
        self._voice = QComboBox()
        for v in self._speaker.voices():
            self._voice.addItem(v.name(), v.name())
        want = self._store.get("voice_name")
        if want:
            i = self._voice.findData(want)
            if i >= 0:
                self._voice.setCurrentIndex(i)
        self._voice.currentIndexChanged.connect(self._voice_changed)
        lay.addLayout(self._row("Voice", self._voice))
        self._rate = self._slider(-100, 100, int(self._store.get("rate") * 100), self._rate_changed)
        self._pitch = self._slider(-100, 100, int(self._store.get("pitch") * 100), self._pitch_changed)
        self._vol = self._slider(0, 100, int(self._store.get("volume") * 100), self._vol_changed)
        lay.addLayout(self._row("Speed", self._rate))
        lay.addLayout(self._row("Pitch", self._pitch))
        lay.addLayout(self._row("Volume", self._vol))
        try_btn = QPushButton("🔊 Try the voice")
        try_btn.setObjectName("ghost")
        try_btn.clicked.connect(lambda: self._speaker.say(
            "Hello! I'm Pip, your classroom friend. Let's learn together!"))
        lay.addWidget(try_btn)

        # ---- prompt frequency ----
        lay.addWidget(self._h3("Talk prompts — how often Pip invites your child to speak"))
        freq_row = QHBoxLayout()
        self._freq_group = QButtonGroup(self)
        cur = self._store.get("freq")
        for label, key in _FREQS:
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(key == cur)
            b.clicked.connect(lambda _=False, k=key: self._store.set("freq", k))
            self._freq_group.addButton(b)
            freq_row.addWidget(b)
        lay.addLayout(freq_row)
        lay.addWidget(self._check("Listen for my child's voice (any try counts!)",
                                  "mic_assist"))

        # ---- calm & senses ----
        lay.addWidget(self._h3("Calm & senses"))
        lay.addWidget(self._check("Calm mode (soft colours, no busy decorations)", "calm", True))
        lay.addWidget(self._check("Reduce motion (less animation)", "reduce", True))
        lay.addWidget(self._check("Mute all sounds", "mute"))

        # ---- family faces ----
        lay.addWidget(self._h3("Family faces — stays on this device only"))
        add = QPushButton("➕ Add a face")
        add.setObjectName("ghost")
        add.clicked.connect(self._add_face)
        lay.addWidget(add)
        self._faces_box = QWidget()
        self._faces_lay = QVBoxLayout(self._faces_box)
        self._faces_lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._faces_box)
        self._render_faces()

        # ---- Ask Pip (local AI) ----
        lay.addWidget(self._h3("Ask Pip — local AI chat (off by default)"))
        lay.addWidget(self._check("Let Pip answer free questions using my local LLM", "llm_enabled"))
        self._llm_url = QLineEdit(self._store.get("llm_url"))
        self._llm_url.editingFinished.connect(
            lambda: self._store.set("llm_url", self._llm_url.text().strip()))
        self._llm_model = QLineEdit(self._store.get("llm_model"))
        self._llm_model.editingFinished.connect(
            lambda: self._store.set("llm_model", self._llm_model.text().strip()))
        self._llm_key = QLineEdit(self._store.get("llm_key"))
        self._llm_key.setPlaceholderText("(optional — Ollama needs none)")
        self._llm_key.editingFinished.connect(
            lambda: self._store.set("llm_key", self._llm_key.text().strip()))
        lay.addLayout(self._row("API URL", self._llm_url))
        lay.addLayout(self._row("Model", self._llm_model))
        lay.addLayout(self._row("API key", self._llm_key))
        test = QPushButton("🔌 Test connection")
        test.setObjectName("ghost")
        test.clicked.connect(self._test_llm)
        lay.addWidget(test)
        self._llm_status = QLabel("")
        self._llm_status.setObjectName("hint")
        self._llm_status.setWordWrap(True)
        lay.addWidget(self._llm_status)
        tip = QLabel("Tip: this local helper also accepts ANY OpenAI-compatible URL "
                     "+ key (a generic provider), not just Ollama.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        self._build_cloud_section(lay)
        self._build_avatar_section(lay)

        done = QPushButton("Done")
        done.setObjectName("done")
        done.clicked.connect(self.accept)
        lay.addStretch(1)
        lay.addWidget(done)
        self.setStyleSheet(_STYLE)

    # ---- small builders ---------------------------------------------------
    def _h2(self, t: str) -> QLabel:
        lbl = QLabel(t)
        lbl.setObjectName("h2")
        return lbl

    def _h3(self, t: str) -> QLabel:
        lbl = QLabel(t)
        lbl.setObjectName("h3")
        return lbl

    def _row(self, label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setMinimumWidth(70)
        row.addWidget(lbl)
        row.addWidget(widget, 1)
        return row

    def _slider(self, lo: int, hi: int, val: int, slot) -> QSlider:
        s = QSlider(Qt.Orientation.Horizontal)
        s.setMinimum(lo)
        s.setMaximum(hi)
        s.setValue(val)
        s.valueChanged.connect(slot)
        return s

    def _check(self, text: str, key: str, mode: bool = False) -> QCheckBox:
        c = QCheckBox(text)
        c.setChecked(bool(self._store.get(key)))
        c.toggled.connect(lambda v, k=key, m=mode: self._toggle(k, v, m))
        return c

    # ---- handlers ---------------------------------------------------------
    def _toggle(self, key: str, val: bool, mode: bool) -> None:
        self._store.set(key, val)
        self._speaker.apply_settings()
        if mode:
            self._on_modes()

    def _test_llm(self) -> None:
        """Ping the configured LLM with a tiny prompt and report the result."""
        self._store.set("llm_url", self._llm_url.text().strip())
        self._store.set("llm_model", self._llm_model.text().strip())
        self._store.set("llm_key", self._llm_key.text().strip())
        self._llm_status.setText("⏳ Testing… (first call can take up to a minute)")
        self._llm_test = ChatWorker(
            self._store.get("llm_url"), self._store.get("llm_model"),
            self._store.get("llm_key"), [{"role": "user", "content": "Say hi in three words."}],
            first_call=True)
        self._llm_test.replied.connect(
            lambda t: self._llm_status.setText(f"✅ Connected! Pip said: “{t}”"))
        self._llm_test.failed.connect(
            lambda _kid, diag: self._llm_status.setText(f"❌ {diag}"))
        self._llm_test.start()

    # ---- smarter teaching: cloud Fable 5 ---------------------------------
    def _build_cloud_section(self, lay: QVBoxLayout) -> None:
        lay.addWidget(self._h3("Smarter teaching — Claude Fable 5 (cloud, off by default)"))
        why = QLabel("A cloud helper is smarter than the local one and can look at "
                     "what your child DRAWS. It uses the internet and your own API "
                     "key. Family photos are never sent — only typed/spoken words "
                     "and (if you allow it) the whiteboard drawing.")
        why.setObjectName("hint")
        why.setWordWrap(True)
        lay.addWidget(why)

        self._vlm_on = QCheckBox("Use the smarter cloud helper (Claude Fable 5)")
        self._vlm_on.setChecked(bool(self._store.get("vlm_enabled")))
        self._vlm_on.toggled.connect(self._toggle_vlm)
        lay.addWidget(self._vlm_on)

        self._vlm_key = QLineEdit(self._store.get("vlm_api_key"))
        self._vlm_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._vlm_key.setPlaceholderText("Your Anthropic API key (sk-ant-…)")
        self._vlm_key.editingFinished.connect(
            lambda: self._store.set("vlm_api_key", self._vlm_key.text().strip()))
        self._vlm_model = QLineEdit(self._store.get("vlm_model"))
        self._vlm_model.editingFinished.connect(
            lambda: self._store.set("vlm_model", self._vlm_model.text().strip()))
        lay.addLayout(self._row("API key", self._vlm_key))
        lay.addLayout(self._row("Model", self._vlm_model))

        self._vlm_draw = QCheckBox("Let Pip see what my child draws "
                                   "(sends the drawing, never a face)")
        self._vlm_draw.setChecked(bool(self._store.get("vlm_see_drawings")))
        self._vlm_draw.toggled.connect(self._toggle_see_drawings)
        lay.addWidget(self._vlm_draw)

        test = QPushButton("🔌 Test cloud helper")
        test.setObjectName("ghost")
        test.clicked.connect(self._test_vlm)
        lay.addWidget(test)
        self._vlm_status = QLabel("")
        self._vlm_status.setObjectName("hint")
        self._vlm_status.setWordWrap(True)
        lay.addWidget(self._vlm_status)

    def _toggle_vlm(self, checked: bool) -> None:
        if checked and not self._store.get("vlm_consent"):
            if not ask_consent(self._store.get("vlm_provider"),
                               bool(self._store.get("vlm_see_drawings")), self):
                self._vlm_on.setChecked(False)     # declined -> stays off
                return
            self._store.set("vlm_consent", True)
        self._store.set("vlm_enabled", checked)

    def _toggle_see_drawings(self, checked: bool) -> None:
        if checked and not self._store.get("vlm_consent"):
            if not ask_consent(self._store.get("vlm_provider"), True, self):
                self._vlm_draw.setChecked(False)
                return
            self._store.set("vlm_consent", True)
        self._store.set("vlm_see_drawings", checked)

    def _test_vlm(self) -> None:
        self._store.set("vlm_api_key", self._vlm_key.text().strip())
        self._store.set("vlm_model", self._vlm_model.text().strip())
        self._vlm_status.setText("⏳ Asking the cloud helper to say hi…")
        self._vlm_test = VlmChatWorker(
            self._store.get("vlm_api_key"), self._store.get("vlm_model"),
            [{"role": "user", "content": "Say hi in three words."}])
        self._vlm_test.replied.connect(
            lambda t: self._vlm_status.setText(f"✅ Connected! Pip said: “{t}”"))
        self._vlm_test.failed.connect(
            lambda _kid, diag: self._vlm_status.setText(f"❌ {diag}"))
        self._vlm_test.start()

    # ---- realistic talking avatar ----------------------------------------
    def _build_avatar_section(self, lay: QVBoxLayout) -> None:
        lay.addWidget(self._h3("Realistic talking avatar — runs on this device"))
        try:
            from .live_avatar import available as _avail
            ok, msg = _avail()
        except Exception as exc:                    # pragma: no cover
            ok, msg = False, str(exc)
        self._avatar_on = QCheckBox("Make the family photo talk realistically "
                                    "(lip-synced to Pip's voice)")
        self._avatar_on.setChecked(bool(self._store.get("avatar_realistic")))
        self._avatar_on.toggled.connect(
            lambda v: self._store.set("avatar_realistic", v))
        lay.addWidget(self._avatar_on)
        status = QLabel(("✅ Ready — the photo never leaves this device."
                         if ok else "ℹ️ One-time setup needed: " + msg))
        status.setObjectName("hint")
        status.setWordWrap(True)
        lay.addWidget(status)

    def _voice_changed(self) -> None:
        self._store.set("voice_name", self._voice.currentData() or "")
        self._speaker.apply_settings()

    def _rate_changed(self, v: int) -> None:
        self._store.set("rate", v / 100.0)
        self._speaker.apply_settings()

    def _pitch_changed(self, v: int) -> None:
        self._store.set("pitch", v / 100.0)
        self._speaker.apply_settings()

    def _vol_changed(self, v: int) -> None:
        self._store.set("volume", v / 100.0)
        self._speaker.apply_settings()

    def _add_face(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a family photo", "", "Images (*.png *.jpg *.jpeg *.bmp *.gif)")
        if not path:
            return
        name, ok = QInputDialog.getText(self, "Who is this?", "Name (e.g. Mama, Dada, Sister):")
        if not ok:
            return
        self._store.add_face(path, name.strip() or "Friend")
        self._render_faces()

    def _render_faces(self) -> None:
        while self._faces_lay.count():
            item = self._faces_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        faces = self._store.list_faces()
        if not faces:
            hint = QLabel("No faces yet — add Mama, Dada, a pet… Pip greets them in "
                          "talks & stories!")
            hint.setWordWrap(True)
            hint.setObjectName("hint")
            self._faces_lay.addWidget(hint)
            return
        for f in faces:
            row = QFrame()
            row.setObjectName("facerow")
            h = QHBoxLayout(row)
            pic = QLabel()
            pic.setPixmap(_round_pixmap(f["path"], 48))
            name = QLabel(f["name"])
            rm = QPushButton("Remove")
            rm.setObjectName("ghost")
            rm.clicked.connect(lambda _=False, p=f["path"]: self._remove(p))
            h.addWidget(pic)
            h.addWidget(name, 1)
            h.addWidget(rm)
            self._faces_lay.addWidget(row)

    def _remove(self, path: str) -> None:
        self._store.remove_face(path)
        self._render_faces()


_STYLE = """
QDialog { background:#fffdf6; }
#h2 { font-family:'Comic Sans MS'; font-size:20px; font-weight:bold; color:#b5577f; }
#h3 { font-family:'Comic Sans MS'; font-size:13px; font-weight:bold; color:#8a7c5e;
      margin-top:8px; }
#hint { color:#9a8a66; font-size:12px; }
QCheckBox { font-family:'Segoe UI'; font-size:13px; }
QPushButton#ghost { background:white; border:1px solid #e3d8bd; border-radius:12px;
    padding:7px 12px; font-family:'Comic Sans MS'; font-size:13px; color:#2b2440; }
QPushButton#seg { background:#f0e7d2; border:none; border-radius:12px; padding:7px 12px;
    font-family:'Comic Sans MS'; font-size:13px; color:#9a8a66; }
QPushButton#seg:checked { background:#3aa0ff; color:white; }
QPushButton#done { background:#3ec46d; color:white; border:none; border-radius:14px;
    padding:10px 18px; font-family:'Comic Sans MS'; font-size:15px; }
#facerow { background:white; border-radius:12px; }
"""
