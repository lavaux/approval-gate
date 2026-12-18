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
let ledgerEntries = [];
const ledgerFilter = { outcome: "all", service: "" };
const LEDGER_PAGE = 25;
let ledgerShown = LEDGER_PAGE;
let selectedId = null;
const ARM_MS = 4000;

// ------------------------------------------------------------------ DOM helpers

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  setAttrs(el, attrs);
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function setAttrs(el, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "onclick") el.addEventListener("click", v);
    else if (k === "hue") el.style.setProperty("--h", String(v));
    else if (k === "dl") el.style.setProperty("--dl", `${v}%`);
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, String(v));
  }
}

const SVG_NS = "http://www.w3.org/2000/svg";

function icon(name) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "i");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}

// ------------------------------------------------------------------ risk and service colour

const RISK = {
  low: { hue: 185, spread: 24, label: "Low risk" },
  medium: { hue: 76, spread: 16, label: "Medium risk" },
  high: { hue: 18, spread: 12, label: "High risk" },
};

function riskOf(level) {
  return RISK[level] || RISK.medium;
}

// The hue sits inside the risk band. A hash of the service name picks one of four hue steps
// across the band and one of three lightness steps, so two services of the same risk rarely
// share a colour, and a service keeps its colour from one visit to the next. The colour is a
// hint only: the name is always printed next to it.
function serviceTone(service, level) {
  let x = 2166136261;
  for (const ch of service) x = Math.imul(x ^ ch.codePointAt(0), 16777619);
  x >>>= 0;
  const r = riskOf(level);
  return { hue: r.hue + r.spread * ((x % 4) * 2 / 3 - 1), dl: [-7, 0, 7][(x >>> 2) % 3] };
}

function tone(service, level) {
  const t = serviceTone(service, level);
  return { hue: t.hue, dl: t.dl };
}

function chip(service, level, small) {
  return h("span", { class: "chip tone" + (small ? " sm" : ""), ...tone(service, level),
                     "aria-hidden": "true" }, service.slice(0, 1));
}

function riskBadge(level) {
  const r = riskOf(level);
  return h("span", { class: "risk" }, icon(RISK[level] ? level : "medium"), r.label);
}

// ------------------------------------------------------------------ status and API

function setStatus(state, text) {
  document.getElementById("status").dataset.state = state;
  document.getElementById("status-text").textContent = text;
}

function showNotice(text) {
  const n = document.getElementById("notice");
  n.replaceChildren();
  if (text) n.append(icon("medium"), h("span", {}, text));
  n.hidden = !text;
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
  document.getElementById("enable-notify").hidden = notifyPermission() !== "default";
}

document.addEventListener("visibilitychange", reportViewer);
document.getElementById("enable-notify").addEventListener("click", async () => {
  if ("Notification" in window) await Notification.requestPermission();
  reportViewer();
});

// ------------------------------------------------------------------ time

function fmtLeft(seconds) {
  if (seconds <= 0) return "expired";
  const hr = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = Math.floor(seconds % 60);
  if (hr) return `${hr} h ${m} min`;
  return m ? `${m} min ${String(s).padStart(2, "0")} s` : `${s} s`;
}

function fmtTtl(ttl) {
  if (ttl >= 3600) return `${+(ttl / 3600).toFixed(1)} h`;
  if (ttl >= 60) return `${Math.round(ttl / 60)} min`;
  return `${ttl} s`;
}

const timeFmt = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
const dayFmt = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });

function fmtWhen(t) {
  const d = new Date(t * 1000);
  const today = new Date().toDateString() === d.toDateString();
  return today ? timeFmt.format(d) : `${dayFmt.format(d)} ${timeFmt.format(d)}`;
}

function serverNow() {
  const skew = lastState ? lastState.now - lastState.receivedAt : 0;
  return Date.now() / 1000 + skew;
}

// ------------------------------------------------------------------ pending requests

async function decide(id, decision, scope, card) {
  for (const b of card.querySelectorAll("button")) b.disabled = true;
  try {
    await api("/api/decide", { request: id, decision, scope });
  } catch (e) {
    showNotice("Decision not recorded: " + e.message);
    for (const b of card.querySelectorAll("button")) b.disabled = false;
  }
}

// A high-risk approval takes two presses: the first arms the button, the second confirms.
function approve(p, s, btn, card) {
  if (p.risk !== "high" || btn.classList.contains("armed")) {
    decide(p.id, "approve", s.id, card);
    return;
  }
  disarm(card);
  btn.classList.add("armed");
  btn.querySelector("use").setAttribute("href", "#i-high");
  btn.querySelector(".label").textContent = `Press ${btn.dataset.key} again: ${s.label}`;
  btn.dataset.timer = String(setTimeout(() => disarm(card), ARM_MS));
}

function disarm(card) {
  for (const b of card.querySelectorAll(".armed")) {
    clearTimeout(Number(b.dataset.timer));
    b.classList.remove("armed");
    b.querySelector("use").setAttribute("href", "#i-" + b.dataset.icon);
    b.querySelector(".label").textContent = b.dataset.label;
  }
}

function pendingCard(p) {
  const level = RISK[p.risk] ? p.risk : "medium";
  const card = h("article", { class: "req tone new", "data-id": p.id, "data-risk": level,
                              ...tone(p.service, level), tabindex: "-1",
                              "aria-label": `${p.service} ${p.action}, ${riskOf(level).label}` });
  card.addEventListener("focusin", () => select(p.id, false));
  card.addEventListener("click", () => select(p.id, false));

  // The safest choice is the most prominent: a once scope is solid, a lasting grant is outlined.
  const scopes = p.scopes.map((s, i) => {
    const lasting = s.ttl_s > 0;
    const btn = h("button", { type: "button", class: "btn" + (lasting ? "" : " primary"),
                              "data-scope": s.id, "data-label": s.label, "data-key": i + 1,
                              "data-icon": lasting ? "timer" : "once",
                              title: lasting ? null : "Approve this request only" },
      icon(lasting ? "timer" : "once"), h("span", { class: "label" }, s.label),
      lasting ? h("span", { class: "tag" }, fmtTtl(s.ttl_s)) : null,
      i < 9 ? h("kbd", {}, String(i + 1)) : null);
    btn.addEventListener("click", (ev) => { ev.stopPropagation(); approve(p, s, btn, card); });
    return btn;
  });
  const deny = h("button", { type: "button", class: "btn deny", "data-deny": "1" },
    icon("x"), h("span", { class: "label" }, "Deny"), h("kbd", {}, "D"));
  deny.addEventListener("click", (ev) => { ev.stopPropagation(); decide(p.id, "deny", null, card); });

  // What a lasting scope lets through is printed, not hidden in a tooltip.
  const lasting = p.scopes.map((s, i) => [s, i]).filter(([s]) => s.ttl_s > 0);
  const grantsNote = lasting.length ? h("div", { class: "grants-note" }, lasting.map(([s, i]) =>
    h("span", {}, `${i < 9 ? i + 1 : s.label}: later requests matching `, h("code", {}, s.grant_key),
      ` pass without asking for ${fmtTtl(s.ttl_s)}`))) : null;

  const preview = h("div", { class: "preview" },
    p.preview.title ? h("div", { class: "preview-title" }, p.preview.title) : null,
    p.preview.text ? h("pre", {}, p.preview.text) : h("div", { class: "preview-empty" }, "No preview"));

  card.append(
    h("header", { class: "req-head" },
      h("div", { class: "who" }, chip(p.service, level),
        h("span", {}, h("b", {}, p.service), " ", h("span", { class: "act" }, p.action))),
      riskBadge(level),
      h("span", { class: "left", "data-deadline": p.deadline }, icon("clock"), h("span", { class: "t" }))),
    h("div", { class: "req-body" },
      h("p", { class: "warn" }, icon("high"), "High risk: each approval asks you to press twice."),
      h("p", { class: "reason" }, p.reason),
      h("p", { class: "resource" }, icon("doc"), h("code", {}, p.resource)),
      preview,
      h("div", { class: "actions" }, scopes, deny),
      grantsNote,
      h("div", { class: "hint" },
        h("span", {}, h("kbd", {}, "1"),
          p.scopes.length > 1 ? ["–", h("kbd", {}, String(Math.min(p.scopes.length, 9)))] : null, " approve"),
        h("span", {}, h("kbd", {}, "D"), " deny"),
        h("span", {}, h("kbd", {}, "J"), " ", h("kbd", {}, "K"), " move"))),
  );
  setTimeout(() => card.classList.remove("new"), 400);
  return card;
}

function renderPending(list) {
  const root = document.getElementById("pending");
  document.getElementById("pending-count").textContent = list.length ? String(list.length) : "";
  if (!list.length) {
    root.replaceChildren(h("div", { class: "idle" }, icon("inbox"),
      h("p", {}, h("strong", {}, "Nothing waiting."),
        "Requests from your agents appear here, with a notification if you enabled them.")));
    selectedId = null;
    return;
  }
  // Keyed update: existing cards keep their focus and armed buttons across state events.
  const have = new Map([...root.querySelectorAll(".req")].map((el) => [el.dataset.id, el]));
  const cards = list.map((p) => have.get(p.id) || pendingCard(p));
  root.replaceChildren(...cards);
  if (!list.some((p) => p.id === selectedId)) select(list[0].id, false);
  else select(selectedId, false);
}

function select(id, focus) {
  selectedId = id;
  for (const el of document.querySelectorAll("#pending .req")) {
    const on = el.dataset.id === id;
    el.classList.toggle("selected", on);
    if (on && focus) { el.focus({ preventScroll: true }); el.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
  }
}

function selectedCard() {
  return selectedId ? document.querySelector(`#pending .req[data-id="${CSS.escape(selectedId)}"]`) : null;
}

document.addEventListener("keydown", (ev) => {
  if (ev.ctrlKey || ev.metaKey || ev.altKey || ev.repeat) return;
  if (ev.target.closest && ev.target.closest("select, input, textarea")) return;
  const cards = [...document.querySelectorAll("#pending .req")];
  const card = selectedCard();
  if (!cards.length || !card) return;
  const i = cards.indexOf(card);
  const key = ev.key.toLowerCase();
  if (key === "j" || key === "arrowdown" && ev.target === card) {
    select(cards[Math.min(i + 1, cards.length - 1)].dataset.id, true);
  } else if (key === "k" || key === "arrowup" && ev.target === card) {
    select(cards[Math.max(i - 1, 0)].dataset.id, true);
  } else if (key === "d") {
    card.querySelector("[data-deny]").click();
  } else if (key === "escape") {
    disarm(card);
  } else if (/^[1-9]$/.test(key)) {
    const btn = card.querySelectorAll("[data-scope]")[Number(key) - 1];
    if (!btn) return;
    btn.focus({ preventScroll: true });
    btn.click();
  } else {
    return;
  }
  ev.preventDefault();
});

// ------------------------------------------------------------------ grants

function renderGrants(list) {
  const root = document.getElementById("grants");
  document.getElementById("grants-count").textContent = list.length ? String(list.length) : "";
  if (!list.length) {
    root.replaceChildren(h("p", { class: "muted-line" },
      "None. A scope with a duration lets later requests through without asking until it ends."));
    return;
  }
  root.replaceChildren(h("div", { class: "rows" }, list.map((g) => {
    const level = RISK[g.risk] ? g.risk : "medium";
    return h("div", { class: "grant tone", ...tone(g.service, level) },
      chip(g.service, level, true),
      h("div", { class: "what" }, h("b", {}, g.service), h("code", {}, g.key)),
      h("span", { class: "left", "data-deadline": g.expires_at }, icon("timer"), h("span", { class: "t" })),
      h("button", {
        type: "button", class: "btn quiet",
        onclick: () => api("/api/revoke", { service: g.service, key: g.key })
          .catch((e) => showNotice("Revoke failed: " + e.message)),
      }, icon("revoke"), "Revoke"));
  })));
}

// ------------------------------------------------------------------ ledger

const OUTCOME = {
  approved: { icon: "check", label: "Approved" },
  denied: { icon: "x", label: "Denied" },
  timed_out: { icon: "clock", label: "Timed out" },
  cancelled: { icon: "unplug", label: "Cancelled" },
  revoked: { icon: "revoke", label: "Revoked" },
};

function outcomeOf(e) {
  return e.event === "revoke" ? "revoked" : e.decision;
}

function matchesFilter(e) {
  const o = outcomeOf(e);
  if (ledgerFilter.service && e.service !== ledgerFilter.service) return false;
  if (ledgerFilter.outcome === "all") return true;
  if (ledgerFilter.outcome === "lapsed") return o === "timed_out" || o === "cancelled";
  if (ledgerFilter.outcome === "revoked") return o === "revoked";
  return o === ledgerFilter.outcome;
}

function ledgerRow(e) {
  const o = outcomeOf(e);
  const out = OUTCOME[o] || { icon: "doc", label: String(o) };
  const level = RISK[e.risk] ? e.risk : "medium";
  const tags = [];
  if (e.via === "grant") tags.push(h("span", { class: "tag" }, icon("key"), "by grant"));
  if (e.scope) tags.push(h("span", { class: "tag" }, "scope ", e.scope));
  if (e.grant_key && e.via === "prompt" && !e.grant_stored) {
    tags.push(h("span", { class: "tag", title: "The client never acknowledged, so no grant was stored" }, "grant not stored"));
  }
  const detail = e.event === "revoke"
    ? h("td", { class: "detail" }, "Grant ", h("code", {}, e.grant_key || ""))
    : h("td", { class: "detail" },
        h("div", {}, h("b", {}, e.action || ""), " ", h("code", {}, e.resource || ""), tags),
        e.reason ? h("div", { class: "sub" }, e.reason) : null);
  return h("tr", {},
    h("td", { class: "when" }, typeof e.time === "number" ? fmtWhen(e.time) : ""),
    h("td", {}, h("span", { class: "outcome", "data-o": o }, icon(out.icon), out.label)),
    h("td", {}, h("span", { class: "svc tone", ...tone(e.service || "?", level) },
      chip(e.service || "?", level, true), e.service || "",
      h("span", { class: "risk" }, icon(level), level))),
    detail);
}

function renderLedger() {
  const root = document.getElementById("ledger");
  const services = [...new Set(ledgerEntries.map((e) => e.service).filter(Boolean))].sort();
  const sel = document.getElementById("ledger-service");
  const current = sel.value;
  sel.replaceChildren(h("option", { value: "" }, "All services"),
    ...services.map((s) => h("option", { value: s }, s)));
  sel.value = services.includes(current) ? current : "";
  ledgerFilter.service = sel.value;

  const rows = ledgerEntries.filter(matchesFilter);
  document.getElementById("ledger-count").textContent =
    ledgerEntries.length ? `${rows.length} of ${ledgerEntries.length}` : "";
  if (!rows.length) {
    root.replaceChildren(h("p", { class: "muted-line" }, ledgerEntries.length
      ? "No entry matches these filters."
      : "No decisions yet. Every approval, denial, timeout and revocation is listed here."));
    return;
  }
  const more = rows.length > ledgerShown
    ? h("button", { type: "button", class: "btn quiet more",
                    onclick: () => { ledgerShown += LEDGER_PAGE * 4; renderLedger(); } },
        `Show ${Math.min(rows.length - ledgerShown, LEDGER_PAGE * 4)} more`)
    : null;
  root.replaceChildren(h("table", { class: "ledger" },
    h("thead", {}, h("tr", {}, h("th", {}, "Time"), h("th", {}, "Outcome"), h("th", {}, "Service"), h("th", {}, "Request"))),
    h("tbody", {}, rows.slice(0, ledgerShown).map(ledgerRow))), more);
}

document.getElementById("ledger-outcome").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-o]");
  if (!b) return;
  ledgerFilter.outcome = b.dataset.o;
  ledgerShown = LEDGER_PAGE;
  for (const x of ev.currentTarget.querySelectorAll("button")) x.setAttribute("aria-pressed", String(x === b));
  renderLedger();
});
document.getElementById("ledger-service").addEventListener("change", (ev) => {
  ledgerFilter.service = ev.target.value;
  ledgerShown = LEDGER_PAGE;
  renderLedger();
});

// ------------------------------------------------------------------ ticking, title, favicon

function tick() {
  const now = serverNow();
  for (const el of document.querySelectorAll("[data-deadline]")) {
    const left = Number(el.dataset.deadline) - now;
    el.querySelector(".t").textContent = fmtLeft(left);
    el.classList.toggle("soon", left < 20 && el.closest(".req") !== null);
  }
}
setInterval(tick, 1000);

// The favicon is built from fixed strings only: a dot in the colour of the highest pending risk.
const FAVICON_FILL = { low: "%2314a3a3", medium: "%23d99a1e", high: "%23d6453a" };

function setFavicon(list) {
  const order = ["low", "medium", "high"];
  const top = list.reduce((acc, p) => (order.indexOf(p.risk) > order.indexOf(acc) ? p.risk : acc), null);
  const fill = top ? FAVICON_FILL[top] : "%238a8f98";
  const ring = top ? "" : "fill-opacity='0.35'";
  document.getElementById("favicon").href =
    `data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><circle cx='8' cy='8' r='6.5' fill='${fill}' ${ring}/></svg>`;
}

function notifyNew(list) {
  const ids = new Set(list.map((p) => p.id));
  if (notifyPermission() === "granted") {
    for (const p of list) {
      if (lastPendingIds.has(p.id)) continue;
      const n = new Notification(`${p.service}: ${p.action} (${riskOf(p.risk).label.toLowerCase()})`, {
        body: p.reason.slice(0, 300),
        tag: p.id,
        requireInteraction: true,
      });
      n.onclick = () => { window.focus(); select(p.id, true); n.close(); };
    }
  }
  lastPendingIds = ids;
  document.title = list.length ? `(${list.length}) approval-gate` : "approval-gate";
  setFavicon(list);
}

// ------------------------------------------------------------------ event stream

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
  } else if (name === "ledger") {
    ledgerEntries = data.entries;
    renderLedger();
  }
}

// EventSource cannot send headers, and the token must not live in a cookie or the URL, so the
// stream is read with fetch.
async function stream() {
  const r = await fetch("/api/events", { headers: { "X-Gate-Token": token } });
  if (r.status === 403) throw Object.assign(new Error("forbidden"), { fatal: true });
  if (!r.ok || !r.body) throw new Error("stream failed: " + r.status);
  setStatus("connected", "connected");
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
  setFavicon([]);
  if (!token) {
    setStatus("lost", "no token");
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
        setStatus("lost", "token rejected");
        showNotice("The gate restarted or the token is wrong. Reopen the page with `approval-gate open`.");
        return;
      }
      setStatus("lost", "reconnecting…");
    }
    await new Promise((res) => setTimeout(res, delay));
    delay = Math.min(delay * 2, 15000);
  }
}

run();
