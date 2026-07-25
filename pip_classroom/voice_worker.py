"""Voice-command worker using SpeechRecognition (optional, fully isolated)."""
from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal


def dependencies_available() -> tuple[bool, str]:
    """Return (ok, message) for whether voice deps (recogniser + mic) can load."""
    try:
        import speech_recognition  # noqa: F401
        import pyaudio  # noqa: F401  (required for Microphone input)
        return True, "ready"
    except Exception as exc:  # pragma: no cover - environment dependent
        return False, f"Voice needs SpeechRecognition + PyAudio ({exc})"


class VoiceWorker(QThread):
    """Listens on the microphone and emits recognised phrases (lower-cased)."""

    commandHeard = pyqtSignal(str)
    statusChanged = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._running = True

    def stop(self) -> None:
        """Ask the listen loop to finish."""
        self._running = False

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        try:
            import speech_recognition as sr
        except Exception as exc:
            self.statusChanged.emit(f"no voice: {exc}")
            return

        recognizer = sr.Recognizer()
        try:
            mic = sr.Microphone()
        except Exception as exc:
            self.statusChanged.emit(f"no microphone: {exc}")
            return

        with mic as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.6)
        self.statusChanged.emit("listening")

        while self._running:
            try:
                with mic as source:
                    # short windows so the loop re-checks _running promptly on stop()
                    audio = recognizer.listen(source, timeout=2, phrase_time_limit=2)
            except Exception:
                continue   # timeout / no speech -> keep looping so stop() is responsive
            if not self._running:
                break
            try:
                text = recognizer.recognize_google(audio)
                if text:
                    self.commandHeard.emit(text.lower().strip())
            except Exception:
                pass       # could not understand / offline -> ignore quietly
