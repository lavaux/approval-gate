# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
One user, the owner of the workstation. The approval page stays open in a pinned browser tab.
AI agents (MCP servers over mail and other private data) send requests now and then while the
user works on something else. The job: read why the agent wants the data, look at the preview,
and approve with a scope, or deny.

## Product Purpose
A local daemon that lets services ask the user for permission. A service submits a request over
a Unix socket, the user decides in a page on 127.0.0.1, and the service gets a decision and
possibly a time-limited grant. The gate never fetches the protected data itself. Success: no
agent reads private data the user did not approve, and routine approvals cost a glance and a click.

## Positioning
A single gate for every service, run locally, with no service-specific code. Clients describe
their request and their scopes; the gate decides nothing on its own except to match live grants.

## Operating Context
Linux desktop, Firefox or Chromium, systemd user unit, notify-send as a fallback when no page
can alert the user. The page sits next to a terminal running Claude Code or similar agents.

## Capabilities and Constraints
- Pending requests with service, action, resource, reason, preview and 1 to 8 scope buttons.
- Live grants with revoke. An audit log of decisions (`decisions.jsonl`) that never stores preview text.
- A ledger of all outcomes (the tail of the audit log), an inline SVG icon set, and a colour per
  service whose hue comes from a risk level (low, medium, high) set in the user's `risk.toml`.
- The CSP is `default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' data:`. No external fonts,
  no CDN, no build step: plain `index.html` and `app.js`.
- All request text is untrusted and reaches the DOM through `textContent` only.
- Terms: service, action, resource, reason, preview, scope, grant, ledger, risk.

## Product Principles
- Friction scales with risk: low-risk requests are quick to approve, high-risk ones slow the user down.
- The gate tells the truth about what will happen: scope, duration and the grant key are always shown.
- Text from a client is never trusted for meaning: colour, icon and risk come from the gate.
- Quiet when idle, unmissable when something is waiting.

## Accessibility & Inclusion
- Keyboard first: every decision can be made without a mouse.
- Colour-blind safe: risk and outcome are never shown by hue alone (icon and word as well).
