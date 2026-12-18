"""Append-only JSON-lines audit log of decisions. Preview text is never written."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(base) / "approval-gate"


class Audit:
    def __init__(self, path: Path | None):
        self.path = path

    def write(self, **fields) -> None:
        if self.path is None:
            return
        fields.setdefault("time", time.time())
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        line = json.dumps(fields, ensure_ascii=False, sort_keys=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, (line + "\n").encode("utf-8"))
        finally:
            os.close(fd)
