"""Ask Pip — cloud vision-language brain via Claude Fable 5 (official Anthropic SDK).

This is the "smarter teaching" upgrade to the local Ollama chat (llm_worker.py).
It talks to Claude Fable 5, which — unlike a small local model — can also *look*
at what the child draws on the whiteboard and teach from it.

Safety is layered, same as the local brain:
  1. the same short, directive child-safe system prompt, and
  2. the same output keyword guard (`child_safe`) before Pip speaks.
Plus a hard privacy boundary: **only the child's drawing is ever sent as an
image — never a family photo / face.** The caller decides whether to attach a
drawing at all (parent-gated + consented); this worker just sends what it's given.

Fable 5 specifics handled here (per the Anthropic API guidance):
  * model id ``claude-fable-5``; thinking is always on, so no ``thinking`` param;
  * no ``temperature`` / ``budget_tokens`` (they 400 on Fable 5);
  * server-side refusal fallback to Opus 4.8 is opted in by default, so a safety
    decline is transparently re-served instead of failing the child's question;
  * a ``stop_reason == "refusal"`` is checked before reading content and mapped
    to Pip's calm safe line.
"""
from __future__ import annotations

import base64

from PyQt6.QtCore import QThread, pyqtSignal

# Reuse the exact same child-safety prompt + output guard as the local brain,
# so switching to the cloud brain never lowers the safety bar.
from .llm_worker import SAFE_FALLBACK, SYSTEM_PROMPT, child_safe

FABLE_MODEL = "claude-fable-5"
_FALLBACK_MODEL = "claude-opus-4-8"          # transparent re-serve on a safety decline
_FALLBACK_BETA = "server-side-fallback-2026-06-01"


def dependencies_available() -> tuple[bool, str]:
    """Return (ok, message): is the ``anthropic`` SDK importable?"""
    try:
        import anthropic  # noqa: F401
    except Exception:
        return False, ("The cloud helper needs the 'anthropic' package. A grown-up "
                       "can install it with:  pip install anthropic")
    return True, "ready"


class VlmChatWorker(QThread):
    """POSTs the chat (optionally with the child's drawing) to Claude Fable 5."""

    replied = pyqtSignal(str)            # child-safe reply for Pip to say
    failed = pyqtSignal(str, str)        # (kid-friendly line, parent diagnostic)

    def __init__(self, api_key: str, model: str, messages: list,
                 drawing_png: bytes | None = None) -> None:
        super().__init__()
        self._key = (api_key or "").strip()
        self._model = (model or FABLE_MODEL).strip()
        self._messages = messages
        self._drawing_png = drawing_png    # PNG bytes of the whiteboard, or None

    # ---- build the Anthropic messages payload ----------------------------
    def _build_messages(self) -> list:
        """Copy history to Anthropic shape, attaching the drawing to the last user turn."""
        out: list = []
        for m in self._messages:
            role = m.get("role", "user")
            if role not in ("user", "assistant"):
                continue
            out.append({"role": role, "content": m.get("content", "")})
        if self._drawing_png and out and out[-1]["role"] == "user":
            text = out[-1]["content"]
            b64 = base64.standard_b64encode(self._drawing_png).decode("ascii")
            out[-1]["content"] = [
                {"type": "image",
                 "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                {"type": "text",
                 "text": ("This is the picture the child just drew on the whiteboard. "
                          + (text or "What is it?"))},
            ]
        return out

    def run(self) -> None:  # noqa: D401 (Qt thread body)
        ok, msg = dependencies_available()
        if not ok:
            self.failed.emit("I need a grown-up to finish setting me up!", msg)
            return
        if not self._key:
            self.failed.emit("My cloud brain needs a key from a grown-up.",
                             "vlm_api_key is empty — add it in Settings.")
            return

        import anthropic
        # Fable 5 thinks before answering and thinking counts against max_tokens.
        # Use LOW effort (fast, short-answer — a child can't wait minutes) and give
        # max_tokens real headroom, or the visible reply comes back empty/truncated.
        kwargs = dict(
            model=self._model,
            max_tokens=1024,
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=self._build_messages(),
            betas=[_FALLBACK_BETA],
            fallbacks=[{"model": _FALLBACK_MODEL}],
        )
        try:
            client = anthropic.Anthropic(api_key=self._key)
            try:
                resp = client.beta.messages.create(**kwargs)
            except TypeError:
                # Older SDK without the server-side `fallbacks`/beta params — retry
                # plainly so the feature still works (just no transparent re-serve).
                kwargs.pop("betas", None)
                kwargs.pop("fallbacks", None)
                resp = client.beta.messages.create(**kwargs)
        except anthropic.AuthenticationError:
            self.failed.emit("My cloud brain's key isn't working. A grown-up can check it.",
                             "401 authentication_error — vlm_api_key is invalid.")
            return
        except anthropic.PermissionDeniedError as exc:
            self.failed.emit("My cloud brain can't sign in right now.",
                             f"403 permission_error — {exc}")
            return
        except anthropic.APIConnectionError as exc:
            self.failed.emit("I can't reach my cloud brain right now. Let's try again soon!",
                             f"Network error reaching Anthropic: {exc}")
            return
        except anthropic.APIStatusError as exc:
            # Fable 5 needs 30-day data retention; a ZDR org 400s every request.
            hint = ""
            if getattr(exc, "status_code", None) == 400:
                hint = (" If this keeps happening, Fable 5 requires 30-day data "
                        "retention on the Anthropic org (not zero-retention).")
            self.failed.emit("Oh dear, my cloud brain hiccuped! Let's try again.",
                             f"HTTP {getattr(exc, 'status_code', '?')} from Anthropic — {exc}.{hint}")
            return
        except Exception as exc:                    # last-resort safety net
            self.failed.emit("Hmm, I got muddled! Can you ask me again?",
                             f"Unexpected error from the cloud brain: {exc}")
            return

        # A safety classifier (or the whole fallback chain) declined the request.
        if getattr(resp, "stop_reason", None) == "refusal":
            self.replied.emit(SAFE_FALLBACK)
            return

        text = ""
        for block in getattr(resp, "content", []) or []:
            if getattr(block, "type", None) == "text":
                text += block.text
        self.replied.emit(child_safe(text))
