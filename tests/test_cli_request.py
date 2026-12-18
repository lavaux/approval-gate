"""`approval-gate request`: request building, JSON output and exit codes against a real gate."""

import asyncio
import io
import json

import pytest

from approval_gate import cli
from approval_gate.protocol import MAX_PREVIEW_BYTES, ProtocolError
from approval_gate.server import Gate


def args_for(*argv):
    ap_args = ["request", *argv]
    # Reuse the real parser so defaults match the command line.
    captured = {}

    def grab(a):
        captured["args"] = a
        return 0

    real = cli._request
    cli._request = grab
    try:
        cli.main(ap_args)
    finally:
        cli._request = real
    return captured["args"]


def test_kind_and_message_map_to_action_and_reason():
    req = cli.build_request(args_for("read", "the user asked for item 42", "--service", "demo"))
    assert req["service"] == "demo"
    assert req["action"] == "read"
    assert req["reason"] == "the user asked for item 42"
    assert req["resource"] == "read"
    assert req["preview"] == {"title": "", "text": ""}
    assert req["match_keys"] == []
    assert req["scopes"] == [{"id": "once", "label": "Approve once", "ttl_s": 0}]
    assert "risk" not in req


def test_default_service_is_cli():
    assert cli.build_request(args_for("read", "why"))["service"] == "cli"


@pytest.mark.parametrize("argv", [
    ("Read!", "why"),
    ("read", ""),
    ("read", "x" * 1025),
    ("read", "why", "--grant-for", "60"),
    ("read", "why", "--key", "demo:k", "--grant-for", "999999"),
])
def test_invalid_requests_are_refused_locally(argv):
    with pytest.raises(ProtocolError):
        cli.build_request(args_for(*argv))


def test_grant_scope_and_match_key():
    req = cli.build_request(args_for("read", "why", "--key", "demo:k", "--grant-for", "600",
                                     "--risk", "high"))
    assert req["match_keys"] == ["demo:k"]
    assert req["scopes"][1] == {"id": "grant", "label": "Approve for 600 s", "ttl_s": 600,
                                "grant_key": "demo:k"}
    assert req["risk"] == "high"


def test_preview_is_truncated_by_bytes(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("é" * MAX_PREVIEW_BYTES))
    text = cli.build_request(args_for("read", "why", "--preview-file", "-"))["preview"]["text"]
    assert len(text.encode("utf-8")) <= MAX_PREVIEW_BYTES
    assert text == "é" * (MAX_PREVIEW_BYTES // 2)


def test_preview_file(tmp_path):
    f = tmp_path / "p.txt"
    f.write_text("SENTINEL body")
    req = cli.build_request(args_for("read", "why", "--preview-file", str(f), "--title", "T"))
    assert req["preview"] == {"title": "T", "text": "SENTINEL body"}


# ---------------------------------------------------------------- against a running gate


@pytest.fixture
async def gate(tmp_path, monkeypatch):
    sock = tmp_path / "s" / "gate.sock"
    monkeypatch.setenv("APPROVAL_GATE_SOCKET", str(sock))
    g = Gate(port=0, socket_path=sock, state_dir=tmp_path / "st", config_dir=tmp_path / "cfg")
    await g._start_unix()
    yield g
    await g.stop()


async def run_cli(capsys, *argv):
    """Run the command in a thread (it has its own event loop) and return (code, stdout lines)."""
    code = await asyncio.to_thread(cli.main, ["request", *argv])
    out = capsys.readouterr().out
    return code, out.splitlines()


async def decide_when_pending(gate, approve, scope=None):
    for _ in range(500):
        if gate.store.pending:
            pid = next(iter(gate.store.pending))
            gate.store.decide(pid, approve, scope)
            return
        await asyncio.sleep(0.01)
    raise AssertionError("no pending request")


async def test_approved_prints_reply_and_exits_0(gate, capsys):
    run = asyncio.create_task(run_cli(capsys, "read", "why", "--service", "demo"))
    await decide_when_pending(gate, True, "once")
    code, lines = await run
    assert code == 0
    assert len(lines) == 1
    reply = json.loads(lines[0])
    assert reply["decision"] == "approved"
    assert reply["via"] == "prompt" and reply["scope"] == "once" and reply["grant"] is None


async def test_denied_exits_1(gate, capsys):
    run = asyncio.create_task(run_cli(capsys, "read", "why", "--service", "demo"))
    await decide_when_pending(gate, False)
    code, lines = await run
    assert code == 1
    assert json.loads(lines[0])["decision"] == "denied"


async def test_timed_out_exits_3(gate, capsys):
    code, lines = await run_cli(capsys, "read", "why", "--service", "demo", "--timeout", "1")
    assert code == 3
    assert json.loads(lines[0])["decision"] == "timed_out"


async def test_grant_is_acked_and_reused(gate, capsys):
    argv = ("read", "why", "--service", "demo", "--key", "demo:k", "--grant-for", "600")
    run = asyncio.create_task(run_cli(capsys, *argv))
    await decide_when_pending(gate, True, "grant")
    code, lines = await run
    assert code == 0
    assert json.loads(lines[0])["grant"]["key"] == "demo:k"
    # The ack stored the grant: the next request is approved without prompting.
    code, lines = await asyncio.wait_for(run_cli(capsys, *argv), 5)
    assert code == 0
    assert json.loads(lines[0])["via"] == "grant"


async def test_invalid_request_exits_2_without_connecting(gate, capsys):
    code, lines = await run_cli(capsys, "Bad Kind", "why")
    assert code == 2
    assert json.loads(lines[0])["error"]["code"] == "invalid_request"
    assert not gate.store.pending


async def test_no_gate_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("APPROVAL_GATE_SOCKET", str(tmp_path / "none.sock"))
    code, lines = await run_cli(capsys, "read", "why")
    assert code == 2
    assert len(lines) == 1
    assert json.loads(lines[0])["error"]["code"] == "gate_unavailable"
