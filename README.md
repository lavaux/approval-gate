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
```

Open the page once with `approval-gate open` and allow notifications when it asks. If a request
arrives and no page can alert you (none open, or hidden without notification permission), the
daemon sends a desktop notification with `notify-send` and opens the page with `xdg-open`, at
most once every 30 seconds.

Each decision is logged to `~/.local/state/approval-gate/decisions.jsonl` (no preview text).
Grants live in memory: restarting the daemon drops them, and you are asked again.

## Security model

- The HTTP server listens on 127.0.0.1 only. API calls need the per-run token in the
  `X-Gate-Token` header, a local `Host`, and for POST a same-origin `Origin` and a JSON body.
  These checks stop other web pages in your browser (CSRF, DNS rebinding).
- They do **not** stop a local process running as you that reads the token file
  (`~/.local/state/approval-gate/token`, mode 0600). The model is cooperative: agent harnesses
  must deny their agent access to that file, to the `approval-gate` command and to the port.
  See the mcp-notmuch README for the deny rules per harness.
- Request text is untrusted. The page renders it as plain text only.
