"""Protocol v1 data types and validation. Stdlib only: clients import this module too."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

VERSION = 1

NAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")

MAX_RESOURCE = 512
MAX_REASON = 1024
MAX_TITLE = 256
MAX_PREVIEW_BYTES = 65536
MAX_MATCH_KEYS = 16
MAX_KEY = 256
MAX_SCOPES = 8
MAX_LABEL = 128
MAX_TTL = 86400
DEFAULT_TIMEOUT = 120
MAX_TIMEOUT = 3600

DECISIONS = ("approved", "denied", "timed_out")
RISK_LEVELS = ("low", "medium", "high")


class ProtocolError(ValueError):
    """A message does not follow the protocol."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Scope:
    id: str
    label: str
    ttl_s: int
    grant_key: str | None = None

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id, "label": self.label, "ttl_s": self.ttl_s}
        if self.grant_key is not None:
            out["grant_key"] = self.grant_key
        return out


@dataclass(frozen=True)
class Request:
    service: str
    action: str
    resource: str
    reason: str
    preview_title: str
    preview_text: str
    match_keys: tuple[str, ...]
    scopes: tuple[Scope, ...]
    risk: str | None = None  # the client's hint; the gate may only raise it

    def scope(self, scope_id: str) -> Scope | None:
        for s in self.scopes:
            if s.id == scope_id:
                return s
        return None

    def to_json(self) -> dict[str, Any]:
        out = {
            "v": VERSION,
            "service": self.service,
            "action": self.action,
            "resource": self.resource,
            "reason": self.reason,
            "preview": {"title": self.preview_title, "text": self.preview_text},
            "match_keys": list(self.match_keys),
            "scopes": [s.to_json() for s in self.scopes],
        }
        if self.risk is not None:
            out["risk"] = self.risk
        return out


@dataclass(frozen=True)
class Grant:
    service: str
    key: str
    expires_at: float

    def to_json(self) -> dict[str, Any]:
        return {"service": self.service, "key": self.key, "expires_at": self.expires_at}


@dataclass
class Reply:
    decision: str
    via: str | None = None
    scope: str | None = None
    grant: Grant | None = None
    viewers: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def approved(self) -> bool:
        return self.decision == "approved"

    def to_json(self) -> dict[str, Any]:
        return {
            "v": VERSION,
            "decision": self.decision,
            "via": self.via,
            "scope": self.scope,
            "grant": self.grant.to_json() if self.grant else None,
            "viewers": self.viewers,
        }

    @classmethod
    def from_json(cls, obj: Any) -> Reply:
        if not isinstance(obj, dict):
            raise ProtocolError("invalid_reply", "reply is not an object")
        if "error" in obj:
            err = obj["error"] or {}
            raise ProtocolError(str(err.get("code", "error")), str(err.get("message", "")))
        decision = obj.get("decision")
        if decision not in DECISIONS:
            raise ProtocolError("invalid_reply", f"unknown decision {decision!r}")
        g = obj.get("grant")
        grant = None
        if isinstance(g, dict):
            grant = Grant(str(g["service"]), str(g["key"]), float(g["expires_at"]))
        return cls(
            decision=decision,
            via=obj.get("via"),
            scope=obj.get("scope"),
            grant=grant,
            viewers=int(obj.get("viewers") or 0),
        )


def error(code: str, message: str) -> dict[str, Any]:
    return {"v": VERSION, "error": {"code": code, "message": message}}


def _str(obj: dict, key: str, lo: int, hi: int, where: str = "") -> str:
    val = obj.get(key)
    if not isinstance(val, str):
        raise ProtocolError("invalid_request", f"{where}{key} must be a string")
    if not lo <= len(val) <= hi:
        raise ProtocolError("invalid_request", f"{where}{key} must have {lo} to {hi} characters")
    return val


def _name(obj: dict, key: str, where: str = "") -> str:
    val = obj.get(key)
    if not isinstance(val, str) or not NAME_RE.fullmatch(val):
        raise ProtocolError("invalid_request", f"{where}{key} must match {NAME_RE.pattern}")
    return val


def _int(obj: dict, key: str, lo: int, hi: int, where: str = "") -> int:
    val = obj.get(key)
    # bool is an int subclass; refuse it explicitly.
    if not isinstance(val, int) or isinstance(val, bool) or not lo <= val <= hi:
        raise ProtocolError("invalid_request", f"{where}{key} must be an integer in {lo}..{hi}")
    return val


def parse_request(obj: Any) -> Request:
    """Validate a request object and return it as a Request. Raise ProtocolError otherwise."""
    if not isinstance(obj, dict):
        raise ProtocolError("invalid_request", "request must be an object")
    v = obj.get("v")
    if v != VERSION:
        raise ProtocolError("unsupported_version", f"unsupported protocol version {v!r}")
    service = _name(obj, "service")
    action = _name(obj, "action")
    resource = _str(obj, "resource", 1, MAX_RESOURCE)
    reason = _str(obj, "reason", 1, MAX_REASON)
    preview = obj.get("preview")
    if not isinstance(preview, dict):
        raise ProtocolError("invalid_request", "preview must be an object")
    title = _str(preview, "title", 0, MAX_TITLE, "preview.")
    text = preview.get("text")
    if not isinstance(text, str):
        raise ProtocolError("invalid_request", "preview.text must be a string")
    if len(text.encode("utf-8", "surrogatepass")) > MAX_PREVIEW_BYTES:
        raise ProtocolError(
            "invalid_request", f"preview.text exceeds {MAX_PREVIEW_BYTES} bytes; truncate it"
        )
    keys = obj.get("match_keys", [])
    if not isinstance(keys, list) or len(keys) > MAX_MATCH_KEYS:
        raise ProtocolError("invalid_request", f"match_keys must be a list of <= {MAX_MATCH_KEYS}")
    for k in keys:
        if not isinstance(k, str) or not 1 <= len(k) <= MAX_KEY:
            raise ProtocolError("invalid_request", "each match key must be a 1..256 char string")
    raw_scopes = obj.get("scopes")
    if not isinstance(raw_scopes, list) or not 1 <= len(raw_scopes) <= MAX_SCOPES:
        raise ProtocolError("invalid_request", f"scopes must be a list of 1 to {MAX_SCOPES}")
    scopes: list[Scope] = []
    seen: set[str] = set()
    for i, rs in enumerate(raw_scopes):
        where = f"scopes[{i}]."
        if not isinstance(rs, dict):
            raise ProtocolError("invalid_request", f"scopes[{i}] must be an object")
        sid = _name(rs, "id", where)
        if sid in seen:
            raise ProtocolError("invalid_request", f"duplicate scope id {sid!r}")
        seen.add(sid)
        label = _str(rs, "label", 1, MAX_LABEL, where)
        ttl = _int(rs, "ttl_s", 0, MAX_TTL, where)
        gk = rs.get("grant_key")
        if ttl > 0:
            gk = _str(rs, "grant_key", 1, MAX_KEY, where)
        elif gk is not None:
            gk = _str(rs, "grant_key", 1, MAX_KEY, where)
        scopes.append(Scope(sid, label, ttl, gk))
    risk = obj.get("risk")
    if risk is not None and risk not in RISK_LEVELS:
        raise ProtocolError("invalid_request", f"risk must be one of {', '.join(RISK_LEVELS)}")
    return Request(
        service=service,
        action=action,
        resource=resource,
        reason=reason,
        preview_title=title,
        preview_text=text,
        match_keys=tuple(keys),
        scopes=tuple(scopes),
        risk=risk,
    )


def parse_timeout(obj: dict) -> int:
    if "timeout_s" not in obj or obj["timeout_s"] is None:
        return DEFAULT_TIMEOUT
    return _int(obj, "timeout_s", 1, MAX_TIMEOUT)
