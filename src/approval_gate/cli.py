"""approval-gate command line: serve, open, status."""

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
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
