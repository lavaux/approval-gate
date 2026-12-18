"""Shared fixtures. The gate is driven by a fake service named `demo`: nothing here knows notmuch."""

from __future__ import annotations

import pytest

from approval_gate.audit import Audit
from approval_gate.store import Store


class FakeClock:
    def __init__(self, t: float = 1_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def demo_request(**over) -> dict:
    req = {
        "v": 1,
        "service": "demo",
        "action": "read",
        "resource": "item:42",
        "reason": "the user asked me to look at item 42",
        "preview": {"title": "Item 42", "text": "SENTINEL-PREVIEW body of item 42"},
        "match_keys": ["demo:item:42", "demo:group:7"],
        "scopes": [
            {"id": "once", "label": "This item, once", "ttl_s": 0},
            {"id": "group-10m", "label": "Group 7 for 10 minutes", "ttl_s": 600,
             "grant_key": "demo:group:7"},
        ],
    }
    req.update(over)
    return req


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def audit_path(tmp_path):
    return tmp_path / "state" / "decisions.jsonl"


@pytest.fixture
def store(clock, audit_path) -> Store:
    return Store(audit=Audit(audit_path), clock=clock)
