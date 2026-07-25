"""Camera + MediaPipe vision (Tasks API — works on Python 3.9-3.13).

One QThread worker owns the webcam and runs the robust **VIDEO**-mode Tasks
models (monotonic-ms timestamps give MediaPipe temporal tracking, far steadier
than per-frame IMAGE mode):

* ``GestureRecognizer`` — returns the 21-point hand landmarks *and* a named
  gesture (``Open_Palm``/``Thumb_Up``/``Victory``/``Pointing_Up``/...). It fully
  replaces the old ``HandLandmarker``: air-draw, finger-count and gesture
  commands all run off this single model.
* ``FaceLandmarker`` — only when ``face_on`` is set; emits a smoothed, normalised
  head offset that makes Pip's eyes follow the child ("Pip sees me").

The capture cores follow the head/gesture tracker design from the global webcam
skill (QThread never threading.Thread; selfie flip; monotonic ms timestamp).
Everything is optional and isolated: a missing dependency, model, or camera only
disables this feature, never crashes the game.
"""
from __future__ import annotations

import math
import os
import urllib.request

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

from . import config

_MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_models")
_GESTURE_MODEL = os.path.join(_MODEL_DIR, "gesture_recognizer.task")
_FACE_MODEL = os.path.join(_MODEL_DIR, "face_landmarker.task")

# 21-point hand skeleton, drawn manually (Tasks API has no drawing_utils).
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # index
    (5, 9), (9, 10), (10, 11), (11, 12),     # middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # ring
    (13, 17), (17, 18), (18, 19), (19, 20),  # pinky
    (0, 17),                                 # palm base
)

# Stable FaceLandmarker indices (468-mesh): outer eye corners + nose tip.
_L_EYE, _R_EYE, _NOSE = 33, 263, 1


def dependencies_available() -> tuple[bool, str]:
    """Return (ok, message) for whether camera deps (Tasks API) can load."""
    try:
        import cv2  # noqa: F401
        from mediapipe import Image  # noqa: F401
        from mediapipe.tasks.python import vision  # noqa: F401
        if not hasattr(vision, "GestureRecognizer"):
            return False, "This mediapipe build has no GestureRecognizer."
        return True, "ready"
    except Exception as exc:  # pragma: no cover - environment dependent
        return False, f"Camera needs opencv-python + mediapipe ({exc})"


def ensure_model(path: str, url: str) -> str:
    """Return *path*, downloading (once) from *url* if it isn't bundled/cached."""
    os.makedirs(_MODEL_DIR, exist_ok=True)
    if not os.path.exists(path) or os.path.getsize(path) < 1024:
        urllib.request.urlretrieve(url, path)
    return path


class HandWorker(QThread):
    """Webcam → GestureRecognizer (+ optional FaceLandmarker); emits frame, hand,
    gesture and head signals. ``face_on`` is live-tunable from the UI thread."""

    frameReady = pyqtSignal(QImage)
    handResult = pyqtSignal(object)        # list of {"lm":[(x,y)*21],"gesture":str,"label":str} ([] if none)
    gestureName = pyqtSignal(str)          # "Open_Palm"/"Thumb_Up"/... or "None"
    headMoved = pyqtSignal(float, float, float)   # smoothed nx, ny, nz (face)
    statusChanged = pyqtSignal(str)

    def __init__(self, camera_index: int = 0) -> None:
        super().__init__()
        self._camera_index = camera_index
        self._running = True
        self.last_error = ""
        self.face_on = False               # live toggle: run the face model too
        # Face EMA smoothing state (lower alpha = smoother; good for gaze).
        self._face_alpha = 0.35
        self._ref_iod: float | None = None
        self._sx = self._sy = self._sz = 0.0

    def stop(self) -> None:
        """Ask the capture loop to finish; call wait() afterwards."""
        self._running = False

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        try:
            import cv2
            import mediapipe as mp
            from mediapipe.tasks.python.core.base_options import BaseOptions
            from mediapipe.tasks.python.vision import (
                GestureRecognizer, GestureRecognizerOptions,
                FaceLandmarker, FaceLandmarkerOptions, RunningMode)
        except Exception as exc:
            self.last_error = str(exc)
            self.statusChanged.emit(f"Camera unavailable: {exc}")
            return

        try:
            ensure_model(_GESTURE_MODEL, config.GESTURE_MODEL_URL)
        except Exception as exc:
            self.last_error = str(exc)
            self.statusChanged.emit("Could not get the hand model (needs internet once).")
            return

        cap = cv2.VideoCapture(self._camera_index, getattr(cv2, "CAP_DSHOW", 0))
        if not cap or not cap.isOpened():
            self.last_error = "No camera found"
            self.statusChanged.emit("No camera found 😴")
            return
        # Some Windows webcams/DSHOW drivers raise "Unknown C++ exception" from
        # cap.set(); the requested resolution is only a hint, so never let it crash
        # the worker — fall back to whatever the camera's default frame size is.
        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        except Exception as exc:
            self.last_error = f"frame-size hint ignored: {exc}"

        recognizer = GestureRecognizer.create_from_options(
            GestureRecognizerOptions(
                base_options=BaseOptions(model_asset_path=_GESTURE_MODEL),
                running_mode=RunningMode.VIDEO, num_hands=2))
        face_lm = None        # lazily created the first frame face_on is True
        from mediapipe import Image, ImageFormat

        self.statusChanged.emit("ready")
        frame_i = 0
        try:
            while self._running:
                ok, frame = cap.read()
                if not ok:
                    QThread.msleep(20)
                    continue
                frame = cv2.flip(frame, 1)                  # selfie view
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                ts = frame_i * 33                           # monotonic ms
                frame_i += 1
                mp_image = Image(image_format=ImageFormat.SRGB, data=rgb)

                # --- hands + gesture (always) ---
                try:
                    result = recognizer.recognize_for_video(mp_image, ts)
                except Exception:
                    result = None
                hands = self._read_hands(result)            # up to 2 hands
                for hand in hands:
                    self._draw_skeleton(cv2, rgb, hand["lm"])
                self.handResult.emit(hands)                 # list of hand dicts ([] if none)
                # primary gesture = first recognised one (gesture commands use one hand)
                primary = next((h["gesture"] for h in hands if h["gesture"] != "None"), "None")
                self.gestureName.emit(primary)

                # --- face / gaze (only while enabled) ---
                if self.face_on:
                    if face_lm is None:
                        face_lm = self._make_face(
                            FaceLandmarker, FaceLandmarkerOptions,
                            BaseOptions, RunningMode)
                    if face_lm is not None:
                        try:
                            fres = face_lm.detect_for_video(mp_image, ts)
                        except Exception:
                            fres = None
                        self._read_face(fres, rgb.shape[1], rgb.shape[0])

                h, w = rgb.shape[:2]                         # dims from the frame
                img = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
                self.frameReady.emit(img)
                QThread.msleep(24)                          # ~30 fps ceiling
        finally:
            cap.release()
            recognizer.close()
            if face_lm is not None:
                face_lm.close()

    # ---- hand / gesture ---------------------------------------------------
    @staticmethod
    def _read_hands(result) -> list[dict]:
        """Pull every hand out of a VIDEO result as
        ``{"lm": [(x, y) * 21], "gesture": str, "label": "Left"/"Right"/...}``.

        ``label`` (MediaPipe handedness) gives each hand a *stable* identity the
        UI keys its pen-tracks on, so two hands never swap and bridge a stroke.
        Labels are made unique within a frame if MediaPipe repeats one.
        """
        if result is None or not getattr(result, "hand_landmarks", None):
            return []
        gestures = getattr(result, "gestures", None) or []
        handed = getattr(result, "handedness", None) or []
        out: list[dict] = []
        used: set[str] = set()
        for i, hand in enumerate(result.hand_landmarks):
            lm = [(p.x, p.y) for p in hand]
            gesture = "None"
            try:
                if i < len(gestures) and gestures[i]:
                    gesture = gestures[i][0].category_name or "None"
            except Exception:
                pass
            label = f"Hand{i}"
            try:
                if i < len(handed) and handed[i]:
                    label = handed[i][0].category_name or label
            except Exception:
                pass
            while label in used:                 # guarantee a unique key per frame
                label += "*"
            used.add(label)
            out.append({"lm": lm, "gesture": gesture, "label": label})
        return out

    @staticmethod
    def _draw_skeleton(cv2, rgb, landmarks: list[tuple[float, float]]) -> None:
        """Draw the hand skeleton onto the RGB frame for the preview."""
        h, w = rgb.shape[:2]
        pts = [(int(x * w), int(y * h)) for x, y in landmarks]
        for a, b in HAND_CONNECTIONS:
            cv2.line(rgb, pts[a], pts[b], (255, 255, 255), 2)
        for x, y in pts:
            cv2.circle(rgb, (x, y), 4, (255, 123, 191), -1)

    # ---- face / gaze ------------------------------------------------------
    def _make_face(self, FaceLandmarker, FaceLandmarkerOptions,
                   BaseOptions, RunningMode):
        """Lazily build the FaceLandmarker (download model on first need)."""
        try:
            ensure_model(_FACE_MODEL, config.FACE_MODEL_URL)
            return FaceLandmarker.create_from_options(FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=_FACE_MODEL),
                running_mode=RunningMode.VIDEO, num_faces=1))
        except Exception as exc:
            self.last_error = str(exc)
            self.statusChanged.emit("Pip can't see faces yet (model missing).")
            self.face_on = False
            return None

    def _read_face(self, res, w: int, h: int) -> None:
        """Smooth the head offset and emit it (nx, ny in ~[-1, 1]; nz near/far)."""
        if res is None or not res.face_landmarks:
            return
        lms = res.face_landmarks[0]
        le, re_, nose = lms[_L_EYE], lms[_R_EYE], lms[_NOSE]
        cx = (le.x + re_.x) * 0.5
        cy = (le.y + re_.y + nose.y) / 3.0
        iod = math.hypot((re_.x - le.x) * w, (re_.y - le.y) * h)
        if self._ref_iod is None and iod > 1.0:
            self._ref_iod = iod                              # auto-calibrate
        nx = (cx - 0.5) * 2.0
        ny = (cy - 0.5) * 2.0
        nz = ((iod / self._ref_iod) - 1.0) if self._ref_iod else 0.0
        a = self._face_alpha
        self._sx = a * nx + (1 - a) * self._sx
        self._sy = a * ny + (1 - a) * self._sy
        self._sz = a * nz + (1 - a) * self._sz
        self.headMoved.emit(self._sx, self._sy, self._sz)
