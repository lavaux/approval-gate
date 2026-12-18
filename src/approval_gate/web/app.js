// approval-gate page. Every string from a request is untrusted: it only ever reaches the DOM
// through textContent (see h()). Never use innerHTML here.
"use strict";

const TOKEN_KEY = "approval-gate-token";

function readToken() {
  const m = /^#t=([A-Za-z0-9_-]+)$/.exec(location.hash);
  if (m) {
    sessionStorage.setItem(TOKEN_KEY, m[1]);
    history.replaceState(null, "", location.pathname);
    return m[1];
  }
  return sessionStorage.getItem(TOKEN_KEY);
}

const token = readToken();
let viewerId = null;
let lastPendingIds = new Set();
let lastState = null;

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "onclick") el.addEventListener("click", v);
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, String(v));
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function setStatus(text) {
  document.getElementById("status").textContent = text;
}

function showNotice(text) {
  const n = document.getElementById("notice");
  n.textContent = text;
  n.style.display = text ? "block" : "none";
}

async function api(path, body) {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Gate-Token": token },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    let msg = r.status + "";
    try { msg = (await r.json()).error || msg; } catch (_) { /* keep status */ }
    throw new Error(msg);
  }
  return r.json();
}

function notifyPermission() {
  return "Notification" in window ? Notification.permission : "denied";
}

async function reportViewer() {
  if (!viewerId) return;
  try {
    await api("/api/viewer", {
      viewer: viewerId,
      visible: document.visibilityState === "visible",
      notify: notifyPermission(),
    });
  } catch (_) { /* the stream will reconnect */ }
  const btn = document.getElementById("enable-notify");
  btn.hidden = notifyPermission() !== "default";
}

document.addEventListener("visibilitychange", reportViewer);
document.getElementById("enable-notify").addEventListener("click", async () => {
  if ("Notification" in window) await Notification.requestPermission();
  reportViewer();
});

function fmtLeft(seconds) {
  if (seconds <= 0) return "expired";
  const m = Math.floor(seconds / 60), s = Math.floor(seconds % 60);
  return m ? `${m} min ${s} s` : `${s} s`;
}

function serverNow() {
  const skew = lastState ? lastState.now - lastState.receivedAt : 0;
  return Date.now() / 1000 + skew;
}

async function decide(id, decision, scope, card) {
  for (const b of card.querySelectorAll("button")) b.disabled = true;
  try {
    await api("/api/decide", { request: id, decision, scope });
  } catch (e) {
    showNotice("Decision not recorded: " + e.message);
    for (const b of card.querySelectorAll("button")) b.disabled = false;
  }
}

function renderPending(list) {
  const root = document.getElementById("pending");
  root.replaceChildren();
  if (!list.length) {
    root.append(h("p", { class: "empty" }, "Nothing waiting."));
    return;
  }
  for (const p of list) {
    const card = h("section", { class: "card", "data-id": p.id });
    const countdown = h("span", { class: "countdown", "data-deadline": p.deadline });
    const buttons = p.scopes.map((s) =>
      h("button", { onclick: () => decide(p.id, "approve", s.id, card) }, s.label));
    buttons.push(h("button", { class: "deny", onclick: () => decide(p.id, "deny", null, card) }, "Deny"));
    card.append(
      h("dl", { class: "meta" },
        h("dt", {}, "Service"), h("dd", {}, p.service),
        h("dt", {}, "Action"), h("dd", {}, p.action),
        h("dt", {}, "Resource"), h("dd", {}, p.resource),
        h("dt", {}, "Reason"), h("dd", { class: "reason" }, p.reason)),
      p.preview.title ? h("div", { class: "preview-title" }, p.preview.title) : null,
      h("pre", {}, p.preview.text),
      h("div", { class: "actions" }, buttons, countdown),
    );
    root.append(card);
  }
}

function renderGrants(list) {
  const root = document.getElementById("grants");
  root.replaceChildren();
  if (!list.length) {
    root.append(h("p", { class: "empty" }, "None."));
    return;
  }
  for (const g of list) {
    const left = h("span", { class: "countdown", "data-deadline": g.expires_at });
    root.append(h("div", { class: "card grant" },
      h("span", {}, g.service), h("code", {}, g.key), left,
      h("button", {
        class: "deny",
        onclick: () => api("/api/revoke", { service: g.service, key: g.key })
          .catch((e) => showNotice("Revoke failed: " + e.message)),
      }, "Revoke")));
  }
}

function tick() {
  const now = serverNow();
  for (const el of document.querySelectorAll("[data-deadline]")) {
    el.textContent = fmtLeft(Number(el.dataset.deadline) - now);
  }
}
setInterval(tick, 1000);

function notifyNew(list) {
  const ids = new Set(list.map((p) => p.id));
  if (notifyPermission() === "granted") {
    for (const p of list) {
      if (lastPendingIds.has(p.id)) continue;
      const n = new Notification(`${p.service}: ${p.action}`, {
        body: p.reason.slice(0, 300),
        tag: p.id,
        requireInteraction: true,
      });
      n.onclick = () => { window.focus(); n.close(); };
    }
  }
  lastPendingIds = ids;
  document.title = list.length ? `(${list.length}) approval-gate` : "approval-gate";
}

function onEvent(name, data) {
  if (name === "hello") {
    viewerId = data.viewer;
    reportViewer();
  } else if (name === "state") {
    lastState = { now: data.now, receivedAt: Date.now() / 1000 };
    notifyNew(data.pending);
    renderPending(data.pending);
    renderGrants(data.grants);
    tick();
  }
}

// EventSource cannot send headers, and the token must not live in a cookie or the URL, so the
// stream is read with fetch.
async function stream() {
  const r = await fetch("/api/events", { headers: { "X-Gate-Token": token } });
  if (r.status === 403) throw Object.assign(new Error("forbidden"), { fatal: true });
  if (!r.ok || !r.body) throw new Error("stream failed: " + r.status);
  setStatus("connected");
  showNotice("");
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) throw new Error("stream closed");
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      let name = "message", data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) name = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) onEvent(name, JSON.parse(data));
    }
  }
}

async function run() {
  if (!token) {
    setStatus("no token");
    showNotice("Open this page with `approval-gate open` so it receives its access token.");
    return;
  }
  let delay = 1000;
  for (;;) {
    try {
      await stream();
      delay = 1000;
    } catch (e) {
      viewerId = null;
      if (e.fatal) {
        sessionStorage.removeItem(TOKEN_KEY);
        setStatus("token rejected");
        showNotice("The gate restarted or the token is wrong. Reopen the page with `approval-gate open`.");
        return;
      }
      setStatus("reconnecting…");
    }
    await new Promise((res) => setTimeout(res, delay));
    delay = Math.min(delay * 2, 15000);
  }
}

run();
