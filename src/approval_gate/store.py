"""Pending requests and grants, in memory.

The store knows nothing about sockets or HTTP. The socket handler calls `submit`, the page
handlers call `decide` and `revoke`, and anything that wants to follow changes calls
`subscribe`. A grant chosen by the user is stored only when the submitter calls
`Outcome.commit()` after delivering the reply, so a request whose client went away never leaves
a grant behind.
"""

from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .audit import Audit
from .protocol import Grant, Reply, Request


@dataclass
class Pending:
    id: str
    request: Request
    created: float
    deadline: float
    future: asyncio.Future = field(repr=False)

    def to_json(self) -> dict[str, Any]:
        out = self.request.to_json()
        out.update(id=self.id, created=self.created, deadline=self.deadline)
        return out


@dataclass
class Outcome:
    reply: Reply
    _commit: Callable[[], None] | None = None

    def commit(self) -> None:
        """Store the grant of this outcome, if any. Call it once the reply was delivered."""
        if self._commit is not None:
            self._commit()
            self._commit = None


class Store:
    def __init__(
        self,
        audit: Audit | None = None,
        clock: Callable[[], float] = time.time,
        viewer_count: Callable[[], int] = lambda: 0,
        on_new_request: Callable[[Pending], None] | None = None,
    ):
        self.audit = audit or Audit(None)
        self.clock = clock
        self.viewer_count = viewer_count
        self.on_new_request = on_new_request
        self.pending: dict[str, Pending] = {}
        self.grants: dict[tuple[str, str], Grant] = {}
        self._subscribers: set[asyncio.Queue] = set()

    # ------------------------------------------------------------------ change notification

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    def _changed(self) -> None:
        # Coalesce: a subscriber only needs to know that the state changed since its last read.
        for q in self._subscribers:
            if q.empty():
                q.put_nowait(True)

    def snapshot(self) -> dict[str, Any]:
        self._expire()
        return {
            "pending": [p.to_json() for p in self.pending.values()],
            "grants": [g.to_json() for g in self.grants.values()],
            "now": self.clock(),
        }

    # ------------------------------------------------------------------ grants

    def _expire(self) -> None:
        now = self.clock()
        dead = [k for k, g in self.grants.items() if g.expires_at <= now]
        for k in dead:
            del self.grants[k]
        if dead:
            self._changed()

    def check(self, service: str, match_keys: tuple[str, ...]) -> Grant | None:
        self._expire()
        for key in match_keys:
            g = self.grants.get((service, key))
            if g is not None:
                return g
        return None

    def revoke(self, service: str, key: str) -> bool:
        g = self.grants.pop((service, key), None)
        if g is None:
            return False
        self.audit.write(event="revoke", service=service, grant_key=key)
        self._changed()
        return True

    # ------------------------------------------------------------------ requests

    async def submit(self, req: Request, timeout: float) -> Outcome:
        """Wait for a decision on `req`. Cancelling the call drops the request."""
        grant = self.check(req.service, req.match_keys)
        if grant is not None:
            self._log(req, "approved", via="grant", grant_key=grant.key)
            return Outcome(Reply("approved", via="grant", grant=grant, viewers=self.viewer_count()))

        now = self.clock()
        pid = secrets.token_hex(8)
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        p = Pending(pid, req, now, now + timeout, fut)
        self.pending[pid] = p
        self._changed()
        if self.on_new_request is not None:
            self.on_new_request(p)
        try:
            approve, scope_id = await asyncio.wait_for(fut, timeout)
        except TimeoutError:
            self._drop(pid)
            self._log(req, "timed_out")
            return Outcome(Reply("timed_out", viewers=self.viewer_count()))
        except asyncio.CancelledError:
            self._drop(pid)
            self._log(req, "cancelled")
            raise
        if not approve:
            self._log(req, "denied", via="prompt")
            return Outcome(Reply("denied", via="prompt", viewers=self.viewer_count()))

        scope = req.scope(scope_id)
        assert scope is not None  # decide() checked it
        grant = None
        commit = None
        if scope.ttl_s > 0 and scope.grant_key is not None:
            grant = Grant(req.service, scope.grant_key, self.clock() + scope.ttl_s)

            def commit(g=grant):
                self.grants[(g.service, g.key)] = g
                self._changed()

        self._log(req, "approved", via="prompt", scope=scope_id,
                  grant_key=grant.key if grant else None)
        reply = Reply("approved", via="prompt", scope=scope_id, grant=grant,
                      viewers=self.viewer_count())
        return Outcome(reply, commit)

    def decide(self, pid: str, approve: bool, scope_id: str | None = None) -> str | None:
        """Record the user's decision. Return an error message, or None on success."""
        p = self.pending.get(pid)
        if p is None or p.future.done():
            return "no such pending request"
        if approve:
            if scope_id is None or p.request.scope(scope_id) is None:
                return "unknown scope"
        p.future.set_result((approve, scope_id))
        self._drop(pid)
        return None

    def _drop(self, pid: str) -> None:
        if self.pending.pop(pid, None) is not None:
            self._changed()

    def _log(self, req: Request, decision: str, **extra) -> None:
        self.audit.write(
            event="decision",
            service=req.service,
            action=req.action,
            resource=req.resource,
            reason=req.reason,
            decision=decision,
            **{k: v for k, v in extra.items() if v is not None},
        )
