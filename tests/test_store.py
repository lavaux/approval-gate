import asyncio
import json

import pytest

from approval_gate.protocol import parse_request

from conftest import demo_request


async def _wait_pending(store, n=1):
    for _ in range(100):
        if len(store.pending) >= n:
            return list(store.pending.values())
        await asyncio.sleep(0)
    raise AssertionError("request never became pending")


async def test_approve_once_creates_no_grant(store):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    assert store.decide(p.id, True, "once") is None
    out = await task
    out.commit()
    assert out.reply.decision == "approved"
    assert out.reply.scope == "once"
    assert out.reply.grant is None
    assert store.grants == {}
    assert store.pending == {}


async def test_timed_grant_is_stored_only_on_commit(store, clock):
    req = parse_request(demo_request())
    task = asyncio.create_task(store.submit(req, 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "group-10m")
    out = await task
    assert out.reply.grant.key == "demo:group:7"
    assert store.grants == {}, "grant must wait for commit"
    out.commit()
    assert ("demo", "demo:group:7") in store.grants

    # A second request matching the grant key is approved without prompting.
    other = parse_request(demo_request(resource="item:43", match_keys=["demo:item:43", "demo:group:7"]))
    out2 = await store.submit(other, 5)
    assert out2.reply.decision == "approved"
    assert out2.reply.via == "grant"
    assert store.pending == {}

    # After expiry the same request prompts again.
    clock.advance(601)
    task3 = asyncio.create_task(store.submit(other, 5))
    await _wait_pending(store)
    task3.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task3
    assert store.grants == {}


async def test_grants_are_per_service(store):
    req = parse_request(demo_request())
    task = asyncio.create_task(store.submit(req, 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "group-10m")
    (await task).commit()
    other_service = parse_request(demo_request(service="other"))
    assert store.check(other_service.service, other_service.match_keys) is None


async def test_keys_not_in_match_keys_do_not_match(store):
    req = parse_request(demo_request())
    task = asyncio.create_task(store.submit(req, 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "group-10m")
    (await task).commit()
    unrelated = parse_request(demo_request(match_keys=["demo:item:99"]))
    assert store.check("demo", unrelated.match_keys) is None


async def test_deny(store):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, False)
    out = await task
    assert out.reply.decision == "denied"
    assert store.grants == {}


async def test_timeout_drops_the_request(store):
    out = await store.submit(parse_request(demo_request()), 0.05)
    assert out.reply.decision == "timed_out"
    assert store.pending == {}


async def test_cancel_drops_the_request_and_decide_then_fails(store):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert store.pending == {}
    assert store.decide(p.id, True, "group-10m") == "no such pending request"
    assert store.grants == {}


async def test_decide_rejects_unknown_scope(store):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    assert store.decide(p.id, True, "forever") == "unknown scope"
    assert store.decide(p.id, True, None) == "unknown scope"
    assert p.id in store.pending
    store.decide(p.id, False)
    await task


async def test_revoke(store):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "group-10m")
    (await task).commit()
    assert store.revoke("demo", "demo:group:7")
    assert not store.revoke("demo", "demo:group:7")
    assert store.grants == {}


async def test_audit_never_holds_preview(store, audit_path):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "once")
    await task
    text = audit_path.read_text()
    assert "SENTINEL-PREVIEW" not in text
    rec = json.loads(text.splitlines()[-1])
    assert rec["decision"] == "approved"
    assert rec["reason"] == "the user asked me to look at item 42"
    assert rec["scope"] == "once"
    assert (audit_path.stat().st_mode & 0o777) == 0o600


async def test_subscribers_are_told_of_changes(store):
    q = store.subscribe()
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    await asyncio.wait_for(q.get(), 1)
    snap = store.snapshot()
    assert len(snap["pending"]) == 1
    assert snap["pending"][0]["preview"]["text"].startswith("SENTINEL")
    store.decide(snap["pending"][0]["id"], False)
    await task
    await asyncio.wait_for(q.get(), 1)
    assert store.snapshot()["pending"] == []


async def test_ledger_holds_every_outcome_without_preview(store, clock):
    store.risk = lambda req: "high"
    for decision in ("deny", "timeout", "approve"):  # approve last: its grant matches the rest
        task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
        (p,) = await _wait_pending(store)
        assert p.to_json()["risk"] == "high"
        if decision == "approve":
            store.decide(p.id, True, "group-10m")
            (await task).commit()
        elif decision == "deny":
            store.decide(p.id, False)
            await task
        else:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    out = await store.submit(parse_request(demo_request()), 5)  # matches the stored grant
    assert out.reply.via == "grant"
    assert store.revoke("demo", "demo:group:7")

    entries = store.ledger()
    assert [(e["event"], e.get("decision"), e.get("via")) for e in entries] == [
        ("revoke", None, None),
        ("decision", "approved", "grant"),
        ("decision", "approved", "prompt"),
        ("decision", "cancelled", None),
        ("decision", "denied", "prompt"),
    ]
    assert entries[2]["grant_stored"] is True and entries[2]["risk"] == "high"
    assert entries[0]["risk"] == "high"
    assert "SENTINEL-PREVIEW" not in json.dumps(entries)
    assert store.ledger(2) == entries[:2]


async def test_ledger_marks_a_grant_that_was_never_stored(store):
    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "group-10m")
    await task  # no commit: the client never acknowledged
    (e,) = store.ledger()
    assert e["grant_key"] == "demo:group:7" and "grant_stored" not in e


async def test_ledger_is_reloaded_from_the_audit_log(store, audit_path, clock):
    from approval_gate.audit import Audit
    from approval_gate.store import Store

    task = asyncio.create_task(store.submit(parse_request(demo_request()), 5))
    (p,) = await _wait_pending(store)
    store.decide(p.id, True, "group-10m")
    (await task).commit()
    with open(audit_path, "a") as f:
        f.write("not json\n[1, 2]\n")  # a damaged log must not stop the daemon
    again = Store(audit=Audit(audit_path), clock=clock, ledger_size=10)
    assert again.ledger() == store.ledger()
    assert again.ledger()[0]["grant_stored"] is True


async def test_ledger_keeps_only_the_newest_entries(clock, audit_path):
    from approval_gate.audit import Audit
    from approval_gate.store import Store

    s = Store(audit=Audit(audit_path), clock=clock, ledger_size=3)
    for i in range(5):
        task = asyncio.create_task(s.submit(parse_request(demo_request(resource=f"item:{i}")), 5))
        (p,) = await _wait_pending(s)
        s.decide(p.id, False)
        await task
    assert [e["resource"] for e in s.ledger()] == ["item:4", "item:3", "item:2"]
    assert len(audit_path.read_text().splitlines()) == 5
