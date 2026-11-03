// ============================================================
//  POSTCRAFT — Interface
//  Hash-routed single page: #/home, #/settings, #/settings/<group>,
//  #/setup. Forms are built from the settings list the server sends,
//  so a new setting appears here without changing this file.
// ============================================================
"use strict";

const view = document.getElementById("view");
const state = { status: null, settings: null, wizStep: 0 };

const GROUPS = {
  brand:    { title: "Brand profile", icon: "drop",
              intro: "How Postcraft writes about you. These details go into every caption." },
  ai:       { title: "AI providers", icon: "key",
              intro: "Postcraft reads your designs with AI and tries each provider in turn, so one working key is enough. Only change the model names if a provider retires one. The Test button tells you when that happens." },
  meta:     { title: "Facebook & Instagram", icon: "link",
              intro: "Needed to post. Instagram posts go through your Facebook Page, so connect the Page first." },
  telegram: { title: "Telegram alerts", icon: "bell",
              intro: "Optional. Get a message on your phone when posts are ready to review." },
  engine:   { title: "Engine", icon: "folder",
              intro: "How designs are picked up and grouped into carousels." },
};

const WIZARD = [
  { title: "Your brand", lead: "This is how Postcraft writes about you. You can change it later in Settings.",
    keys: ["BRAND_NAME", "BRAND_NICHE", "BRAND_INSTAGRAM", "BRAND_TIKTOK", "BRAND_LOCATION", "TARGET_AUDIENCE"],
    check: v => v.BRAND_NAME ? null : { BRAND_NAME: "Add your brand name to continue" } },
  { title: "AI keys", lead: "Postcraft reads your designs with AI. Add at least one key. Gemini has a free tier.",
    keys: ["GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"],
    check: v => {
      const has = ["GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"].some(k => v[k] || setting(k).is_set);
      return has ? null : { GEMINI_API_KEY: "Add at least one AI key to continue" };
    } },
  { title: "Connect Facebook & Instagram", lead: "Add these to let Postcraft post for you. Nothing is posted without your approval. You can skip this and add them later.",
    note: "You'll find these in your Meta developer app at developers.facebook.com. A one-click Facebook sign-in will replace these fields in a later version.",
    keys: ["FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_TOKEN", "META_APP_ID", "META_APP_SECRET", "IMGBB_API_KEY"],
    skippable: true },
  { title: "You're set", lead: "Postcraft has what it needs. The Bucket, where you drop designs, is the next part being built. Until then the engine keeps watching your folder if you set one.",
    keys: [] },
];

// ---------- helpers ----------
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const icon = (id, cls = "") => `<svg class="${cls}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
const linkify = text => esc(text).replace(/https?:\/\/[^\s)]+/g, url => `<a href="${url}" target="_blank" rel="noopener noreferrer">${url.replace(/^https?:\/\//, "")}</a>`);
const setting = key => state.settings.settings.find(s => s.key === key);
const groupSettings = group => state.settings.settings.filter(s => s.group === group);

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch("/api" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) { const e = new Error("Request failed"); e.status = res.status; e.data = data; throw e; }
  return data;
}

let toastTimer;
function toast(message, bad = false) {
  const t = document.getElementById("toast");
  t.textContent = message;
  t.classList.toggle("bad", bad);
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
}

async function loadStatus() { state.status = await api("/status"); }
async function loadSettings() { state.settings = await api("/settings"); }

// ---------- form building ----------
function fieldHTML(s) {
  const id = "f-" + s.key;
  const testable = state.settings.testable.includes(s.key);
  const input = s.secret
    ? `<input id="${id}" name="${s.key}" type="password" autocomplete="off" spellcheck="false"
         placeholder="${s.is_set ? "Saved. Type a new key to replace it" : "Paste key"}">`
    : `<input id="${id}" name="${s.key}" type="${s.kind === "int" ? "number" : "text"}"
         ${s.kind === "int" ? 'min="0" inputmode="numeric"' : ""} spellcheck="false"
         value="${esc(s.value)}" data-orig="${esc(s.value)}" placeholder="${esc(s.default)}">`;
  return `
    <div class="field" data-field="${s.key}">
      <label for="${id}">${esc(s.label)}</label>
      ${testable ? `<div class="key-row">${input}<button type="button" class="btn" data-test="${s.key}">Test</button></div>` : input}
      ${s.secret && s.is_set ? `<div class="saved-note">${icon("check")} Saved (${esc(s.value)}) · <button type="button" data-clear="${s.key}">Remove</button></div>` : ""}
      ${s.help ? `<span class="help">${linkify(s.help)}</span>` : ""}
      <div class="test-result" data-result="${s.key}" hidden></div>
      <span class="error" hidden></span>
    </div>`;
}

/** Values the user changed: edited text fields, and any secret they typed. */
function changedValues(form) {
  const values = {};
  form.querySelectorAll("input[name]").forEach(input => {
    const s = setting(input.name);
    if (s.secret) { if (input.value.trim()) values[input.name] = input.value.trim(); }
    else if (input.value !== input.dataset.orig) values[input.name] = input.value;
  });
  return values;
}

function allValues(form) {
  const values = {};
  form.querySelectorAll("input[name]").forEach(i => { values[i.name] = i.value.trim(); });
  return values;
}

function showErrors(form, errors) {
  form.querySelectorAll(".field").forEach(f => {
    const msg = errors[f.dataset.field];
    const el = f.querySelector(".error");
    f.classList.toggle("has-error", !!msg);
    el.hidden = !msg;
    el.textContent = msg || "";
  });
  const first = form.querySelector(".has-error input");
  if (first) first.focus();
}

async function save(form, values, clear = []) {
  showErrors(form, {});
  try {
    await api("/settings", { method: "PUT", body: { values, clear } });
    await Promise.all([loadSettings(), loadStatus()]);
    return true;
  } catch (e) {
    if (e.status === 422 && e.data?.detail?.errors) showErrors(form, e.data.detail.errors);
    else toast("Couldn't save. Is Postcraft still running?", true);
    return false;
  }
}

function wireForm(form, onChange) {
  form.addEventListener("click", async ev => {
    const testBtn = ev.target.closest("[data-test]");
    const clearBtn = ev.target.closest("[data-clear]");
    if (testBtn) {
      const key = testBtn.dataset.test;
      const out = form.querySelector(`[data-result="${key}"]`);
      testBtn.disabled = true;
      testBtn.innerHTML = '<span class="spinner" aria-label="Testing"></span>';
      try {
        const r = await api(`/test/${key}`, { method: "POST", body: { value: form.querySelector(`[name="${key}"]`).value } });
        out.className = "test-result " + (r.ok ? "ok" : "bad");
        out.innerHTML = icon(r.ok ? "check" : "x") + `<span>${esc(r.message)}</span>`;
      } catch {
        out.className = "test-result bad";
        out.textContent = "Couldn't reach Postcraft. Is it still running?";
      }
      out.hidden = false;
      testBtn.disabled = false;
      testBtn.textContent = "Test";
    }
    if (clearBtn) {
      const s = setting(clearBtn.dataset.clear);
      if (!confirm(`Remove the saved ${s.label}?`)) return;
      if (await save(form, {}, [s.key])) { toast(`${s.label} removed`); onChange(); }
    }
  });
}

// ---------- pages ----------
function connectionChips(keys) {
  const c = state.status.connections;
  const names = { gemini: "Gemini", groq: "Groq", openrouter: "OpenRouter", facebook: "Facebook", instagram: "Instagram", telegram: "Telegram" };
  return keys.map(k => `<span class="chip ${c[k] ? "ok" : "off"}">${names[k]}</span>`).join("");
}

function renderHome() {
  const b = state.status.brand, c = state.status.connections;
  const initial = (b.brand_name || "?").replace(/^[^a-z0-9]+/i, "")[0] || "?";
  const ai = c.gemini || c.groq || c.openrouter;
  const audience = (b.target_audience || "").split(/[—-]/)[0].trim();
  view.innerHTML = `
    <section class="page">
      <div class="brand-head">
        <div class="cover"></div>
        <div class="brand-body">
          <div class="avatar">${esc(initial)}</div>
          <div class="brand-info">
            <h2>${esc(b.brand_name)}</h2>
            <div class="muted">${esc([b.brand_niche, b.brand_instagram].filter(Boolean).join(" · "))}</div>
            <div class="meta">
              ${b.brand_location ? `<span>📍 ${esc(b.brand_location)}</span>` : ""}
              ${audience ? `<span>🌍 Audience: ${esc(audience)}</span>` : ""}
            </div>
          </div>
          <div class="conn">
            <span class="chip ${ai ? "ok" : "warn"}">AI ${ai ? "ready" : "not set"}</span>
            ${connectionChips(["facebook", "instagram"])}
          </div>
        </div>
      </div>
      <div class="page-head"><h2>Activity</h2></div>
      <div class="card empty">
        <div class="empty-icon">${icon("bucket")}</div>
        <h2>Nothing here yet</h2>
        <p class="muted">Once the Bucket is built, every design you drop in, every carousel Postcraft groups and every post it publishes will show up here.</p>
        ${state.status.watch_folder.exists
          ? `<p class="small muted">Meanwhile, the engine is watching <b>${esc(state.status.watch_folder.path)}</b>.</p>` : ""}
      </div>
    </section>`;
}

function renderSettings() {
  const st = state.status, b = st.brand, c = st.connections;
  const initial = (b.brand_name || "?").replace(/^[^a-z0-9]+/i, "")[0] || "?";
  const theme = document.documentElement.dataset.theme;
  const accent = document.documentElement.dataset.accent;
  const folder = st.watch_folder.path;
  view.innerHTML = `
    <section class="page">
      <div class="page-head"><h1>Settings</h1></div>
      <div class="settings">
        <div class="group">
          <a class="row" href="#/settings/brand"><div class="avatar sm">${esc(initial)}</div>
            <div class="grow"><b>${esc(b.brand_name || "Your brand")}</b><div class="small muted">Brand profile · handles, niche, tone, audience</div></div>
            ${icon("chev", "chev")}</a>
        </div>

        <div class="group-title">Engine</div>
        <div class="group">
          <a class="row" href="#/settings/ai">${icon("key", "ri")}<div class="grow">AI providers</div>
            <span class="chips">${connectionChips(["gemini", "groq", "openrouter"])}</span>${icon("chev", "chev")}</a>
          <a class="row" href="#/settings/engine">${icon("folder", "ri")}<div class="grow">Folder &amp; grouping
            <div class="small muted">${folder ? esc(folder) + (st.watch_folder.exists ? "" : " (not found)") : "Not watching a folder"}</div></div>
            ${icon("chev", "chev")}</a>
        </div>

        <div class="group-title">Posting</div>
        <div class="group">
          <a class="row" href="#/settings/meta">${icon("link", "ri")}<div class="grow">Facebook &amp; Instagram</div>
            <span class="chips">${connectionChips(["facebook", "instagram"])}</span>${icon("chev", "chev")}</a>
        </div>

        <div class="group-title">App</div>
        <div class="group">
          <a class="row" href="#/settings/telegram">${icon("bell", "ri")}<div class="grow">Telegram alerts<div class="small muted">Optional · get notified on your phone</div></div>
            <span class="chips">${connectionChips(["telegram"])}</span>${icon("chev", "chev")}</a>
          <div class="row">${icon("moon", "ri")}<div class="grow">Dark mode</div>
            <button class="toggle ${theme === "dark" ? "on" : ""}" id="themeToggle" role="switch" aria-checked="${theme === "dark"}" aria-label="Dark mode"></button></div>
          <div class="row">${icon("drop", "ri")}<div class="grow">Accent colour</div>
            <div class="swatches">
              ${[["lime", "#d4ff3a"], ["blue", "#3b5bdb"], ["orange", "#ff6b2c"]].map(([name, hex]) =>
                `<button class="swatch ${accent === name ? "on" : ""}" data-accent="${name}" style="background:${hex}" aria-label="${name}"></button>`).join("")}
            </div></div>
          <a class="row" href="#/setup">${icon("wand", "ri")}<div class="grow">Run the setup wizard again</div>${icon("chev", "chev")}</a>
        </div>
      </div>
    </section>`;

  document.getElementById("themeToggle").addEventListener("click", ev => {
    const dark = document.documentElement.dataset.theme !== "dark";
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("pc-theme", dark ? "dark" : "light");
    ev.currentTarget.classList.toggle("on", dark);
    ev.currentTarget.setAttribute("aria-checked", dark);
  });
  view.querySelectorAll(".swatch").forEach(sw => sw.addEventListener("click", () => {
    document.documentElement.dataset.accent = sw.dataset.accent;
    localStorage.setItem("pc-accent", sw.dataset.accent);
    view.querySelectorAll(".swatch").forEach(x => x.classList.toggle("on", x === sw));
  }));
}

function renderGroup(group) {
  const g = GROUPS[group];
  if (!g) { location.hash = "#/settings"; return; }
  view.innerHTML = `
    <section class="page">
      <div class="page-head"><div class="title-row">
        <a class="icon-btn back" href="#/settings" aria-label="Back to settings">${icon("back")}</a>
        <h1>${esc(g.title)}</h1></div></div>
      <form class="form" novalidate>
        <p class="note">${esc(g.intro)}</p>
        ${groupSettings(group).map(fieldHTML).join("")}
        <div class="form-actions"><button class="btn btn-accent btn-block" type="submit">Save changes</button></div>
      </form>
    </section>`;
  const form = view.querySelector("form");
  wireForm(form, () => renderGroup(group));
  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    const values = changedValues(form);
    if (!Object.keys(values).length) { toast("No changes to save"); return; }
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    if (await save(form, values)) { toast("Saved"); renderGroup(group); }
    else btn.disabled = false;
  });
}

function renderSoon(name, what) {
  view.innerHTML = `
    <section class="page">
      <div class="page-head"><h1>${esc(name)}</h1></div>
      <div class="card empty">
        <div class="empty-icon">${icon("wand")}</div>
        <h2>Coming in the next update</h2>
        <p class="muted">${esc(what)}</p>
      </div>
    </section>`;
}

function renderSetup() {
  const required = state.status.needs_setup.length > 0;
  document.body.classList.add("bare");
  const step = WIZARD[state.wizStep];
  const last = state.wizStep === WIZARD.length - 1;
  view.innerHTML = `
    <section class="wizard">
      <div class="logo"><img src="/static/brand/postcraft-icon.svg" width="34" height="34" alt=""><span><b>Post</b>craft</span></div>
      <div class="steps">${WIZARD.map((_, i) => `<span class="${i <= state.wizStep ? "on" : ""}"></span>`).join("")}</div>
      <form class="wiz-step" novalidate>
        <h1>${esc(step.title)}</h1>
        <p class="lead">${esc(step.lead)}</p>
        ${step.note ? `<p class="note">${esc(step.note)}</p>` : ""}
        ${step.keys.map(k => fieldHTML(setting(k))).join("")}
        <div class="wiz-nav">
          <div>
            ${state.wizStep > 0 && !last ? '<button type="button" class="btn btn-ghost" data-act="back">Back</button>' : ""}
            ${!required && !last ? '<button type="button" class="btn btn-ghost" data-act="exit">Close</button>' : ""}
          </div>
          <div class="right">
            ${step.skippable ? '<button type="button" class="btn" data-act="skip">Skip for now</button>' : ""}
            <button type="submit" class="btn btn-accent">${last ? "Open Postcraft" : "Continue"}</button>
          </div>
        </div>
      </form>
    </section>`;

  const form = view.querySelector("form");
  wireForm(form, renderSetup);
  const go = delta => { state.wizStep += delta; renderSetup(); window.scrollTo({ top: 0 }); };
  form.addEventListener("click", ev => {
    const act = ev.target.closest("[data-act]")?.dataset.act;
    if (act === "back") go(-1);
    if (act === "skip") go(1);
    if (act === "exit") finishSetup();
  });
  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    if (last) { finishSetup(); return; }
    const problems = step.check ? step.check(allValues(form)) : null;
    if (problems) { showErrors(form, problems); return; }
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    const values = changedValues(form);
    if (Object.keys(values).length && !(await save(form, values))) { btn.disabled = false; return; }
    go(1);
  });
  form.querySelector("input")?.focus();
}

function finishSetup() {
  state.wizStep = 0;
  document.body.classList.remove("bare");
  location.hash = "#/home";
}

// ---------- router ----------
const PAGES = {
  home: renderHome,
  settings: sub => (sub ? renderGroup(sub) : renderSettings()),
  setup: renderSetup,
  bucket: () => renderSoon("Bucket", "Drag and drop finished designs here instead of using a folder. Postcraft will group and caption them for you."),
  review: () => renderSoon("Review", "Check each carousel, edit the captions for every platform, then approve, schedule or reject. This replaces the Telegram buttons."),
  calendar: () => renderSoon("Calendar", "See what's scheduled and what's been posted, with results for each post."),
};

async function route() {
  const [page = "home", sub] = location.hash.replace(/^#\/?/, "").split("/");
  try {
    if (!state.status || !state.settings) await Promise.all([loadStatus(), loadSettings()]);
  } catch {
    view.innerHTML = `<div class="card empty"><h2>Can't reach Postcraft</h2><p class="muted">Make sure Postcraft is running on this computer, then reload this page.</p></div>`;
    return;
  }
  if (state.status.needs_setup.length && page !== "setup") { location.hash = "#/setup"; return; }
  if (page !== "setup") document.body.classList.remove("bare");
  document.getElementById("version").textContent = "Postcraft " + state.status.version;
  document.querySelectorAll("[data-nav]").forEach(a => a.classList.toggle("active", a.dataset.nav === page));
  (PAGES[page] || renderHome)(sub);
}

window.addEventListener("hashchange", route);
route();
