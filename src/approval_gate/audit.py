"""Append-only JSON-lines audit log of decisions. Preview text is never written."""

from __future__ import annotations

import json
import os
import time
from collections import deque
from pathlib import Path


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

    def tail(self, n: int) -> list[dict]:
        """The last `n` records that parse as JSON objects, oldest first. Bad lines are skipped."""
        if self.path is None or n <= 0:
            return []
        out: deque[dict] = deque(maxlen=n)
        try:
            with open(self.path, "rb") as f:
                for raw in f:
                    try:
                        rec = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(rec, dict):
                        out.append(rec)
        except OSError:
            return []
        return list(out)
