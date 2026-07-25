"""Realistic talking avatar from a family photo, using an isolated Wav2Lip install.

This is the "talks live" upgrade to the cartoon mouth-warp: it lip-syncs the
*actual uploaded photo* to Pip's voice. It runs **entirely on this device** —
the photo never leaves the machine — using its own venv under ``tools/wav2lip``
(never the app interpreter, so the app's numpy/mediapipe/camera stay intact).

Why Wav2Lip and not SadTalker for the live avatar: SadTalker's face renderer
uses 3D convolutions, which this machine's integrated GPU can't accelerate, so
it's ~5 min per second of speech (a keepsake renderer). Wav2Lip is 2D only, so
it runs meaningfully faster on the CPU here — realistic per-utterance clips with
a short delay, rather than truly instant. Keep spoken lines short.

Pipeline (all on a QThread, off the UI):
  1. synth the line to a wav with pyttsx3 (Windows SAPI),
  2. call the Wav2Lip venv's inference.py as a subprocess (CPU),
  3. hand back the resulting .mp4 for the dialog to play.

Everything is optional and isolated: if the venv or checkpoint is missing, the
feature simply reports it isn't set up — the rest of the app is unaffected.
See tools/wav2lip/README-SETUP.md for the one-time install.
"""
from __future__ import annotations

import os
import subprocess
import tempfile

from PyQt6.QtCore import QThread, pyqtSignal

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_APP_DIR = os.path.dirname(_PKG_DIR)
WAV2LIP_DIR = os.path.join(_APP_DIR, "tools", "wav2lip", "Wav2Lip")
_VENV_PY = os.path.join(_APP_DIR, "tools", "wav2lip", "venv", "Scripts", "python.exe")
_CKPT = os.path.join(WAV2LIP_DIR, "checkpoints", "wav2lip.pth")
# Wav2Lip shells out to a bare `ffmpeg`; reuse whichever bundled copy exists.
_FFMPEG_DIRS = [os.path.join(_APP_DIR, "tools", "wav2lip", "bin"),
                os.path.join(_APP_DIR, "tools", "sadtalker", "bin")]


def _env_with_ffmpeg() -> dict:
    """Subprocess env with a bundled ffmpeg on PATH (Wav2Lip calls bare 'ffmpeg')."""
    env = dict(os.environ)
    extra = os.pathsep.join(d for d in _FFMPEG_DIRS if os.path.isdir(d))
    if extra:
        env["PATH"] = extra + os.pathsep + env.get("PATH", "")
    return env


def available() -> tuple[bool, str]:
    """Return (ok, message): is the Wav2Lip venv + checkpoint set up?"""
    if not os.path.isfile(_VENV_PY):
        return False, ("Realistic-avatar helper isn't installed yet — see "
                       "tools/wav2lip/README-SETUP.md.")
    if not os.path.isfile(_CKPT):
        return False, "Realistic-avatar model (wav2lip.pth) isn't downloaded yet."
    return True, "ready"


def _tts_to_wav(text: str, wav_path: str, voice_hint: str = "") -> bool:
    """Render *text* to a wav via pyttsx3 (SAPI). Runs inside the worker thread."""
    try:
        import pyttsx3
        eng = pyttsx3.init()
        eng.setProperty("rate", 172)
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


class LiveAvatarWorker(QThread):
    """Synthesises speech, runs Wav2Lip on CPU, emits the finished mp4 path.

    Signal names match TalkingVideoWorker so dialogs can share the same shape.
    """

    progress = pyqtSignal(str)
    finished_ok = pyqtSignal(str)      # path to the generated .mp4
    failed = pyqtSignal(str)

    def __init__(self, image_path: str, text: str, voice_hint: str = "") -> None:
        super().__init__()
        self._image = image_path
        self._text = text
        self._voice_hint = voice_hint
        self._proc: subprocess.Popen | None = None

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        work = tempfile.mkdtemp(prefix="pip_liveavatar_")
        wav = os.path.join(work, "line.wav")
        out_mp4 = os.path.join(work, "result.mp4")

        self.progress.emit("Recording the voice…")
        if not _tts_to_wav(self._text, wav, self._voice_hint):
            self.failed.emit("Couldn't make the voice (pyttsx3/SAPI). Is it installed?")
            return

        cmd = [_VENV_PY, "inference.py",
               "--checkpoint_path", _CKPT,
               "--face", self._image,
               "--audio", wav,
               "--outfile", out_mp4,
               "--nosmooth"]           # steadier on a single still photo

        self.progress.emit("Making the talking avatar… (a short line takes a minute or two)")
        try:
            self._proc = subprocess.Popen(
                cmd, cwd=WAV2LIP_DIR, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, bufsize=1,
                env=_env_with_ffmpeg(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as exc:
            self.failed.emit(f"Couldn't start the avatar helper: {exc}")
            return

        for line in self._proc.stdout:                     # friendly stages
            low = line.lower()
            if "number of frames" in low or "reading video" in low:
                self.progress.emit("Reading the face…")
            elif "face detect" in low or "detecting" in low:
                self.progress.emit("Finding the mouth…")
            elif "wav2lip" in low or "%" in line:
                self.progress.emit("Syncing the lips…")
        self._proc.wait()

        if self._proc.returncode != 0:
            self.failed.emit("The avatar helper had a problem (see console).")
            return
        if not os.path.isfile(out_mp4):
            self.failed.emit("No video was produced.")
            return
        self.finished_ok.emit(out_mp4)
