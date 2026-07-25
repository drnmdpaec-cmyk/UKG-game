"""Errorless 'any attempt counts' microphone listener for talk prompts.

Unlike the command worker, this does NOT care *what* the child says — speech
recognition is unreliable for young / minimally-verbal / atypical-speech
children. We only detect *that* the child vocalised: the recogniser's own
speech-onset detection (or any captured audio) is treated as success. This is
deliberately generous so a child's attempt is always rewarded.
"""
from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal


def dependencies_available() -> bool:
    """Return True if SpeechRecognition + PyAudio (Microphone) can be imported."""
    try:
        import speech_recognition  # noqa: F401
        import pyaudio  # noqa: F401
        return True
    except Exception:
        return False


class AttemptListener(QThread):
    """Listens for a short window; emits `heard` the moment any sound arrives."""

    heard = pyqtSignal()        # the child vocalised (any sound counts)

    def __init__(self, window_s: float = 8.0) -> None:
        super().__init__()
        self._running = True
        self._window = window_s

    def stop(self) -> None:
        """Ask the listen loop to finish promptly."""
        self._running = False

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        try:
            import speech_recognition as sr
        except Exception:
            return
        recognizer = sr.Recognizer()
        try:
            mic = sr.Microphone()
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
        except Exception:
            return

        elapsed = 0.0
        while self._running and elapsed < self._window:
            try:
                with mic as source:
                    # listen() returns as soon as speech is detected and ends;
                    # WaitTimeoutError if the window passes with silence.
                    recognizer.listen(source, timeout=1.5, phrase_time_limit=3)
            except Exception:
                elapsed += 1.5
                continue
            if self._running:
                self.heard.emit()   # got audio -> the child made a sound
            return


class TranscribeOnce(QThread):
    """Listen once and emit the recognised WORDS (for Ask-Pip chat input).

    Unlike AttemptListener, chat needs the actual transcript, so this uses
    Google's recogniser (needs internet). Emits ``heard(text)`` on success or
    ``failed(reason)`` on timeout / no speech / no understanding.
    """

    heard = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, window_s: float = 8.0) -> None:
        super().__init__()
        self._running = True
        self._window = window_s

    def stop(self) -> None:
        """Ask the listen to finish promptly."""
        self._running = False

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        try:
            import speech_recognition as sr
        except Exception:
            self.failed.emit("no-speech-lib")
            return
        recognizer = sr.Recognizer()
        try:
            mic = sr.Microphone()
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = recognizer.listen(source, timeout=self._window, phrase_time_limit=6)
        except Exception:
            self.failed.emit("no-speech")
            return
        if not self._running:
            return
        try:
            text = recognizer.recognize_google(audio)
        except Exception:
            self.failed.emit("not-understood")
            return
        self.heard.emit((text or "").strip())
