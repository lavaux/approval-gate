"""Default locations. Stdlib only: the client uses these too."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_PORT = 8737


def runtime_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/approval-gate-{os.getuid()}"
    return Path(base) / "approval-gate"


def socket_path() -> Path:
    env = os.environ.get("APPROVAL_GATE_SOCKET")
    return Path(env) if env else runtime_dir() / "gate.sock"


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(base) / "approval-gate"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "approval-gate"


def port() -> int:
    return int(os.environ.get("APPROVAL_GATE_PORT") or DEFAULT_PORT)
