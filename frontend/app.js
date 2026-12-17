// UniReserve thin web client: OIDC authorization code + PKCE against the SSO, then REST calls.
"use strict";

const SSO = "http://localhost:8081/realms/unireserve/protocol/openid-connect";
const CLIENT_ID = "unireserve-web";
const API = "/api/v1";
const REDIRECT_URI = location.origin + "/";

const $ = (sel) => document.querySelector(sel);
const state = { me: null, nodes: [], selected: null };

// ---------------------------------------------------------------- auth (PKCE)

const b64url = (bytes) =>
  btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

const randomString = () => b64url(crypto.getRandomValues(new Uint8Array(32)));

async function login() {
  const verifier = randomString();
  const oauthState = randomString();
  const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
  sessionStorage.setItem("pkce", JSON.stringify({ verifier, oauthState }));
  const params = new URLSearchParams({
    client_id: CLIENT_ID, response_type: "code", scope: "openid",
    redirect_uri: REDIRECT_URI, state: oauthState,
    code_challenge: challenge, code_challenge_method: "S256",
  });
  location.assign(`${SSO}/auth?${params}`);
}

async function handleRedirect() {
  const params = new URLSearchParams(location.search);
  if (!params.has("code")) return;
  const saved = JSON.parse(sessionStorage.getItem("pkce") || "{}");
  history.replaceState(null, "", "/");
  if (params.get("state") !== saved.oauthState) throw new Error("Login state mismatch");
  const res = await fetch(`${SSO}/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code", client_id: CLIENT_ID, code: params.get("code"),
      redirect_uri: REDIRECT_URI, code_verifier: saved.verifier,
    }),
  });
  if (!res.ok) throw new Error("Login failed");
  const tokens = await res.json();
  sessionStorage.setItem("tokens", JSON.stringify(tokens));
  sessionStorage.removeItem("pkce");
}

function logout() {
  const tokens = JSON.parse(sessionStorage.getItem("tokens") || "{}");
  sessionStorage.clear();
  const params = new URLSearchParams({ post_logout_redirect_uri: REDIRECT_URI, client_id: CLIENT_ID });
  if (tokens.id_token) params.set("id_token_hint", tokens.id_token);
  location.assign(`${SSO}/logout?${params}`);
}

const accessToken = () => JSON.parse(sessionStorage.getItem("tokens") || "{}").access_token;

// ---------------------------------------------------------------- API

async function api(path, { method = "GET", body, headers = {} } = {}) {
  const res = await fetch(API + path, {
    method,
    headers: {
      Authorization: `Bearer ${accessToken()}`,
      ...(body ? { "Content-Type": "application/json" } : {}),
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) {
    sessionStorage.removeItem("tokens");
    render();
    throw new Error("Session expired, please sign in again");
  }
  const data = res.status === 204 ? null : await res.json();
  if (!res.ok) {
    const err = new Error(`${data.code}: ${data.detail || data.title}`);
    err.problem = data;
    throw err;
  }
  return data;
}

// ---------------------------------------------------------------- helpers

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const fmt = (iso) => new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
const fmtTime = (iso) => new Date(iso).toLocaleTimeString([], { timeStyle: "short" });
const nodeName = (id) => state.nodes.find((n) => n.id === id)?.name ?? id.slice(0, 8);

function show(text, kind = "info") {
  const box = $("#message");
  box.textContent = text;
  box.className = kind;
  box.hidden = false;
  clearTimeout(show.timer);
  show.timer = setTimeout(() => (box.hidden = true), 8000);
}

async function guarded(fn) {
  try {
    await fn();
  } catch (e) {
    show(e.message, "error");
  }
}

// ---------------------------------------------------------------- views

async function loadNodes() {
  state.nodes = (await api("/resources?limit=100")).items;
  $("#nodes tbody").innerHTML = state.nodes.map((n) => `
    <tr>
      <td>${esc(n.name)}<div class="hint">${esc(n.location)}</div></td>
      <td>${esc(n.category)}</td>
      <td>${esc(n.gpuModel)} ${n.gpuMemoryGb ? `(${n.gpuMemoryGb} GB)` : ""}</td>
      <td>${n.capacity}</td>
      <td>${n.policy.requiresApproval ? "approval" : "instant"}${n.policy.requiredCertificationTypeId ? ", onboarding" : ""}
          · max ${n.policy.maxDurationMinutes / 60} h</td>
      <td><button data-node="${n.id}">Select</button></td>
    </tr>`).join("");
}

function dayRange() {
  const day = $("#day").value;
  const from = new Date(`${day}T00:00`);
  const to = new Date(from.getTime() + 24 * 3600 * 1000);
  return { from, to };
}

async function loadAvailability() {
  const node = state.selected;
  const { from, to } = dayRange();
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString() });
  const data = await api(`/resources/${node.id}/availability?${q}`);
  $("#availability tbody").innerHTML = data.intervals.map((i) => `
    <tr class="${i.remainingCapacity === 0 ? "full" : ""}">
      <td>${fmtTime(i.start)}</td><td>${fmtTime(i.end)}</td>
      <td>${i.maintenance ? "maintenance" : `${i.remainingCapacity} / ${data.capacity}`}</td>
    </tr>`).join("");
  const options = [];
  for (let t = from.getTime(); t < to.getTime(); t += 15 * 60 * 1000) {
    const d = new Date(t);
    options.push(`<option value="${d.toISOString()}">${fmtTime(d.toISOString())}</option>`);
  }
  const previous = $("#start-time").value;
  $("#start-time").innerHTML = options.join("");
  if (previous) $("#start-time").value = previous;
}

async function selectNode(id) {
  state.selected = state.nodes.find((n) => n.id === id);
  $("#node-name").textContent = state.selected.name;
  $("#quantity").max = state.selected.capacity;
  $("#node-detail").hidden = false;
  await loadAvailability();
}

async function loadBookings() {
  const page = await api("/bookings?limit=100");
  $("#bookings tbody").innerHTML = page.items.map((b) => `
    <tr>
      <td>${esc(nodeName(b.resourceId))}</td>
      <td>${fmt(b.start)} – ${fmtTime(b.end)}</td>
      <td>${b.quantity}</td>
      <td><span class="state ${b.state}">${b.state}</span>${b.lateCancellation ? " (late)" : ""}</td>
      <td>${["PENDING", "CONFIRMED"].includes(b.state)
        ? `<button data-cancel="${b.id}">Cancel</button>` : ""}</td>
    </tr>`).join("") || `<tr><td colspan="5" class="hint">No bookings yet.</td></tr>`;
}

async function loadQuota() {
  const quota = await api("/users/me/quota");
  $("#quota").innerHTML = quota.map((q) =>
    `<li><b>${esc(q.category)}</b>: ${q.usedHours} of ${q.limitHours} GPU-hours used (${q.week})</li>`,
  ).join("") || `<li class="hint">No quota rules apply to you.</li>`;
}

async function loadQueue() {
  const isManager = state.me.scopedRoles.some((r) => r.role === "RESOURCE_MANAGER");
  $("#approvals").hidden = !isManager;
  if (!isManager) return;
  const page = await api("/approval-queue");
  $("#queue tbody").innerHTML = page.items.map((b) => `
    <tr>
      <td>${esc(nodeName(b.resourceId))}</td>
      <td>${fmt(b.start)} – ${fmtTime(b.end)}</td>
      <td>${b.quantity}</td>
      <td>${esc(b.userId.slice(0, 8))}…</td>
      <td><button data-approve="${b.id}">Approve</button>
          <button data-reject="${b.id}" class="secondary">Reject</button></td>
    </tr>`).join("") || `<tr><td colspan="5" class="hint">Nothing to decide.</td></tr>`;
}

async function refresh() {
  await Promise.all([loadBookings(), loadQuota(), loadQueue()]);
  if (state.selected) await loadAvailability();
}

async function render() {
  const signedIn = Boolean(accessToken());
  $("#signed-out").hidden = signedIn;
  $("#app").hidden = !signedIn;
  if (!signedIn) {
    $("#session").innerHTML = "";
    return;
  }
  state.me = await api("/users/me");
  const roles = [state.me.baseRole, ...state.me.scopedRoles.map((r) => r.role)].join(", ");
  $("#session").innerHTML =
    `${esc(state.me.displayName)} <span class="hint">(${esc(roles)})</span> <button id="logout" class="secondary">Sign out</button>`;
  $("#logout").onclick = logout;
  await loadNodes();
  await refresh();
}

// ---------------------------------------------------------------- events

document.addEventListener("click", (e) => {
  const t = e.target;
  if (t.dataset.node) guarded(() => selectNode(t.dataset.node));
  if (t.dataset.cancel) guarded(async () => {
    await api(`/bookings/${t.dataset.cancel}/cancel`, { method: "POST", body: {} });
    show("Booking cancelled.");
    await refresh();
  });
  if (t.dataset.approve) guarded(async () => {
    await api(`/bookings/${t.dataset.approve}/approve`, { method: "POST", body: {} });
    show("Booking approved.");
    await refresh();
  });
  if (t.dataset.reject) guarded(async () => {
    const reason = prompt("Reason for rejecting this request:");
    if (!reason) return;
    await api(`/bookings/${t.dataset.reject}/reject`, { method: "POST", body: { reason } });
    show("Booking rejected.");
    await refresh();
  });
});

$("#login").onclick = login;
$("#day").onchange = () => guarded(loadAvailability);
$("#book-form").onsubmit = (e) => {
  e.preventDefault();
  guarded(async () => {
    const start = new Date($("#start-time").value);
    const end = new Date(start.getTime() + Number($("#duration").value) * 60 * 1000);
    const booking = await api("/bookings", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: {
        resourceId: state.selected.id,
        start: start.toISOString(),
        end: end.toISOString(),
        quantity: Number($("#quantity").value),
        purpose: $("#purpose").value || undefined,
      },
    });
    show(`Booking ${booking.state === "PENDING" ? "requested (waiting for approval)" : "confirmed"}.`);
    await refresh();
  });
};

(async () => {
  $("#day").valueAsDate = new Date(Date.now() + 24 * 3600 * 1000);
  await guarded(handleRedirect);
  await guarded(render);
})();
