# approval-gate

A small local daemon that lets programs ask you for permission. It is meant for AI agents and
the tools they call: a client (for example the `mcp-notmuch` MCP server, on behalf of an agent)
submits a request over a Unix socket, saying what it wants, why, and showing a preview of what
would be released. You decide in a browser page on `127.0.0.1`, which notifies you. The client
gets back the decision.

When you approve, you choose a scope: once, or for a limited time. A timed scope creates a
grant, and the gate approves later matching requests under that grant without asking you again
until it expires. The gate never touches the protected data itself: the client fetches it after
the approval.

The wire protocol is in [PROTOCOL.md](PROTOCOL.md).

## Requirements

- Linux with a systemd user session and a graphical session (the unit is tied to
  `graphical-session.target`).
- Python 3.12 or later.
- [uv](https://docs.astral.sh/uv/) to build and install from this repository.
- `notify-send` (Debian: `libnotify-bin`) and `xdg-open` (Debian: `xdg-utils`). Without
  `xdg-open`, `approval-gate open` fails. Without `notify-send` you get no desktop notification
  when no page is open.

## Install

From a checkout:

```bash
make install     # installs under ~/.local (bin/approval-gate, the systemd user unit, the docs)
make enable      # systemctl --user enable --now approval-gate.service
approval-gate open
```

`make install` puts the package in its own virtual environment under `~/.local/lib/approval-gate`
and the unit in `~/.local/share/systemd/user/approval-gate.service`. `~/.local/bin` must be on
your `PATH`. For a system-wide install use `sudo make install PREFIX=/usr/local`, then
`make enable` as your own user. `make uninstall` removes what `make install` created.

Two packages can be built instead:

- `make deb` writes `dist/approval-gate_VERSION_ARCH.deb`.
- `make dist` writes `dist/approval-gate-VERSION-ARCH.tar.gz`. Unpack it, run `sudo ./install.sh`
  (it installs under `/usr/local`), then as your user
  `systemctl --user daemon-reload && systemctl --user enable --now approval-gate`.

The unit source is [contrib/approval-gate.service](contrib/approval-gate.service). It runs
`approval-gate serve` and restarts it on failure.

If you install the Python package yourself, ask for the `daemon` extra
(`approval-gate[daemon]`), which brings aiohttp. Without it only the client side works and
`approval-gate serve` exits with code 2.

## Use

```bash
approval-gate serve          # run in the foreground (the systemd user unit does this)
approval-gate open           # open the approval page with its access token
approval-gate status         # check that the daemon answers
approval-gate request KIND MESSAGE   # ask for approval from a script, print the reply as JSON
```

Open the page once with `approval-gate open` and allow notifications when it asks. If a request
arrives and no page can alert you (none open, or hidden without notification permission), the
daemon sends a desktop notification with `notify-send` and opens the page with `xdg-open`, at
most once every 30 seconds.

Each decision is logged to `$XDG_STATE_HOME/approval-gate/decisions.jsonl` (no preview text);
`$XDG_STATE_HOME` defaults to `~/.local/state`. The page's ledger shows the last 200 entries of
that log: approvals, denials, timeouts, requests whose client went away, and revocations. Grants
live in memory: restarting the daemon drops them, and you are asked again.

In the page, `1` to `9` approve the selected request with that scope, `D` denies it, `J` and `K`
move between requests (the arrow keys do too when a request has the focus), and `Escape` cancels
a high-risk approval that is waiting for its second press.

### Daemon settings

| Setting | Default | How to change it |
|---|---|---|
| HTTP port of the page | `8737` | `approval-gate serve --port N`, or `APPROVAL_GATE_PORT` |
| Unix socket for clients | `$XDG_RUNTIME_DIR/approval-gate/gate.sock` | `APPROVAL_GATE_SOCKET` |
| Desktop fallback (`notify-send`, `xdg-open`) | on | `approval-gate serve --no-desktop` |

A client must see the same `APPROVAL_GATE_SOCKET` as the daemon to reach it.

### Asking from a script

`approval-gate request` submits a request and waits for your decision. KIND is the request's
action: lower-case letters, digits, `.`, `_` and `-`, starting with a letter or digit, at most
64 characters (`[a-z0-9][a-z0-9._-]{0,63}`, for example `deploy`). MESSAGE is the reason shown
to you. The service name is `cli` unless `--service` says otherwise, so `risk.toml` can rate it.

```bash
approval-gate request deploy "Push release 1.2 to production" --risk high \
    --preview-file changes.txt --timeout 300
```

It prints one JSON line on stdout. When the gate answered, the line is the gate's reply, for
example
`{"v": 1, "decision": "approved", "via": "prompt", "scope": "once", "grant": null, "viewers": 1}`.
On an error the line is `{"error": {"code": "...", "message": "..."}}`, written by the command
itself. The code is one of the protocol's error codes (see [PROTOCOL.md](PROTOCOL.md)), or
`gate_unavailable` when the daemon cannot be reached; that last code is not part of the protocol.
The exit code is 0 approved, 1 denied, 3 timed out, 2 error.

Options:

| Option | Meaning |
|---|---|
| `--service NAME` | service name, default `cli` |
| `--resource TEXT` | what the request applies to, shown to you; default KIND |
| `--title TEXT` | title of the preview |
| `--preview TEXT`, `--preview-file PATH` | preview text; PATH `-` reads stdin. Truncated to 64 KiB. The two exclude each other. |
| `--timeout SECONDS` | how long to wait, default 120. Values outside 1 to 3600 are brought back into that range without a message. |
| `--risk low\|medium\|high` | raise the risk level (see below) |
| `--key KEY` | grant key: a live grant with this key approves at once |
| `--grant-for SECONDS` | also offer a timed grant for KEY, at most 86400 seconds. Needs `--key`. |

With `--key KEY --grant-for SECONDS`, later calls with the same `--key` are approved without
asking until the grant expires.

The command needs no token: it can only ask, and approving still takes the page. An agent can
therefore be allowed `approval-gate request` while `open`, `serve` and the token file stay denied.

### Risk levels

Each request is low, medium or high risk. The page colours it accordingly (teal, amber, red, with
an icon and the word as well), and a high-risk approval needs a second press to confirm. Set the
levels in `$XDG_CONFIG_HOME/approval-gate/risk.toml` (`$XDG_CONFIG_HOME` defaults to `~/.config`);
the daemon reads the file again when it changes:

```toml
default = "medium"                 # when no rule matches
[services.demo]
risk = "low"                       # every action of the service
actions.export = "high"            # an action rule beats the service level
[services."calendar.work"]         # quote a name that contains a dot
risk = "high"
```

Without the file, or with an invalid one, everything is medium. A client can ask for a higher
level than the file gives, never a lower one.

## Security model

- The HTTP server listens on 127.0.0.1 only. API calls need the per-run token in the
  `X-Gate-Token` header, a local `Host`, and for POST a same-origin `Origin` and a JSON body.
  These checks stop other web pages in your browser (CSRF, DNS rebinding).
- They do **not** stop a local process running as you that reads the token file
  (`$XDG_STATE_HOME/approval-gate/token`, mode 0600) and then calls the HTTP API. The model is
  cooperative: agent harnesses must deny their agent access to that file, to
  `approval-gate open` and `approval-gate serve`, and to the daemon's HTTP port (8737 unless
  you changed it).
- `approval-gate request` and the Unix socket are safe to leave to an agent: they can only
  submit a request and wait for your decision.
- Request text is untrusted. The page renders it as plain text only.

## Limitations

- Version 0.1.0, protocol version 1. Linux only.
- Grants are not persistent: a daemon restart drops them.
- The gate protects against web pages, not against a local process that holds the token. See
  the security model above.

## License

GPL-3.0-only. See [LICENSE](LICENSE).
