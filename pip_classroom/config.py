"""Shared constants for Pip's Magic Classroom (UKG learning game)."""
from __future__ import annotations

# Logical board size (the drawing surface is kept at a fixed resolution and
# scaled to the widget so resizing never clears the child's work).
CANVAS_W: int = 1024
CANVAS_H: int = 680
REGION_PAD: int = 70

# Fonts chosen to ALWAYS exist on Windows (QFont falls back silently otherwise).
FONT_FAMILY: str = "Comic Sans MS"   # rounded + kid-friendly, ships with Windows
UI_FONT: str = "Segoe UI"

# MediaPipe Tasks models. Both ship bundled in `_models/`; these URLs are only a
# fallback so a fresh checkout can re-fetch them on first camera use. The Tasks
# API keeps the camera working on Python 3.13, where legacy `mediapipe.solutions`
# is not built.
#
# GestureRecognizer returns BOTH the 21-point hand landmarks AND a named gesture
# (Open_Palm, Thumb_Up, Victory, Pointing_Up, ...), so it fully replaces the old
# hand_landmarker model: air-draw, finger-count and gesture commands all run off
# this one model. FaceLandmarker drives Pip's gaze ("Pip sees me").
GESTURE_MODEL_URL: str = (
    "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
    "gesture_recognizer/float16/latest/gesture_recognizer.task"
)
FACE_MODEL_URL: str = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/latest/face_landmarker.task"
)

# Crayon palette: (display name, hex).
COLORS: list[tuple[str, str]] = [
    ("Red", "#ff5a5a"), ("Orange", "#ff9f43"), ("Yellow", "#ffcf33"),
    ("Green", "#3ec46d"), ("Blue", "#3aa0ff"), ("Purple", "#a06bff"),
    ("Pink", "#ff7bc6"), ("Brown", "#9c6b43"), ("Black", "#2b2440"),
]
DEFAULT_COLOR: str = "#3aa0ff"

# "X is for ___" facts read aloud after a single letter.
FACTS: dict[str, str] = {
    "A": "Apple", "B": "Ball", "C": "Cat", "D": "Dog", "E": "Elephant",
    "F": "Fish", "G": "Goat", "H": "Hat", "I": "Igloo", "J": "Jug",
    "K": "Kite", "L": "Lion", "M": "Monkey", "N": "Nest", "O": "Orange",
    "P": "Parrot", "Q": "Queen", "R": "Rabbit", "S": "Sun", "T": "Tiger",
    "U": "Umbrella", "V": "Van", "W": "Watch", "X": "Xylophone",
    "Y": "Yak", "Z": "Zebra",
}

# Spoken number words -> digits (for voice commands).
NUMWORDS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

# Shapes offered as buttons / voice targets: (label, key).
SHAPES: list[tuple[str, str]] = [
    ("⚪ Circle", "circle"), ("\U0001f7e6 Square", "square"),
    ("\U0001f53a Triangle", "triangle"), ("⭐ Star", "star"),
    ("❤️ Heart", "heart"),
]

# ----- Interactive "talk" upgrade (gentle, no-fail prompting) ----------------
# Emoji picture for each letter's "X is for ___" word (used in talk prompts).
LETTER_EMOJI: dict[str, str] = {
    "A": "🍎", "B": "⚽", "C": "🐱", "D": "🐶", "E": "🐘", "F": "🐟", "G": "🐐",
    "H": "🎩", "I": "🧊", "J": "🫙", "K": "🪁", "L": "🦁", "M": "🐵", "N": "🪺",
    "O": "🍊", "P": "🦜", "Q": "👑", "R": "🐰", "S": "☀️", "T": "🐯", "U": "☂️",
    "V": "🚐", "W": "⌚", "X": "🎼", "Y": "🐃", "Z": "🦓",
}
SHAPE_EMOJI: dict[str, str] = {
    "circle": "⚪", "square": "🟦", "triangle": "🔺", "star": "⭐", "heart": "❤️",
}
# Warm, no-fail praise lines (every attempt is a win — errorless learning).
PRAISE: list[str] = [
    "Yes! You did it! 🌟", "Wonderful! 💛", "Hooray! Great talking!",
    "Amazing job! 🎉", "Yay! I heard you! ✨", "Brilliant! High five! ✋",
]

# Prompt frequency -> (min, max) milliseconds between auto-prompts. "off" = manual only.
PROMPT_FREQ_MS: dict[str, tuple[int, int]] = {
    "gentle": (70_000, 105_000), "medium": (38_000, 58_000), "lots": (16_000, 28_000),
}

# Story scripts: each page is animated on a simple scene and narrated aloud.
# {hero} is replaced by the first family face's name (or "a little friend").
# A page may carry a gentle no-fail "talk" prompt:
#   (say, question, kind, value, options)  where kind in {color, number, shape_emoji}.
STORIES: list[dict] = [
    {"id": "park", "title": "A Day at the Park", "emoji": "🌳", "color": "#3ec46d",
     "pages": [
        {"text": "One sunny morning, {hero} went to the park. ☀️", "sky": "#bfe8ff",
         "actor": "🧒", "prop": "🌳"},
        {"text": "{hero} saw a big red ball! Can you say RED?", "sky": "#bfe8ff",
         "actor": "🧒", "prop": "🔴",
         "talk": ("red", "What colour is the ball? Can you say RED?", "color", "red",
                  ["red", "blue", "green"])},
        {"text": "{hero} kicked the ball. Wheee! ⚽", "sky": "#aee3ff",
         "actor": "🧒", "prop": "⚽"},
        {"text": "A friendly dog came to play. Woof woof! 🐶", "sky": "#aee3ff",
         "actor": "🧒", "prop": "🐶"},
        {"text": "What a happy day! Time to wave bye-bye. 👋", "sky": "#ffd9a8",
         "actor": "🧒", "prop": "🌅"},
     ]},
    {"id": "count", "title": "Counting Stars", "emoji": "⭐", "color": "#a06bff",
     "pages": [
        {"text": "When night came, {hero} looked up at the sky. 🌙", "sky": "#2a2f6b",
         "actor": "🧒", "prop": "🌙"},
        {"text": "One little star said hello. Can you say ONE?", "sky": "#1f2456",
         "actor": "🧒", "prop": "⭐",
         "talk": ("one", "How many stars? Can you say ONE?", "number", "1", ["1", "2", "3"])},
        {"text": "Then two more twinkled. One, two, three! ✨", "sky": "#1f2456",
         "actor": "🧒", "prop": "✨",
         "talk": ("three", "Now how many? Can you say THREE?", "number", "3", ["3", "2", "5"])},
        {"text": "{hero} made a happy wish. 💫", "sky": "#161a40", "actor": "🧒", "prop": "💫"},
        {"text": "Goodnight, little stars. Goodnight! 😴", "sky": "#0f1230", "actor": "🧒", "prop": ""},
     ]},
    {"id": "farm", "title": "The Happy Farm", "emoji": "🐄", "color": "#ff9f43",
     "pages": [
        {"text": "{hero} visited a farm. So many animals! 🚜", "sky": "#cdeeff",
         "actor": "🧒", "prop": "🚜"},
        {"text": "The cow says MOO. Can you say MOO?", "sky": "#cdeeff",
         "actor": "🐄", "prop": "🌾",
         "talk": ("moo", "What does the cow say? Can you say MOO?", "shape_emoji", "🐄",
                  ["moo", "baa", "oink"])},
        {"text": "The sheep says BAA. 🐑", "sky": "#cdeeff", "actor": "🐑", "prop": "🌾"},
        {"text": "The duck says QUACK! 🦆", "sky": "#bfe8ff", "actor": "🦆", "prop": "💧"},
        {"text": "{hero} hugged all the animals. The end! 💛", "sky": "#ffe6bf",
         "actor": "🧒", "prop": "🐾"},
     ]},
]
