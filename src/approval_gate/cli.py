"""approval-gate command line: serve, open, status, request."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import shutil
import signal
import subprocess
import sys

from . import paths


def _serve(args) -> int:
    try:
        from .notify import DesktopAlert
        from .server import Gate
    except ImportError as exc:  # aiohttp missing
        print(f"approval-gate serve needs the daemon extra: {exc}", file=sys.stderr)
        return 2

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    async def main() -> None:
        gate = Gate(port=args.port, alert=None if args.no_desktop else DesktopAlert())
        await gate.start()
        logging.getLogger("approval_gate").info(
            "listening on %s and http://127.0.0.1:%d/", gate.socket_path, gate.port)
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)
        try:
            await stop.wait()
        finally:
            await gate.stop()

    asyncio.run(main())
    return 0


def _read_token() -> dict | None:
    try:
        return json.loads((paths.state_dir() / "token").read_text())
    except (OSError, ValueError):
        return None


def _open(args) -> int:
    info = _read_token()
    if info is None:
        print("approval-gate is not running (no token file).", file=sys.stderr)
        return 1
    if shutil.which("xdg-open") is None:
        print("xdg-open not found.", file=sys.stderr)
        return 1
    # The token goes to the browser only; it is never printed.
    url = f"http://127.0.0.1:{int(info['port'])}/#t={info['token']}"
    subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    print(f"opened the approval page on port {int(info['port'])}")
    return 0


def _status(args) -> int:
    from .client import GateUnavailable, ping

    try:
        r = asyncio.run(ping())
    except GateUnavailable as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"running, protocol v{r.get('v')}, {r.get('viewers', 0)} page(s) able to alert")
    return 0


# Exit codes of `request`.
EXIT_APPROVED, EXIT_DENIED, EXIT_ERROR, EXIT_TIMED_OUT = 0, 1, 2, 3


def _truncate_utf8(text: str, limit: int) -> str:
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text
    return data[:limit].decode("utf-8", "ignore")


def build_request(args) -> dict:
    """The protocol request for `approval-gate request`. Raise ProtocolError if it is invalid."""
    from .protocol import MAX_PREVIEW_BYTES, VERSION, ProtocolError, parse_request

    if args.grant_for and not args.key:
        raise ProtocolError("invalid_request", "--grant-for needs --key")
    if args.preview_file is not None:
        if args.preview_file == "-":
            text = sys.stdin.read()
        else:
            try:
                with open(args.preview_file, encoding="utf-8", errors="replace") as f:
                    text = f.read(4 * MAX_PREVIEW_BYTES)
            except OSError as exc:
                raise ProtocolError("invalid_request", f"cannot read preview file: {exc}") from None
    else:
        text = args.preview or ""
    scopes = [{"id": "once", "label": "Approve once", "ttl_s": 0}]
    if args.grant_for:
        scopes.append({"id": "grant", "label": f"Approve for {args.grant_for} s",
                       "ttl_s": args.grant_for, "grant_key": args.key})
    req = {
        "v": VERSION,
        "service": args.service,
        "action": args.kind,
        "resource": args.resource if args.resource is not None else args.kind,
        "reason": args.message,
        "preview": {"title": args.title or "", "text": _truncate_utf8(text, MAX_PREVIEW_BYTES)},
        "match_keys": [args.key] if args.key else [],
        "scopes": scopes,
    }
    if args.risk:
        req["risk"] = args.risk
    parse_request(req)
    return req


def _print_json(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def _request(args) -> int:
    from .client import GateUnavailable, request
    from .protocol import MAX_TIMEOUT, ProtocolError

    def fail(code: str, message: str) -> int:
        _print_json({"error": {"code": code, "message": message}})
        return EXIT_ERROR

    try:
        req = build_request(args)
    except ProtocolError as exc:
        return fail(exc.code, str(exc))
    timeout = max(1, min(args.timeout, MAX_TIMEOUT))
    try:
        reply = asyncio.run(request(req, timeout=timeout))
    except GateUnavailable as exc:
        return fail("gate_unavailable", str(exc))
    except ProtocolError as exc:
        return fail(exc.code, str(exc))
    _print_json(reply.to_json())
    return {"approved": EXIT_APPROVED, "denied": EXIT_DENIED}.get(reply.decision, EXIT_TIMED_OUT)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="approval-gate", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the daemon in the foreground")
    s.add_argument("--port", type=int, default=paths.port())
    s.add_argument("--no-desktop", action="store_true",
                   help="never call notify-send or xdg-open")
    s.set_defaults(func=_serve)
    sub.add_parser("open", help="open the approval page in the browser").set_defaults(func=_open)
    sub.add_parser("status", help="check that the daemon answers").set_defaults(func=_status)
    r = sub.add_parser(
        "request", help="ask the user for approval and print the reply as JSON",
        description="Submit a request, wait for the user's decision and print the gate's reply "
                    "as one JSON line. Exit 0 approved, 1 denied, 3 timed out, 2 error.")
    r.add_argument("kind", help="what is asked, the request's action (e.g. read, delete)")
    r.add_argument("message", help="why it is asked, shown to the user")
    r.add_argument("--service", default="cli", help="service name (default: cli)")
    r.add_argument("--resource", help="what it applies to, shown to the user (default: KIND)")
    r.add_argument("--title", help="preview title")
    pv = r.add_mutually_exclusive_group()
    pv.add_argument("--preview", help="preview text shown to the user")
    pv.add_argument("--preview-file", metavar="PATH",
                    help="read the preview text from PATH, or stdin for -")
    r.add_argument("--timeout", type=int, default=120, help="seconds to wait (1 to 3600)")
    r.add_argument("--risk", choices=("low", "medium", "high"),
                   help="raise the risk level the gate gives the request")
    r.add_argument("--key", help="grant key: a live grant with this key approves at once")
    r.add_argument("--grant-for", type=int, metavar="SECONDS",
                   help="also offer a grant for KEY lasting SECONDS (needs --key)")
    r.set_defaults(func=_request)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
