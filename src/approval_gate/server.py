"""The gate daemon: a Unix socket for clients and an HTTP page for the user.

Requires aiohttp (the `daemon` extra).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import secrets
import socket
import time
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Callable

from aiohttp import web

from . import paths
from .audit import Audit
from .protocol import ProtocolError, error, parse_request, parse_timeout, VERSION
from .risk import RiskPolicy
from .store import LEDGER_SIZE, Pending, Store

log = logging.getLogger("approval_gate")

MAX_LINE = 256 * 1024
KEEPALIVE_S = 15.0
ACK_TIMEOUT_S = 5.0
TOKEN_HEADER = "X-Gate-Token"


@dataclass
class Viewer:
    id: str
    visible: bool = False
    notify: str = "unknown"

    @property
    def can_alert(self) -> bool:
        return self.visible or self.notify == "granted"


class Gate:
    def __init__(
        self,
        *,
        port: int = paths.DEFAULT_PORT,
        socket_path: Path | None = None,
        state_dir: Path | None = None,
        config_dir: Path | None = None,
        audit: bool = True,
        clock: Callable[[], float] = time.time,
        alert: Callable[[Pending, str], None] | None = None,
    ):
        self.port = port
        self.socket_path = socket_path or paths.socket_path()
        self.state_dir = state_dir or paths.state_dir()
        self.token = secrets.token_urlsafe(32)
        self.viewers: dict[str, Viewer] = {}
        self.alert = alert
        self.risk = RiskPolicy((config_dir or paths.config_dir()) / "risk.toml")
        self.store = Store(
            audit=Audit(self.state_dir / "decisions.jsonl" if audit else None),
            clock=clock,
            viewer_count=self.viewer_count,
            on_new_request=self._on_new_request,
            risk=lambda req: self.risk.level(req.service, req.action, req.risk),
        )
        self._unix_server: asyncio.AbstractServer | None = None
        self._runner: web.AppRunner | None = None

    # ------------------------------------------------------------------ viewers and alerts

    def viewer_count(self) -> int:
        return sum(1 for v in self.viewers.values() if v.can_alert)

    @property
    def page_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/#t={self.token}"

    def _on_new_request(self, p: Pending) -> None:
        if self.viewer_count() == 0 and self.alert is not None:
            try:
                self.alert(p, self.page_url)
            except Exception:  # an alert failure must never lose the request
                log.exception("desktop alert failed")

    # ------------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        await self._start_unix()
        await self._start_http()
        self._write_token()

    async def stop(self) -> None:
        if self._unix_server is not None:
            self._unix_server.close()
            with contextlib.suppress(Exception):
                await self._unix_server.wait_closed()
            with contextlib.suppress(FileNotFoundError):
                self.socket_path.unlink()
        if self._runner is not None:
            await self._runner.cleanup()
        with contextlib.suppress(FileNotFoundError):
            (self.state_dir / "token").unlink()

    def _write_token(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.state_dir / "token"
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, json.dumps({"port": self.port, "token": self.token}).encode())
        finally:
            os.close(fd)
        os.replace(tmp, path)

    # ------------------------------------------------------------------ Unix socket

    async def _start_unix(self) -> None:
        d = self.socket_path.parent
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(d, 0o700)
        if self.socket_path.exists():
            if _socket_alive(self.socket_path):
                raise RuntimeError(f"another gate is listening on {self.socket_path}")
            self.socket_path.unlink()
        self._unix_server = await asyncio.start_unix_server(
            self._handle_client, path=str(self.socket_path), limit=MAX_LINE
        )
        os.chmod(self.socket_path, 0o600)

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            await self._serve_client(reader, writer)
        except Exception:
            log.exception("client handler failed")
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _serve_client(self, reader, writer) -> None:
        try:
            line = await reader.readline()
        except (asyncio.LimitOverrunError, ValueError):
            await _send(writer, error("invalid_request", "message too long"))
            return
        if not line:
            return
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict):
                raise ValueError
        except ValueError:
            await _send(writer, error("invalid_request", "not a JSON object"))
            return
        op = msg.get("op")
        if op == "ping":
            await _send(writer, {"ok": True, "v": VERSION, "viewers": self.viewer_count()})
            return
        if op != "submit":
            await _send(writer, error("bad_op", f"unknown op {op!r}"))
            return
        try:
            req = parse_request(msg.get("request"))
            timeout = parse_timeout(msg)
        except ProtocolError as exc:
            await _send(writer, error(exc.code, str(exc)))
            return

        submit = asyncio.create_task(self.store.submit(req, timeout))
        # The client sends nothing more; EOF here means it went away.
        gone = asyncio.create_task(reader.read(1))
        done, _ = await asyncio.wait({submit, gone}, return_when=asyncio.FIRST_COMPLETED)
        if submit not in done:
            submit.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await submit
            return
        outcome = submit.result()
        try:
            await _send(writer, outcome.reply.to_json())
        except (ConnectionError, OSError):
            gone.cancel()
            log.info("client left before the reply; no grant stored")
            return
        if outcome.reply.grant is None or outcome.reply.via != "prompt":
            gone.cancel()
            return
        # A new grant is stored only once the client acknowledges the reply, so that a client
        # that died while the user was deciding never leaves a grant behind.
        try:
            first = await asyncio.wait_for(gone, ACK_TIMEOUT_S)
            rest = await asyncio.wait_for(reader.readline(), ACK_TIMEOUT_S)
            ack = json.loads(first + rest)
        except (TimeoutError, ValueError, ConnectionError, OSError):
            log.info("no ack from client; grant not stored")
            return
        if isinstance(ack, dict) and ack.get("op") == "ack":
            outcome.commit()

    # ------------------------------------------------------------------ HTTP

    def make_app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard], client_max_size=64 * 1024)
        app.router.add_get("/", self._page)
        app.router.add_get("/app.js", self._script)
        app.router.add_get("/api/events", self._events)
        app.router.add_get("/api/state", self._state)
        app.router.add_get("/api/ledger", self._ledger)
        app.router.add_post("/api/viewer", self._viewer)
        app.router.add_post("/api/decide", self._decide)
        app.router.add_post("/api/revoke", self._revoke)
        return app

    async def _start_http(self) -> None:
        self._runner = web.AppRunner(self.make_app(), access_log=None)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", self.port)
        await site.start()

    def _allowed_hosts(self) -> set[str]:
        return {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}

    def _allowed_origins(self) -> set[str]:
        return {f"http://{h}" for h in self._allowed_hosts()}

    @web.middleware
    async def _guard(self, request: web.Request, handler):
        # DNS rebinding: a page on evil.example resolving to 127.0.0.1 sends its own Host.
        if request.headers.get("Host") not in self._allowed_hosts():
            return _json_error(403, "bad host")
        if request.path.startswith("/api/"):
            got = request.headers.get(TOKEN_HEADER, "")
            if not secrets.compare_digest(got.encode(), self.token.encode()):
                return _json_error(403, "bad token")
            if request.method == "POST":
                if request.headers.get("Origin") not in self._allowed_origins():
                    return _json_error(403, "bad origin")
                if request.content_type != "application/json":
                    return _json_error(415, "json only")
        resp = await handler(request)
        resp.headers.setdefault("Cache-Control", "no-store")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        return resp

    async def _page(self, request: web.Request) -> web.Response:
        html = resources.files("approval_gate").joinpath("web/index.html").read_text("utf-8")
        resp = web.Response(text=html, content_type="text/html")
        resp.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'"
        )
        resp.headers["X-Frame-Options"] = "DENY"
        return resp

    async def _script(self, request: web.Request) -> web.Response:
        js = resources.files("approval_gate").joinpath("web/app.js").read_text("utf-8")
        return web.Response(text=js, content_type="text/javascript")

    async def _state(self, request: web.Request) -> web.Response:
        return web.json_response(self.store.snapshot())

    async def _ledger(self, request: web.Request) -> web.Response:
        try:
            limit = max(1, min(int(request.query.get("limit", LEDGER_SIZE)), LEDGER_SIZE))
        except ValueError:
            return _json_error(400, "limit must be an integer")
        return web.json_response({"version": self.store.ledger_version,
                                  "entries": self.store.ledger(limit)})

    async def _events(self, request: web.Request) -> web.StreamResponse:
        viewer = Viewer(secrets.token_hex(8))
        self.viewers[viewer.id] = viewer
        q = self.store.subscribe()
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        try:
            await _sse(resp, "hello", {"viewer": viewer.id})
            sent_ledger = None
            while True:
                await _sse(resp, "state", self.store.snapshot())
                if sent_ledger != self.store.ledger_version:
                    sent_ledger = self.store.ledger_version
                    await _sse(resp, "ledger", {"version": sent_ledger,
                                                "entries": self.store.ledger()})
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(q.get(), KEEPALIVE_S)
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self.store.unsubscribe(q)
            self.viewers.pop(viewer.id, None)
        return resp

    async def _body(self, request: web.Request) -> dict | None:
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    async def _viewer(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if body is None:
            return _json_error(400, "bad body")
        v = self.viewers.get(str(body.get("viewer")))
        if v is None:
            return _json_error(404, "unknown viewer")
        v.visible = bool(body.get("visible"))
        n = body.get("notify")
        v.notify = n if n in ("granted", "default", "denied") else "unknown"
        return web.json_response({"ok": True, "viewers": self.viewer_count()})

    async def _decide(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if body is None:
            return _json_error(400, "bad body")
        decision = body.get("decision")
        if decision not in ("approve", "deny"):
            return _json_error(400, "decision must be approve or deny")
        scope = body.get("scope")
        err = self.store.decide(str(body.get("request")), decision == "approve",
                                scope if isinstance(scope, str) else None)
        if err:
            return _json_error(409, err)
        return web.json_response({"ok": True})

    async def _revoke(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if body is None:
            return _json_error(400, "bad body")
        ok = self.store.revoke(str(body.get("service")), str(body.get("key")))
        return web.json_response({"ok": ok}, status=200 if ok else 404)


def _json_error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


async def _sse(resp: web.StreamResponse, event: str, data) -> None:
    payload = json.dumps(data, ensure_ascii=False)
    await resp.write(f"event: {event}\ndata: {payload}\n\n".encode("utf-8"))


async def _send(writer: asyncio.StreamWriter, obj) -> None:
    writer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    await writer.drain()


def _socket_alive(path: Path) -> bool:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(0.5)
        s.connect(str(path))
        return True
    except OSError:
        return False
    finally:
        s.close()
