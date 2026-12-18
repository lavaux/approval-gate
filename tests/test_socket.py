"""End to end through the Unix socket with the real client library."""

import asyncio
import json
import os
import stat

import pytest

from approval_gate import client
from approval_gate.client import GateUnavailable
from approval_gate.server import Gate

from conftest import demo_request


@pytest.fixture
async def gate(tmp_path, unused_tcp_port):
    alerts = []
    g = Gate(port=unused_tcp_port, socket_path=tmp_path / "run" / "gate.sock",
             state_dir=tmp_path / "state", config_dir=tmp_path / "cfg", alert=lambda p, url: alerts.append((p, url)))
    g.alerts = alerts
    await g.start()
    yield g
    await g.stop()


async def wait_pending(g, n=1):
    for _ in range(200):
        if len(g.store.pending) >= n:
            return list(g.store.pending)
        await asyncio.sleep(0.01)
    raise AssertionError("no pending request")


async def test_socket_and_token_permissions(gate):
    assert stat.S_IMODE(os.stat(gate.socket_path.parent).st_mode) == 0o700
    tok = gate.state_dir / "token"
    assert stat.S_IMODE(os.stat(tok).st_mode) == 0o600
    assert json.loads(tok.read_text())["token"] == gate.token


async def test_ping(gate):
    r = await client.ping(gate.socket_path)
    assert r == {"ok": True, "v": 1, "viewers": 0}


async def test_gate_down_fails_fast(tmp_path):
    with pytest.raises(GateUnavailable):
        await client.request(demo_request(), 5, socket_path=tmp_path / "nope.sock")


async def test_approve_with_timed_grant_needs_ack(gate):
    task = asyncio.create_task(client.request(demo_request(), 5, gate.socket_path))
    (pid,) = await wait_pending(gate)
    gate.store.decide(pid, True, "group-10m")
    reply = await task
    assert reply.approved and reply.grant.key == "demo:group:7"
    for _ in range(100):
        if gate.store.grants:
            break
        await asyncio.sleep(0.01)
    assert ("demo", "demo:group:7") in gate.store.grants
    # Matching request now goes through without a prompt.
    again = await client.request(demo_request(resource="item:43"), 5, gate.socket_path)
    assert again.via == "grant"


async def test_no_ack_no_grant(gate):
    """A raw client that reads the reply but never acks leaves no grant."""
    reader, writer = await asyncio.open_unix_connection(str(gate.socket_path))
    writer.write((json.dumps({"op": "submit", "timeout_s": 5, "request": demo_request()}) + "\n").encode())
    await writer.drain()
    (pid,) = await wait_pending(gate)
    gate.store.decide(pid, True, "group-10m")
    reply = json.loads(await reader.readline())
    assert reply["decision"] == "approved"
    writer.close()
    await asyncio.sleep(0.1)
    assert gate.store.grants == {}


async def test_client_disconnect_drops_request(gate):
    reader, writer = await asyncio.open_unix_connection(str(gate.socket_path))
    writer.write((json.dumps({"op": "submit", "timeout_s": 5, "request": demo_request()}) + "\n").encode())
    await writer.drain()
    (pid,) = await wait_pending(gate)
    writer.close()
    for _ in range(100):
        if not gate.store.pending:
            break
        await asyncio.sleep(0.01)
    assert gate.store.pending == {}
    assert gate.store.decide(pid, True, "group-10m") == "no such pending request"
    assert gate.store.grants == {}


async def test_timeout_reply(gate):
    reply = await client.request(demo_request(), 1, gate.socket_path)
    assert reply.decision == "timed_out"


async def test_invalid_request_reply(gate):
    from approval_gate.protocol import ProtocolError
    with pytest.raises(ProtocolError) as ei:
        await client.request(demo_request(v=9), 5, gate.socket_path)
    assert ei.value.code == "unsupported_version"


async def test_alert_only_without_capable_viewer(gate):
    task = asyncio.create_task(client.request(demo_request(), 5, gate.socket_path))
    (pid,) = await wait_pending(gate)
    assert len(gate.alerts) == 1
    p, url = gate.alerts[0]
    assert url.startswith(f"http://127.0.0.1:{gate.port}/#t=")
    gate.store.decide(pid, False)
    await task

    from approval_gate.server import Viewer
    gate.viewers["v"] = Viewer("v", visible=True)
    task = asyncio.create_task(client.request(demo_request(), 5, gate.socket_path))
    (pid,) = await wait_pending(gate)
    assert len(gate.alerts) == 1
    gate.store.decide(pid, False)
    await task


async def test_second_gate_refuses_live_socket(gate, unused_tcp_port_factory):
    other = Gate(port=unused_tcp_port_factory(), socket_path=gate.socket_path,
                 state_dir=gate.state_dir, config_dir=gate.state_dir)
    with pytest.raises(RuntimeError):
        await other.start()
