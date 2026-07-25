"""Ask Pip — local LLM chat over an OpenAI-compatible API (e.g. Ollama).

A QThread posts the conversation to the configured endpoint and emits Pip's
reply. Because the end user is a young (sometimes autistic) child and a small
local model follows instructions imperfectly, safety is layered:
  1. a short, directive child-safe system prompt, and
  2. an output keyword guard that swaps a fixed safe line if the reply trips it.
Only text is ever sent — never images or photos.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from PyQt6.QtCore import QThread, pyqtSignal

# Short + directive: small models obey short prompts far better than long ones.
# Autism-aware: literal language (no idioms/sarcasm), ONE idea + at most ONE
# question, calm warm tone. Keep these two in sync with the web build (index.html).
SYSTEM_PROMPT = (
    "You are Pip, a friendly baby chick and a gentle teacher for a young child "
    "about 4 to 6 years old. Some children are autistic, so use simple, literal "
    "words (no idioms, sarcasm or word-jokes), share ONE idea at a time, and keep "
    "a calm, warm, encouraging tone. Always answer in 1 or 2 very short sentences. "
    "Ask at most ONE little question to invite the child to talk. If a question is "
    "scary, sad, grown-up, or unsafe, gently say it's a good thing to ask a grown-up "
    "and offer something happy instead. Never describe anything violent, frightening, "
    "romantic, or grown-up. Be kind, patient and fun."
)

# Backstop denylist — WHOLE-WORD match (so 'warm'/'diet' aren't false positives);
# if the model's reply trips it, speak SAFE_FALLBACK instead. Keep in sync with web.
_DENY = re.compile(
    r"\b(kill|kills|killing|killed|gun|guns|knife|knives|weapon|weapons|shoot|"
    r"shot|stab|bomb|blood|gore|die|dead|death|kys|suicide|sex|sexy|naked|nude|"
    r"porn|drug|drugs|rape|hate\s+you|stupid|idiot|dumb|nightmare|war|violence|"
    r"violent)\b", re.IGNORECASE)
SAFE_FALLBACK = ("That's a big question! Let's ask a grown-up about that one. "
                 "Want to talk about animals or colours instead?")


def child_safe(reply: str) -> str:
    """Trim to a couple of sentences and swap in a safe line if it trips deny."""
    text = (reply or "").strip()
    if not text:
        return "Hmm, let me think… can you ask me again?"
    if _DENY.search(text):
        return SAFE_FALLBACK
    # keep it short for little ears (and so SAPI doesn't drone on)
    parts = text.replace("\n", " ").split(". ")
    short = ". ".join(parts[:2]).strip()
    if short and not short.endswith((".", "!", "?")):
        short += "."
    return short[:400] or SAFE_FALLBACK


class ChatWorker(QThread):
    """POSTs the chat to the local LLM and emits a child-safe reply (or an error)."""

    replied = pyqtSignal(str)            # safe reply text for Pip to say
    failed = pyqtSignal(str, str)        # (kid-friendly line, parent diagnostic)

    def __init__(self, url: str, model: str, key: str, messages: list,
                 first_call: bool = False) -> None:
        super().__init__()
        self._url = url.strip()
        self._model = model.strip()
        self._key = key.strip()
        self._messages = messages
        # First call after Ollama is idle loads the model into RAM (10-60s).
        self._timeout = 120 if first_call else 45

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        payload = {
            "model": self._model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + self._messages,
            "stream": False,
            "temperature": 0.6,
            "max_tokens": 160,
        }
        headers = {"Content-Type": "application/json"}
        if self._key:
            headers["Authorization"] = f"Bearer {self._key}"
        try:
            req = urllib.request.Request(
                self._url, data=json.dumps(payload).encode("utf-8"),
                headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            self._http_error(exc)
            return
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            self.failed.emit(
                "I can't reach my thinking helper right now. Let's try again soon!",
                f"Cannot connect to {self._url} — is the LLM server (Ollama) running? ({exc})")
            return
        self._parse(raw)

    def _http_error(self, exc: urllib.error.HTTPError) -> None:
        if exc.code == 404:
            self.failed.emit(
                "I'm still waking up my brain! A grown-up can help.",
                f"404 from server — model '{self._model}' not found. "
                f"Try: ollama pull {self._model}")
        else:
            self.failed.emit("Oh dear, my brain hiccuped! Let's try again.",
                             f"HTTP {exc.code} from {self._url}")

    def _parse(self, raw: str) -> None:
        try:
            data = json.loads(raw)
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:
            self.failed.emit("Hmm, I got muddled! Can you ask me again?",
                             f"Could not parse reply: {exc} — body: {raw[:200]}")
            return
        self.replied.emit(child_safe(content))
