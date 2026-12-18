"""Client library for services that ask the gate for approval. Stdlib only.

    from approval_gate.client import request, GateUnavailable
    reply = await request({...protocol v1 request...}, timeout=120)
    if reply.approved: ...
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from . import paths
from .protocol import MAX_TIMEOUT, ProtocolError, Reply

# The gate enforces the timeout; the client waits this much longer so it always gets the reply.
GRACE_S = 5.0
MAX_REPLY = 256 * 1024


class GateUnavailable(RuntimeError):
    """The gate daemon is not running or not reachable."""


async def _connect(socket_path: Path | None):
    path = socket_path or paths.socket_path()
    try:
        return await asyncio.open_unix_connection(str(path), limit=MAX_REPLY)
    except (FileNotFoundError, ConnectionRefusedError) as exc:
        raise GateUnavailable(
            f"approval gate not running (no socket at {path}); "
            "start it with `systemctl --user start approval-gate`"
        ) from exc
    except OSError as exc:
        raise GateUnavailable(f"cannot reach the approval gate at {path}: {exc}") from exc


async def _send(writer, obj: dict[str, Any]) -> None:
    writer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    await writer.drain()


async def ping(socket_path: Path | None = None, timeout: float = 2.0) -> dict[str, Any]:
    reader, writer = await _connect(socket_path)
    try:
        await _send(writer, {"op": "ping"})
        line = await asyncio.wait_for(reader.readline(), timeout)
        return json.loads(line)
    finally:
        writer.close()


async def request(
    req: dict[str, Any], timeout: float = 120, socket_path: Path | None = None
) -> Reply:
    """Submit `req` and wait for the user's decision. Raise GateUnavailable or ProtocolError."""
    t = max(1, min(int(timeout), MAX_TIMEOUT))
    reader, writer = await _connect(socket_path)
    try:
        await _send(writer, {"op": "submit", "timeout_s": t, "request": req})
        try:
            line = await asyncio.wait_for(reader.readline(), t + GRACE_S)
        except TimeoutError:
            raise GateUnavailable("the approval gate did not answer in time") from None
        if not line:
            raise GateUnavailable("the approval gate closed the connection")
        try:
            obj = json.loads(line)
        except ValueError:
            raise ProtocolError("invalid_reply", "gate reply is not JSON") from None
        reply = Reply.from_json(obj)
        if reply.via == "prompt" and reply.grant is not None:
            await _send(writer, {"op": "ack"})
        return reply
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            pass
