"""Read-aloud teacher voice for Pip — settings-driven, female-leaning.

Prefers native Qt text-to-speech (event-loop driven, no threading/COM issues).
Falls back to pyttsx3 *initialised inside its own thread* only if Qt TTS is
unavailable, since pyttsx3's SAPI engine is COM apartment-threaded.

The voice (which one, speed, pitch, volume, mute) follows the grown-up
settings, and `say_async` lets stories wait for narration to finish.
"""
from __future__ import annotations

import queue
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal


class _Pyttsx3Worker(QThread):
    """Fallback speaker; the engine is created inside run() to keep COM happy."""

    def __init__(self) -> None:
        super().__init__()
        self._q: "queue.Queue[str | None]" = queue.Queue()
        self._running = True

    def say(self, text: str) -> None:
        self._q.put(text)

    def stop(self) -> None:
        self._running = False
        self._q.put(None)

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 150)
        except Exception:
            return
        while self._running:
            text = self._q.get()
            if text is None:
                break
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception:
                pass


def _female_score(name: str, gender) -> int:
    """Rank a voice so the warmest 'teacher' female voices sort first."""
    n = name.lower()
    score = 0
    try:
        from PyQt6.QtTextToSpeech import QVoice
        if gender == QVoice.Gender.Female:
            score += 4
        elif gender == QVoice.Gender.Male:
            score -= 3
    except Exception:
        pass
    if any(k in n for k in ("zira", "hazel", "susan", "aria", "jenny", "sonia",
                            "libby", "female", "samantha", "joanna", "emma")):
        score += 3
    if any(k in n for k in ("david", "mark", "george", "guy", "fred", "male")):
        score -= 3
    return score


class Speaker(QObject):
    """Speaks short phrases with a cheerful, child-friendly teacher voice."""

    # True while a phrase is being spoken, False when it finishes. Drives the
    # talking helper's lip-sync. Works across every backend (Qt SAPI, other Qt
    # engines, pyttsx3 fallback) because it is also armed/disarmed by a timer,
    # not only the Qt 'Speaking'/'Ready' state (the fallback emits no states).
    speaking = pyqtSignal(bool)

    def __init__(self, settings, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._qt = None
        self._fallback: _Pyttsx3Worker | None = None
        self._done_cb: Optional[Callable[[], None]] = None
        self._engine = ""
        self._talk_timer = QTimer(self)        # safety net: stop the mouth even
        self._talk_timer.setSingleShot(True)   # when no 'Ready' state ever arrives
        self._talk_timer.timeout.connect(lambda: self.speaking.emit(False))
        try:
            from PyQt6.QtTextToSpeech import QTextToSpeech
            # Prefer the Windows SAPI engine: it plays straight through SAPI, so it
            # avoids the QtMultimedia QAudioSink path that logs "QIODevice is not
            # readable" and can stay silent. Fall back to the platform default.
            engines = list(QTextToSpeech.availableEngines())
            if "sapi" in engines:
                self._qt = QTextToSpeech("sapi", self)
            else:
                self._qt = QTextToSpeech(self)
            self._engine = self._qt.engine()
            self._qt.stateChanged.connect(self._on_state)
            self.apply_settings()
        except Exception:
            self._qt = None
            self._fallback = _Pyttsx3Worker()
            self._fallback.start()

    # ---- voices -----------------------------------------------------------
    def voices(self) -> list:
        """Return available voices (QVoice), female/teacher voices first."""
        if self._qt is None:
            return []
        try:
            vs = list(self._qt.availableVoices())
            vs.sort(key=lambda v: _female_score(v.name(), v.gender()), reverse=True)
            return vs
        except Exception:
            return []

    def apply_settings(self) -> None:
        """Re-read the grown-up settings and apply them to the live voice."""
        if self._qt is None:
            return
        try:
            self._qt.setVolume(float(self._settings.get("volume")))
            # The Qt SAPI engine has a bug where any setPitch() call silences
            # speech entirely (no Speaking state). Skip pitch on SAPI; other
            # engines honour it normally.
            if self._engine != "sapi":
                self._qt.setPitch(float(self._settings.get("pitch")))
            self._qt.setRate(float(self._settings.get("rate")))
            vs = self.voices()
            want = self._settings.get("voice_name")
            chosen = next((v for v in vs if v.name() == want), None) or (vs[0] if vs else None)
            if chosen is not None:
                self._qt.setVoice(chosen)
        except Exception:
            pass

    # ---- speaking ---------------------------------------------------------
    def say(self, text: str) -> None:
        """Speak *text*, cancelling anything currently being said."""
        self._done_cb = None
        self._speak(text)

    def say_async(self, text: str, on_done: Callable[[], None]) -> None:
        """Speak *text* and call *on_done* once narration finishes.

        Uses the TTS 'Ready' state when available, but always arms a safety
        timer so a missing/silent voice backend can never stall a story.
        """
        self._done_cb = on_done
        approx = min(6000, 600 + len(text) * 55)
        if self._qt is None or self._settings.get("mute"):
            QTimer.singleShot(min(2600, 350 + len(text) * 45), self._fire_done)
            if self._qt is not None:
                self._speak(text)
            return
        self._speak(text)
        QTimer.singleShot(approx, self._fire_done)   # safety net if no Ready event

    def _speak(self, text: str) -> None:
        if self._settings.get("mute"):
            return
        spoke = False
        if self._qt is not None:
            try:
                self._qt.stop()
                self._qt.say(text)
                spoke = True
            except Exception:
                pass
        if not spoke and self._fallback is not None:
            self._fallback.say(text)
            spoke = True
        if spoke:                                  # start the mouth moving
            self.speaking.emit(True)
            self._talk_timer.start(min(6000, 600 + len(text) * 55))

    def _on_state(self, state) -> None:
        try:
            from PyQt6.QtTextToSpeech import QTextToSpeech
            if state == QTextToSpeech.State.Speaking:
                self.speaking.emit(True)
            elif state == QTextToSpeech.State.Ready:
                self._talk_timer.stop()
                self.speaking.emit(False)        # mouth closes the moment speech ends
                self._fire_done()
        except Exception:
            pass

    def _fire_done(self) -> None:
        cb, self._done_cb = self._done_cb, None
        if cb is not None:
            cb()

    def stop(self) -> None:
        """Stop any current narration without firing the done callback."""
        self._done_cb = None
        self._talk_timer.stop()
        self.speaking.emit(False)
        if self._qt is not None:
            try:
                self._qt.stop()
            except Exception:
                pass

    def shutdown(self) -> None:
        """Stop the fallback thread cleanly on exit."""
        if self._fallback is not None:
            self._fallback.stop()
            self._fallback.wait(1500)
