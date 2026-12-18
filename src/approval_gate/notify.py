"""Desktop fallback when no approval page can alert the user: notify-send and xdg-open."""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time
from html import escape
from typing import Callable

log = logging.getLogger("approval_gate")

MIN_INTERVAL_S = 30.0
MAX_BODY = 300


def _clean(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 1] + "\u2026"
    # GNOME and others render the body as markup.
    return escape(text, quote=False)


def notify_argv(summary: str, body: str) -> list[str]:
    return [
        "notify-send",
        "--app-name=approval-gate",
        "--urgency=critical",
        "--",
        _clean(summary, 120),
        _clean(body, MAX_BODY),
    ]


class DesktopAlert:
    """Callable used as Gate(alert=...). Rate limited, never blocks the event loop."""

    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 runner: Callable[[list[str]], None] | None = None):
        self.clock = clock
        self.last = -1e9
        self.runner = runner or self._spawn

    def __call__(self, pending, url: str) -> None:
        now = self.clock()
        if now - self.last < MIN_INTERVAL_S:
            return
        self.last = now
        req = pending.request
        self.runner(notify_argv(f"{req.service}: {req.action}", req.reason))
        self.runner(["xdg-open", url])

    @staticmethod
    def _spawn(argv: list[str]) -> None:
        if shutil.which(argv[0]) is None:
            log.warning("%s not found; cannot alert the user", argv[0])
            return

        def run():
            try:
                subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=30, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                log.warning("%s failed: %s", argv[0], exc)

        threading.Thread(target=run, daemon=True).start()
