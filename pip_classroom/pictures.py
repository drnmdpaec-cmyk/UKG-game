"""Teaching pictures for the flashcard (shared with the browser version).

Loads ``<project_root>/assets/manifest.json`` and turns the cartoon SVGs and
photographs it points at into ``QPixmap``\\s. Everything degrades gracefully:
missing assets, a missing manifest, or a PyQt build without QtSvg simply yields
no picture (the rest of the game is unaffected).
"""
from __future__ import annotations

import json
from math import ceil
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QPainter, QPixmap

try:  # QtSvg ships with PyQt6, but never assume — cartoon falls back to nothing.
    from PyQt6.QtSvg import QSvgRenderer
    _HAVE_SVG = True
except Exception:  # pragma: no cover
    _HAVE_SVG = False

_ASSETS = Path(__file__).resolve().parent.parent / "assets"

NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven",
                "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
                "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]

BIG: int = 84    # single object / shape pixmap size (px)
SMALL: int = 46  # one counting object when several are shown


def _load_manifest() -> dict | None:
    try:
        with open(_ASSETS / "manifest.json", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


_MANIFEST = _load_manifest()
_cache: dict[tuple[str, int], QPixmap | None] = {}


def available() -> bool:
    """True when the picture pack loaded and can supply images."""
    return _MANIFEST is not None


def _pixmap(rel: str | None, size: int) -> QPixmap | None:
    """Render one asset (svg or raster) to a ``size``×``size`` pixmap, cached."""
    if not rel:
        return None
    key = (rel, size)
    if key in _cache:
        return _cache[key]
    path = _ASSETS / rel
    pm: QPixmap | None = None
    if rel.lower().endswith(".svg") and _HAVE_SVG:
        renderer = QSvgRenderer(str(path))
        if renderer.isValid():
            pm = QPixmap(size, size)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            renderer.render(p, QRectF(0, 0, size, size))
            p.end()
    else:
        raw = QPixmap(str(path))
        if not raw.isNull():
            pm = raw.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
    _cache[key] = pm
    return pm


def _asset_rel(entry: dict, style: str) -> str | None:
    """Pick the photo or cartoon path for *entry* honouring *style*."""
    if style == "photo" and entry.get("photo"):
        return entry["photo"]
    return entry.get("cartoon")


def flash_for_text(chars: list[str], style: str) -> tuple[list[QPixmap], str] | None:
    """Pictures + caption for a written letter or number; None if nothing fits.

    A single letter -> one object picture ("A is for Apple").
    A number 0-20   -> that many counting objects ("12 — twelve!").
    Spelled words / numbers > 20 return None (no card).
    """
    if not _MANIFEST:
        return None
    if len(chars) == 1 and chars[0].isalpha():
        ch = chars[0].upper()
        entry = (_MANIFEST.get("letters") or {}).get(ch)
        if not entry:
            return None
        pm = _pixmap(_asset_rel(entry, style), BIG)
        return ([pm] if pm else [], f"{ch} is for {entry['word']}")
    if chars and all(c.isdigit() for c in chars):
        n = int("".join(chars))
        if 0 <= n <= 20:
            entry = _MANIFEST.get("count") or {}
            rel = _asset_rel(entry, style)
            pms = [pm for _ in range(n) if (pm := _pixmap(rel, SMALL))]
            word = NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)
            return (pms, f"{n} — {word}!")
    return None


def flash_for_shape(name: str, style: str) -> tuple[list[QPixmap], str] | None:
    """Picture + caption for a drawn shape; None if unavailable."""
    if not _MANIFEST:
        return None
    entry = (_MANIFEST.get("shapes") or {}).get(name)
    if not entry:
        return None
    pm = _pixmap(_asset_rel(entry, style), BIG)
    return ([pm] if pm else [], entry["word"])


def compose(pixmaps: list[QPixmap], max_per_row: int = 10, gap: int = 6) -> QPixmap | None:
    """Tile pixmaps into one grid pixmap (used for counting sets)."""
    pixmaps = [p for p in pixmaps if p]
    if not pixmaps:
        return None
    if len(pixmaps) == 1:
        return pixmaps[0]
    per = min(max_per_row, len(pixmaps))
    rows = ceil(len(pixmaps) / per)
    cw = max(p.width() for p in pixmaps)
    ch = max(p.height() for p in pixmaps)
    out = QPixmap(per * cw + (per - 1) * gap, rows * ch + (rows - 1) * gap)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    for i, pm in enumerate(pixmaps):
        col, row = i % per, i // per
        x = col * (cw + gap) + (cw - pm.width()) // 2
        y = row * (ch + gap) + (ch - pm.height()) // 2
        p.drawPixmap(x, y, pm)
    p.end()
    return out
