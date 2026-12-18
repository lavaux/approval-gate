from approval_gate.notify import DesktopAlert, notify_argv
from approval_gate.protocol import parse_request
from approval_gate.store import Pending

from conftest import demo_request


def pending(reason="r"):
    return Pending("id", parse_request(demo_request(reason=reason)), 0, 1, future=None)


def test_argv_escapes_markup_and_ends_options():
    argv = notify_argv("demo: read", "-x <a href='http://e'>click</a> & more")
    i = argv.index("--")
    assert argv[i + 1] == "demo: read"
    body = argv[i + 2]
    assert "<a" not in body and "&lt;a" in body and "&amp;" in body
    assert body.startswith("-x")  # safe: after --


def test_body_is_truncated_and_never_the_preview():
    calls = []
    alert = DesktopAlert(clock=lambda: 100.0, runner=calls.append)
    alert(pending("y" * 1000), "http://127.0.0.1:1/#t=T")
    body = calls[0][-1]
    assert len(body) <= 300
    assert all("SENTINEL" not in a for c in calls for a in c)
    assert calls[1] == ["xdg-open", "http://127.0.0.1:1/#t=T"]


def test_rate_limited():
    t = [100.0]
    calls = []
    alert = DesktopAlert(clock=lambda: t[0], runner=calls.append)
    alert(pending(), "u")
    t[0] += 10
    alert(pending(), "u")
    assert len(calls) == 2
    t[0] += 25
    alert(pending(), "u")
    assert len(calls) == 4


def test_cli_open_never_prints_token(tmp_path, monkeypatch, capsys):
    import json
    from approval_gate import cli

    state = tmp_path / "approval-gate"
    state.mkdir()
    (state / "token").write_text(json.dumps({"port": 8737, "token": "SECRET-TOKEN"}))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    launched = []
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(cli.subprocess, "Popen", lambda argv, **kw: launched.append(argv))
    assert cli.main(["open"]) == 0
    out = capsys.readouterr()
    assert "SECRET-TOKEN" not in out.out + out.err
    assert launched == [["xdg-open", "http://127.0.0.1:8737/#t=SECRET-TOKEN"]]
