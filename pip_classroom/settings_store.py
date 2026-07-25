"""Persistent grown-up settings + on-device family faces.

Everything is stored under the OS per-user app-data folder, so family photos
never leave the device (mirrors the web version's "stays on this device only").
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from PyQt6.QtCore import QStandardPaths

DEFAULTS: dict = {
    "voice_name": "",      # empty -> auto-pick the warmest female voice
    "rate": -0.05,         # QTextToSpeech rate  (-1..1); slightly slow for kids
    "pitch": 0.25,         # QTextToSpeech pitch (-1..1)
    "volume": 1.0,         # 0..1
    "mute": False,
    "freq": "gentle",      # off | gentle | medium | lots
    "mic_assist": False,   # listen for ANY vocalisation during a prompt
    "calm": False,         # soft colours, no busy decorations
    "reduce": False,       # less animation
    "helper": "pip",       # active classroom helper: "pip" or a saved face path
    # ---- Ask Pip (local LLM chat) — OFF by default; parent enables it --------
    "llm_enabled": False,
    "llm_url": "http://localhost:11434/v1/chat/completions",   # Ollama, OpenAI-compatible
    "llm_model": "qwen2.5:7b",
    "llm_key": "",         # optional bearer token (Ollama needs none)
    # ---- Smarter teaching — cloud VLM (Fable 5) — OFF by default -------------
    # When enabled, Pip's chat brain is a cloud vision-language model instead of
    # the local Ollama one. The "anthropic" provider uses Claude Fable 5 via the
    # official SDK; "openai" reuses the OpenAI-compatible llm_* fields above.
    # It may look at what the CHILD DRAWS (never the family photo) only when the
    # parent turns on `vlm_see_drawings` AND has acknowledged `vlm_consent`.
    "vlm_enabled": False,
    "vlm_provider": "anthropic",          # "anthropic" (Fable 5) | "openai" (generic)
    "vlm_api_key": "",                     # cloud API key — parent supplies it
    "vlm_model": "claude-fable-5",         # Anthropic model id
    "vlm_see_drawings": False,             # may Pip look at the whiteboard drawing?
    "vlm_consent": False,                  # one-time parent consent acknowledged
    # ---- Realistic talking avatar (on-device Wav2Lip) — OFF by default -------
    # Lip-syncs the uploaded family photo to Pip's voice. Runs entirely on this
    # machine (isolated venv under tools/wav2lip); the photo NEVER leaves it.
    "avatar_realistic": False,
}


def _data_dir() -> Path:
    """Return (and create) the per-user folder for settings + faces."""
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation)
    root = Path(base or Path.home() / ".pip_classroom") / "PipClassroom"
    (root / "faces").mkdir(parents=True, exist_ok=True)
    return root


class SettingsStore:
    """Loads/saves settings JSON and manages the family-faces gallery on disk."""

    def __init__(self) -> None:
        self._dir = _data_dir()
        self._file = self._dir / "settings.json"
        self.data: dict = dict(DEFAULTS)
        self._load()

    # ---- generic settings -------------------------------------------------
    def _load(self) -> None:
        try:
            saved = json.loads(self._file.read_text("utf-8"))
            self.data.update({k: saved[k] for k in DEFAULTS if k in saved})
        except Exception:
            pass

    def save(self) -> None:
        """Write the current settings to disk (best-effort, never raises)."""
        try:
            self._file.write_text(json.dumps(self.data, indent=2), "utf-8")
        except Exception:
            pass

    def get(self, key: str):
        """Return a setting, falling back to its default."""
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        """Update a setting and persist immediately."""
        self.data[key] = value
        self.save()

    # ---- family faces -----------------------------------------------------
    @property
    def faces_dir(self) -> Path:
        """Folder holding copied family photos + their names.json sidecar."""
        return self._dir / "faces"

    def _names_file(self) -> Path:
        return self.faces_dir / "names.json"

    def list_faces(self) -> list[dict]:
        """Return [{name, path}] for every saved face, in insertion order."""
        try:
            names = json.loads(self._names_file().read_text("utf-8"))
        except Exception:
            names = {}
        faces: list[dict] = []
        for file in sorted(self.faces_dir.glob("face_*")):
            if file.name == "names.json":
                continue
            faces.append({"name": names.get(file.name, "Friend"), "path": str(file)})
        return faces

    def add_face(self, src_path: str, name: str) -> None:
        """Copy *src_path* into the on-device gallery under *name*."""
        src = Path(src_path)
        dest = self.faces_dir / f"face_{int(time.time()*1000)}{src.suffix.lower()}"
        try:
            shutil.copyfile(src, dest)
        except Exception:
            return
        names = {}
        try:
            names = json.loads(self._names_file().read_text("utf-8"))
        except Exception:
            pass
        names[dest.name] = name or "Friend"
        try:
            self._names_file().write_text(json.dumps(names), "utf-8")
        except Exception:
            pass

    def remove_face(self, path: str) -> None:
        """Delete a saved face file and its name entry."""
        file = Path(path)
        try:
            file.unlink(missing_ok=True)
        except Exception:
            pass
        try:
            names = json.loads(self._names_file().read_text("utf-8"))
            names.pop(file.name, None)
            self._names_file().write_text(json.dumps(names), "utf-8")
        except Exception:
            pass
