"""HTTP checks. Each guard has a case that must turn red if the guard is removed."""

import asyncio
import json

import pytest
from aiohttp.test_utils import TestClient, TestServer

from approval_gate.protocol import parse_request
from approval_gate.server import TOKEN_HEADER, Gate

from conftest import demo_request


@pytest.fixture
async def env(tmp_path):
    gate = Gate(port=0, socket_path=tmp_path / "s" / "gate.sock", state_dir=tmp_path / "st",
                config_dir=tmp_path / "cfg")
    server = TestServer(gate.make_app(), host="127.0.0.1")
    client = TestClient(server)
    await client.start_server()
    gate.port = server.port
    yield gate, client
    await client.close()


def hdrs(gate, **over):
    h = {
        "Host": f"127.0.0.1:{gate.port}",
        "Origin": f"http://127.0.0.1:{gate.port}",
        TOKEN_HEADER: gate.token,
        "Content-Type": "application/json",
    }
    h.update(over)
    return {k: v for k, v in h.items() if v is not None}


async def pending_request(gate, **over):
    task = asyncio.create_task(gate.store.submit(parse_request(demo_request(**over)), 5))
    for _ in range(100):
        if gate.store.pending:
            break
        await asyncio.sleep(0)
    return task, next(iter(gate.store.pending))


async def test_page_is_served_with_csp(env):
    gate, client = env
    r = await client.get("/", headers=hdrs(gate))
    assert r.status == 200
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert r.headers["X-Frame-Options"] == "DENY"


async def test_page_needs_a_local_host(env):
    gate, client = env
    r = await client.get("/", headers=hdrs(gate, Host="evil.example"))
    assert r.status == 403


async def test_state_with_good_headers(env):
    gate, client = env
    r = await client.get("/api/state", headers=hdrs(gate))
    assert r.status == 200
    assert (await r.json())["pending"] == []


async def test_api_needs_token(env):
    gate, client = env
    r = await client.get("/api/state", headers=hdrs(gate, **{TOKEN_HEADER: None}))
    assert r.status == 403
    r = await client.get("/api/state", headers=hdrs(gate, **{TOKEN_HEADER: "x" + gate.token}))
    assert r.status == 403


async def test_token_is_not_accepted_as_cookie_or_query(env):
    gate, client = env
    h = hdrs(gate, **{TOKEN_HEADER: None})
    r = await client.get(f"/api/state?t={gate.token}", headers=h)
    assert r.status == 403
    r = await client.get("/api/state", headers={**h, "Cookie": f"t={gate.token}"})
    assert r.status == 403


async def test_api_needs_local_host(env):
    gate, client = env
    r = await client.get("/api/state", headers=hdrs(gate, Host=f"evil.example:{gate.port}"))
    assert r.status == 403


async def test_decide_needs_origin(env):
    gate, client = env
    task, pid = await pending_request(gate)
    body = json.dumps({"request": pid, "decision": "approve", "scope": "once"})
    for origin in (None, "http://evil.example", f"http://127.0.0.1:{gate.port + 1}", "null"):
        r = await client.post("/api/decide", data=body, headers=hdrs(gate, Origin=origin))
        assert r.status == 403, origin
    assert pid in gate.store.pending
    r = await client.post("/api/decide", data=body, headers=hdrs(gate))
    assert r.status == 200
    out = await task
    assert out.reply.decision == "approved"


async def test_decide_needs_json_content_type(env):
    gate, client = env
    task, pid = await pending_request(gate)
    body = json.dumps({"request": pid, "decision": "deny"})
    r = await client.post("/api/decide", data=body,
                          headers=hdrs(gate, **{"Content-Type": "text/plain"}))
    assert r.status == 415
    assert pid in gate.store.pending
    gate.store.decide(pid, False)
    await task


async def test_decide_errors(env):
    gate, client = env
    task, pid = await pending_request(gate)
    r = await client.post("/api/decide", data=json.dumps({"request": pid, "decision": "maybe"}),
                          headers=hdrs(gate))
    assert r.status == 400
    r = await client.post("/api/decide",
                          data=json.dumps({"request": pid, "decision": "approve", "scope": "zz"}),
                          headers=hdrs(gate))
    assert r.status == 409
    r = await client.post("/api/decide", data="[", headers=hdrs(gate))
    assert r.status == 400
    gate.store.decide(pid, False)
    await task


async def test_revoke(env):
    gate, client = env
    task, pid = await pending_request(gate)
    gate.store.decide(pid, True, "group-10m")
    (await task).commit()
    r = await client.post("/api/revoke",
                          data=json.dumps({"service": "demo", "key": "demo:group:7"}),
                          headers=hdrs(gate))
    assert r.status == 200
    assert gate.store.grants == {}


async def test_event_stream_and_viewer_capability(env):
    gate, client = env
    r = await client.get("/api/events", headers=hdrs(gate))
    assert r.status == 200
    assert r.headers["Content-Type"].startswith("text/event-stream")

    async def next_event():
        name = data = None
        while True:
            line = (await asyncio.wait_for(r.content.readline(), 2)).decode().rstrip("\n")
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
            elif line == "" and name == "ledger":
                name = data = None
            elif line == "" and name:
                return name, data

    name, data = await next_event()
    assert name == "hello"
    viewer = data["viewer"]
    assert (await next_event())[0] == "state"

    # Connected but not yet able to alert: does not count.
    assert gate.viewer_count() == 0
    rv = await client.post("/api/viewer",
                           data=json.dumps({"viewer": viewer, "visible": False, "notify": "denied"}),
                           headers=hdrs(gate))
    assert (await rv.json())["viewers"] == 0
    rv = await client.post("/api/viewer",
                           data=json.dumps({"viewer": viewer, "visible": False, "notify": "granted"}),
                           headers=hdrs(gate))
    assert (await rv.json())["viewers"] == 1

    task, pid = await pending_request(gate)
    name, data = await next_event()
    assert name == "state"
    assert [p["id"] for p in data["pending"]] == [pid]
    gate.store.decide(pid, False)
    await task
    r.close()


def test_page_script_never_uses_html_sinks():
    from importlib import resources
    js = resources.files("approval_gate").joinpath("web/app.js").read_text()
    code = "\n".join(l for l in js.splitlines() if not l.lstrip().startswith("//"))
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in code, sink


async def test_script_is_served(env):
    gate, client = env
    r = await client.get("/app.js", headers=hdrs(gate))
    assert r.status == 200
    assert "X-Gate-Token" in await r.text()


async def test_ledger_with_good_headers(env):
    gate, client = env
    task, pid = await pending_request(gate)
    gate.store.decide(pid, False)
    await task
    r = await client.get("/api/ledger?limit=5", headers=hdrs(gate))
    assert r.status == 200
    body = await r.json()
    assert body["version"] == gate.store.ledger_version
    assert [e["decision"] for e in body["entries"]] == ["denied"]
    assert "SENTINEL-PREVIEW" not in await r.text()
    r = await client.get("/api/ledger?limit=x", headers=hdrs(gate))
    assert r.status == 400


async def test_ledger_needs_token_and_local_host(env):
    gate, client = env
    r = await client.get("/api/ledger", headers=hdrs(gate, **{TOKEN_HEADER: None}))
    assert r.status == 403
    r = await client.get("/api/ledger", headers=hdrs(gate, Host="evil.example"))
    assert r.status == 403


async def test_pending_carries_the_configured_risk(env, tmp_path):
    gate, client = env
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / "risk.toml").write_text('[services.demo]\nrisk = "high"\n')
    task, pid = await pending_request(gate, risk="low")
    r = await client.get("/api/state", headers=hdrs(gate))
    (p,) = (await r.json())["pending"]
    assert p["risk"] == "high"
    gate.store.decide(pid, False)
    await task
