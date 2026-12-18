# approval-gate

A local daemon that lets services (MCP servers and the like) ask the user for permission. A
service submits a request over a Unix socket, the user decides in a browser page served on
127.0.0.1, and the service gets back a decision and possibly a grant. The gate never fetches
the protected data itself: the client does that after a grant. `PROTOCOL.md` is the contract.

## Commands

- `uv sync` set up (dev group includes aiohttp, pytest, pytest-aiohttp).
- `uv run pytest -q` run the tests.
- `uv run approval-gate serve` run the daemon in the foreground.
- `uv run approval-gate open` open the approval page in the browser.
- `make test`, `make deb`, `make dist`, `make install` see the Makefile.

## Rules

- HTTP binds 127.0.0.1 only. Keep the Host, Origin, token-header and content-type checks in
  `server.py`; each has a test in `tests/test_http.py` that must fail when the check is removed.
- The page token is never printed, logged or put in a cookie (cookies are not port-scoped, so a
  cookie would reach every other loopback service). The page holds it in memory and sends it in
  the `X-Gate-Token` header. `approval-gate open` passes it to xdg-open only.
- The Origin and Host checks stop browser CSRF only. A local process that has the token can
  approve; deny rules in the agent harness are what keep the agent away from the token.
- Request text (reason, preview, labels) is untrusted. In the page it goes through
  `textContent` only, never `innerHTML`. In notify-send it is markup-escaped and passed after `--`.
- No service-specific code in this repo (no notmuch). `tests/` drive the gate with a fake
  service named `demo`.
- `approval_gate.protocol` and `approval_gate.client` are stdlib only. aiohttp is for the daemon.
- `PROTOCOL.md` is the contract. Any incompatible change bumps `v`.
- The audit log never stores preview text.

## Commits

One commit (or more, one per coherent change) per plan step, only after `uv run pytest -q`
passes. Conventional Commits subjects. Stage by explicit path, never `git add -A`. No token file,
audit log or `.venv` in the repo. No remote, no push without the owner's go.
