# approval-gate

A small local daemon that lets tools ask you for permission. A service (for example the
`mcp-notmuch` MCP server) submits a request over a Unix socket: what it wants, why, and a preview
of what would be released. You decide in a browser page on `127.0.0.1`, which notifies you. The
service gets back the decision and, if you chose a time-limited scope, a grant that covers later
matching requests. The gate never touches the protected data itself.

The wire protocol is in [PROTOCOL.md](PROTOCOL.md).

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

Each decision is logged to `~/.local/state/approval-gate/decisions.jsonl` (no preview text).
The page's ledger shows the last 200 entries of that log: approvals, denials, timeouts, requests
whose client went away, and revocations. Grants live in memory: restarting the daemon drops them,
and you are asked again.

In the page, `1` to `9` approve the selected request with that scope, `D` denies it, `J` and `K`
move between requests.

### Asking from a script

`approval-gate request` submits a request and waits for your decision. KIND is the request's
action (`[a-z0-9][a-z0-9._-]*`, for example `deploy`), MESSAGE is the reason shown to you. The
service is `cli` unless `--service` says otherwise, so `risk.toml` can rate it.

```bash
approval-gate request deploy "Push release 1.2 to production" --risk high \
    --preview-file changes.txt --timeout 300
```

It prints one JSON line on stdout, the gate's reply, for example
`{"v": 1, "decision": "approved", "via": "prompt", "scope": "once", "grant": null, "viewers": 1}`,
or `{"error": {"code": "gate_unavailable", "message": "..."}}`. The exit code is 0 approved,
1 denied, 3 timed out, 2 error. Other options: `--resource`, `--title`, `--preview TEXT` or
`--preview-file PATH` (`-` for stdin, truncated to 64 KiB), and `--key KEY --grant-for SECONDS`
to offer a timed grant: later calls with the same `--key` are approved without asking until it
expires.

The command needs no token: it can only ask, and approving still takes the page. An agent can
therefore be allowed `approval-gate request` while `open`, `serve` and the token file stay denied.

### Risk levels

Each request is low, medium or high risk. The page colours it accordingly (teal, amber, red, with
an icon and the word as well), and a high-risk approval needs a second press to confirm. Set the
levels in `~/.config/approval-gate/risk.toml`; the daemon reads the file again when it changes:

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
  (`~/.local/state/approval-gate/token`, mode 0600). The model is cooperative: agent harnesses
  must deny their agent access to that file, to the `approval-gate` command and to the port.
  See the mcp-notmuch README for the deny rules per harness.
- Request text is untrusted. The page renders it as plain text only.
