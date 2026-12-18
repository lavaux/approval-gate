# approval-gate protocol, version 1

This is the contract between the gate and its clients. Any change that an existing client would
not understand bumps `v`. The gate refuses a request whose `v` it does not know.

## Roles

- A **client** is a service that guards some data (for example an MCP server over a mail store).
  It submits a request, waits for the reply and, if approved, fetches the data itself.
- The **gate** shows pending requests to the user, notifies them, records the decision and keeps
  time-limited grants. It never sees or fetches the protected data, only the preview the client
  chose to show.
- The **user** decides in the approval page.

## Transport for clients

A Unix stream socket, by default `$XDG_RUNTIME_DIR/approval-gate/gate.sock`. The directory is
mode 0700, so only the user's own processes can connect. Messages are single-line JSON objects
terminated by `\n`, UTF-8. One operation per connection.

### `ping`

```json
{"op": "ping"}
```

Reply: `{"ok": true, "v": 1, "viewers": 1}`. `viewers` counts approval pages able to alert the
user (visible, or with notification permission granted).

### `submit`

```json
{"op": "submit", "timeout_s": 120, "request": { ... }}
```

The connection stays open until the decision. The reply is one line. If the reply carries a
new grant (`"via": "prompt"` and a non-null `grant`), the client must answer `{"op": "ack"}` on
the same connection within 5 seconds; the gate stores the grant only then. In every other case
the gate closes the connection after the reply. If the client closes the connection before the
decision, the gate drops the request from the page and creates no grant.

`timeout_s` is optional (default 120, range 1 to 3600). The gate enforces it: when it expires the
request leaves the page and the reply is `timed_out`. Clients should wait a few seconds longer
than `timeout_s` before giving up on the socket.

## Request

```json
{
  "v": 1,
  "service": "notmuch",
  "action": "read_body",
  "resource": "id:abc@example.org",
  "reason": "The user asked me to summarise the budget thread.",
  "preview": {"title": "Re: budget 2027", "text": "From: ...\n\nBody text shown to the user"},
  "match_keys": ["notmuch:msg:abc@example.org", "notmuch:thread:0000000000012345"],
  "scopes": [
    {"id": "message", "label": "This message, once", "ttl_s": 0},
    {"id": "thread", "label": "Whole thread, once", "ttl_s": 0},
    {"id": "thread-15m", "label": "This thread for 15 minutes",
     "ttl_s": 900, "grant_key": "notmuch:thread:0000000000012345"}
  ]
}
```

| Field | Type | Rule |
|---|---|---|
| `v` | int | must be `1` |
| `service` | string | `[a-z0-9][a-z0-9._-]{0,63}` |
| `action` | string | same pattern as `service` |
| `resource` | string | 1 to 512 characters, shown to the user |
| `reason` | string | 1 to 1024 characters, written by the agent, shown to the user |
| `preview.title` | string | 0 to 256 characters |
| `preview.text` | string | at most 65536 bytes in UTF-8; the client truncates, the gate rejects |
| `match_keys` | list of strings | 0 to 16 entries, each 1 to 256 characters |
| `scopes` | list | 1 to 8 entries, `id` unique within the request |
| `scopes[].id` | string | `[a-z0-9][a-z0-9._-]{0,63}`, returned in the reply |
| `scopes[].label` | string | 1 to 128 characters, the button text |
| `scopes[].ttl_s` | int | 0 (once, no grant stored) to 86400 |
| `scopes[].grant_key` | string | required when `ttl_s > 0`, 1 to 256 characters |
| `risk` | string | optional, `low`, `medium` or `high`: a hint that can only raise the level (see Risk) |

All text is untrusted: the page shows it as plain text and never interprets it as HTML.

Grants are keyed by `(service, grant_key)`. Before showing a request, the gate looks for a live
grant of the same service whose key is in `match_keys`. If one exists the request is approved at
once, without prompting, and the reply says `"via": "grant"`. Keys are opaque to the gate: their
meaning is the client's business. Use a different key namespace for each kind of data (for
example `notmuch:msg:` and `notmuch:att:`) so a grant for one kind never matches another.

## Risk

The gate gives every request a risk level, `low`, `medium` or `high`, and the page colours the
request by it. The level comes from the user's file `$XDG_CONFIG_HOME/approval-gate/risk.toml`
(default `~/.config/approval-gate/risk.toml`), read again when it changes:

```toml
default = "medium"                 # used when no rule matches; "medium" if absent
[services.demo]
risk = "low"                       # every action of the service
actions.export = "high"            # an action rule beats the service level
[services."calendar.work"]         # quote a name that contains a dot
risk = "high"
```

A missing or invalid file makes every request `medium`, with a warning in the daemon log. A
request's `risk` field raises the configured level and never lowers it: the client is the party
asking, so it cannot talk the user into less caution. Gates that predate this field ignore it.

## Reply

```json
{"v": 1, "decision": "approved", "via": "prompt", "scope": "thread-15m",
 "grant": {"service": "notmuch", "key": "notmuch:thread:0000000000012345",
           "expires_at": 1797600000.0},
 "viewers": 1}
```

| Field | Meaning |
|---|---|
| `decision` | `approved`, `denied` or `timed_out` |
| `via` | `prompt` (the user decided now) or `grant` (a live grant matched) |
| `scope` | the scope id the user chose, `null` unless approved via prompt |
| `grant` | the grant created or matched, `null` for a once scope or a refusal |
| `viewers` | as in `ping`, at the time of the reply |

Errors are one line too: `{"v": 1, "error": {"code": "invalid_request", "message": "..."}}`.
Codes: `invalid_request`, `unsupported_version`, `bad_op`.

## Transport for the approval page

HTTP on `127.0.0.1:8737` (configurable). `GET /` serves the page and carries no data. The page
is opened as `http://127.0.0.1:8737/#t=TOKEN`: the token sits in the URL fragment, which the
browser never sends to the server, and the page removes it from the address bar at load.

Every `/api/` call must carry:

- `X-Gate-Token: TOKEN`, the random token of the current daemon run;
- a `Host` header equal to `127.0.0.1:PORT` or `localhost:PORT`;
- for POST, an `Origin` header equal to `http://127.0.0.1:PORT` or `http://localhost:PORT`, and
  `Content-Type: application/json`.

| Endpoint | Purpose |
|---|---|
| `GET /api/events` | `text/event-stream`: `state` events with the full list of pending requests and grants, and a `ledger` event at connection and whenever the ledger changes |
| `GET /api/ledger?limit=N` | the newest ledger entries (at most 200), `{"version": n, "entries": [...]}` |
| `POST /api/viewer` | `{"viewer": id, "visible": bool, "notify": "granted"\|"default"\|"denied"}` |
| `POST /api/decide` | `{"request": id, "decision": "approve"\|"deny", "scope": scope_id}` |
| `POST /api/revoke` | `{"service": s, "key": k}` |

In `state`, each pending request carries `risk`, the gate's effective level (which replaces the
client's hint), and each grant carries the `risk` of the request that created it. The ledger is
the tail of the audit log, newest first: `decision` and `revoke` records as written there, a
decision whose grant was stored after the client's ack carrying `"grant_stored": true`.

These checks stop a web page in the browser from forging decisions. They do not stop a local
process that has read the token, which is why the token file is mode 0600 and why agent harnesses
should deny access to it.

## Desktop fallback

When a request arrives and no viewer can alert the user, the gate runs `notify-send` with the
service, action and reason (never the preview), and `xdg-open` on the page URL, at most once per
30 seconds.

## Audit

Each decision is appended as one JSON line to `~/.local/state/approval-gate/decisions.jsonl`:
`event: "decision"`, id, time, service, action, resource, reason, risk, decision (`approved`,
`denied`, `timed_out` or `cancelled` when the client left), via, scope, grant key. A grant stored
after the client's ack adds `event: "grant_stored"` with the decision's id; a revocation adds
`event: "revoke"`. Preview text is never written.
