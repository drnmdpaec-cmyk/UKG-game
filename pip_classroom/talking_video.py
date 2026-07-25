"""Make a talking-photo video from a family face + a spoken line, using the
isolated SadTalker install under ``tools/sadtalker`` (its own venv — never shares
the app's interpreter, so the app's numpy 2.x / mediapipe / camera stay intact).

Pipeline (all on a QThread, off the UI):
  1. synth the line to a wav with pyttsx3 (Windows SAPI),
  2. call the SadTalker venv's inference.py as a subprocess (CPU),
  3. hand back the resulting .mp4 for the dialog to play.

Everything is optional and isolated: if the venv or checkpoints are missing, the
feature simply reports it isn't set up — the rest of the app is unaffected.
"""
from __future__ import annotations

import glob
import os
import subprocess
import tempfile
import time

from PyQt6.QtCore import QThread, pyqtSignal

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_APP_DIR = os.path.dirname(_PKG_DIR)
SADTALKER_DIR = os.path.join(_APP_DIR, "tools", "sadtalker", "SadTalker")
_VENV_PY = os.path.join(_APP_DIR, "tools", "sadtalker", "venv", "Scripts", "python.exe")
_CKPT_DIR = os.path.join(SADTALKER_DIR, "checkpoints")
_FFMPEG_DIR = os.path.join(_APP_DIR, "tools", "sadtalker", "bin")   # bundled ffmpeg.exe


def _env_with_ffmpeg() -> dict:
    """Subprocess env with our bundled ffmpeg on PATH (SadTalker calls bare 'ffmpeg')."""
    env = dict(os.environ)
    env["PATH"] = _FFMPEG_DIR + os.pathsep + env.get("PATH", "")
    return env


def available() -> tuple[bool, str]:
    """Return (ok, message): is the SadTalker venv + checkpoints set up?"""
    if not os.path.isfile(_VENV_PY):
        return False, "Talking-video helper isn't installed yet (no venv)."
    if not os.path.isdir(_CKPT_DIR) or not glob.glob(os.path.join(_CKPT_DIR, "*.safetensors")):
        return False, "Talking-video models aren't downloaded yet."
    return True, "ready"


def _tts_to_wav(text: str, wav_path: str, voice_hint: str = "") -> bool:
    """Render *text* to a wav via pyttsx3 (SAPI). Runs inside the worker thread."""
    try:
        import pyttsx3
        eng = pyttsx3.init()
        eng.setProperty("rate", 178)        # a touch brisk -> shorter wav -> faster render
        if voice_hint:
            for v in eng.getProperty("voices"):
                if voice_hint.lower() in (v.name or "").lower():
                    eng.setProperty("voice", v.id)
                    break
        eng.save_to_file(text, wav_path)
        eng.runAndWait()
        return os.path.isfile(wav_path) and os.path.getsize(wav_path) > 1024
    except Exception:
        return False


class TalkingVideoWorker(QThread):
    """Synthesises speech, runs SadTalker on CPU, emits the finished mp4 path."""

    progress = pyqtSignal(str)
    finished_ok = pyqtSignal(str)      # path to the generated .mp4
    failed = pyqtSignal(str)

    def __init__(self, image_path: str, text: str, enhance: bool = False,
                 voice_hint: str = "") -> None:
        super().__init__()
        self._image = image_path
        self._text = text
        self._enhance = enhance
        self._voice_hint = voice_hint
        self._proc: subprocess.Popen | None = None

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        work = tempfile.mkdtemp(prefix="pip_talkvid_")
        wav = os.path.join(work, "line.wav")
        out_dir = os.path.join(work, "out")
        os.makedirs(out_dir, exist_ok=True)

        self.progress.emit("Recording the voice…")
        if not _tts_to_wav(self._text, wav, self._voice_hint):
            self.failed.emit("Couldn't make the voice (pyttsx3/SAPI). Is it installed?")
            return

        cmd = [_VENV_PY, "inference.py",
               "--source_image", self._image,
               "--driven_audio", wav,
               "--result_dir", out_dir,
               "--cpu", "--still", "--preprocess", "full", "--size", "256"]
        if self._enhance:
            cmd += ["--enhancer", "gfpgan"]

        self.progress.emit("Making the talking video… (this takes a few minutes on CPU)")
        try:
            self._proc = subprocess.Popen(
                cmd, cwd=SADTALKER_DIR, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, bufsize=1,
                env=_env_with_ffmpeg(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as exc:
            self.failed.emit(f"Couldn't start the video helper: {exc}")
            return

        for line in self._proc.stdout:                     # stream friendly stages
            line = line.strip()
            if "3DMM" in line:
                self.progress.emit("Reading the face…")
            elif "Face Renderer" in line or "face_enhancer" in line.lower():
                self.progress.emit("Painting each frame…")
            elif "generated video" in line.lower():
                self.progress.emit("Almost done…")
        self._proc.wait()

        if self._proc.returncode != 0:
            self.failed.emit("The video helper had a problem (see console).")
            return
        mp4s = sorted(glob.glob(os.path.join(out_dir, "*.mp4")), key=os.path.getmtime)
        if not mp4s:
            self.failed.emit("No video was produced.")
            return
        self.finished_ok.emit(mp4s[-1])
