"""Risk level of a request, from the user's own config. Stdlib only.

The config is `$XDG_CONFIG_HOME/approval-gate/risk.toml`:

    default = "medium"
    [services.demo]
    risk = "low"
    actions.export = "high"

An action rule beats the service level, which beats `default`. A client may send a `risk` hint in
its request: it can raise the level, never lower it, because the client is the party asking.
"""

from __future__ import annotations

import logging
import tomllib
from pathlib import Path

from .protocol import RISK_LEVELS

log = logging.getLogger("approval_gate")

LEVELS = RISK_LEVELS
DEFAULT = "medium"


def higher(a: str, b: str) -> str:
    return a if LEVELS.index(a) >= LEVELS.index(b) else b


class RiskPolicy:
    """Reads the config file again whenever its mtime changes. A bad file means `medium`."""

    def __init__(self, path: Path | None):
        self.path = path
        self._mtime: float | None = None
        self._default = DEFAULT
        self._services: dict[str, tuple[str | None, dict[str, str]]] = {}

    def level(self, service: str, action: str, hint: str | None = None) -> str:
        self._reload()
        base, actions = self._services.get(service, (None, {}))
        lvl = actions.get(action) or base or self._default
        return higher(hint, lvl) if hint in LEVELS else lvl

    def _reload(self) -> None:
        if self.path is None:
            return
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            mtime = None
        if mtime == self._mtime:
            return
        self._mtime = mtime
        self._default, self._services = DEFAULT, {}
        if mtime is None:
            return
        try:
            self._default, self._services = _parse(tomllib.loads(self.path.read_text("utf-8")))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError) as exc:
            log.warning("ignoring %s, every request is %s risk: %s", self.path, DEFAULT, exc)


def _level(val, where: str) -> str:
    if val not in LEVELS:
        raise ValueError(f"{where} must be one of {', '.join(LEVELS)}, not {val!r}")
    return val


def _parse(doc: dict) -> tuple[str, dict[str, tuple[str | None, dict[str, str]]]]:
    default = _level(doc.get("default", DEFAULT), "default")
    services = doc.get("services", {})
    if not isinstance(services, dict):
        raise ValueError("[services] must be a table")
    out: dict[str, tuple[str | None, dict[str, str]]] = {}
    for name, table in services.items():
        if not isinstance(table, dict):
            raise ValueError(f"services.{name} must be a table")
        base = _level(table["risk"], f"services.{name}.risk") if "risk" in table else None
        actions = table.get("actions", {})
        if not isinstance(actions, dict):
            raise ValueError(f"services.{name}.actions must be a table")
        out[name] = (base, {a: _level(v, f"services.{name}.actions.{a}")
                            for a, v in actions.items()})
    return default, out
