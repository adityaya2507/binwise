// Rules admin page (/admin/rules): list the verified rules, edit one with its official source and check date,
// and revert earlier changes. The server only answers rules admins (RULES_ADMINS), and validates everything again.

import { api } from "./api.js";
import { $, escapeHtml, show } from "./ui.js";

let state = null;

function status(msg, isError = false) {
  const el = $("status");
  el.textContent = msg;
  el.className = isError ? "error" : "notice";
  show(el, Boolean(msg));
}

const lines = (text) => text.split("\n").map((s) => s.trim()).filter(Boolean);

function renderRules() {
  $("version").textContent = `(version ${state.version})`;
  $("rules").innerHTML = state.rules.map((r) => `
    <div class="rule-row">
      <div>
        <strong>${escapeHtml(r.title)}</strong> <span class="tag">${escapeHtml(r.bin)}</span>
        ${r.admin_change ? `<span class="tag edited">edited (#${r.admin_change})</span>` : ""}
        <div class="muted small">${escapeHtml(r.id)} · ${r.verified ? `checked ${escapeHtml(r.verified)}` : "points to official guidance"} ·
          <a href="${escapeHtml(r.source_url)}" target="_blank" rel="noopener">${escapeHtml(r.source_title)}</a></div>
      </div>
      <button class="btn small" type="button" data-edit="${escapeHtml(r.id)}">Edit</button>
    </div>`).join("");
}

function renderHistory() {
  if (!state.changes.length) return;
  $("history").innerHTML = state.changes.map((c) => `
    <div class="change ${c.reverted_at ? "reverted" : ""}">
      <strong>#${c.id} ${escapeHtml(c.rule_id)}</strong> by ${escapeHtml(c.editor)} on ${escapeHtml(c.created_at.slice(0, 16).replace("T", " "))} UTC
      ${c.reverted_at ? `<span class="tag">reverted by ${escapeHtml(c.reverted_by)}</span>` : `<button class="btn small ghost" type="button" data-revert="${c.id}">Revert</button>`}
      <div>${escapeHtml(c.note)} · source: <a href="${escapeHtml(c.source_url)}" target="_blank" rel="noopener">${escapeHtml(c.source_title)}</a>, checked ${escapeHtml(c.verified)}</div>
      <pre>${escapeHtml(JSON.stringify(c.fields, null, 1))}</pre>
    </div>`).join("");
}

function openEditor(id) {
  const r = state.rules.find((x) => x.id === id);
  const f = $("ruleForm");
  f.rule_id.value = r.id;
  f.title.value = r.title;
  f.bin.innerHTML = state.bins.map((b) => `<option ${b === r.bin ? "selected" : ""}>${b}</option>`).join("");
  f.method.value = r.method;
  f.prep.value = r.prep.join("\n");
  f.exceptions.value = r.exceptions.join("\n");
  f.mistake.value = r.mistake || "";
  f.source_title.value = r.source_title;
  f.source_url.value = r.source_url;
  f.verified.value = new Date().toISOString().slice(0, 10);
  f.note.value = "";
  $("editorTitle").textContent = `Edit rule: ${r.title}`;
  show($("editor"));
  $("editor").scrollIntoView({ behavior: "smooth" });
  f.title.focus();
}

async function load(keepStatus = false) {
  try {
    state = await api("/api/admin/rules");
  } catch (e) {
    status(/401|sign in/i.test(e.message) ? "Sign in on BinWise first (with an account listed in RULES_ADMINS), then reload this page."
      : e.message, true);
    return;
  }
  if (!keepStatus) status("");
  renderRules();
  renderHistory();
}

$("rules").addEventListener("click", (e) => {
  const id = e.target.closest("[data-edit]")?.dataset.edit;
  if (id) openEditor(id);
});

$("history").addEventListener("click", async (e) => {
  const id = e.target.closest("[data-revert]")?.dataset.revert;
  if (!id || !confirm(`Revert change #${id}? The rule goes back to what it was before it.`)) return;
  try {
    await api(`/api/admin/rules/changes/${id}/revert`, {});
    status(`Change #${id} reverted.`);
    await load(true);
  } catch (err) { status(err.message, true); }
});

$("cancelEdit").addEventListener("click", () => show($("editor"), false));

$("ruleForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const body = {
    title: f.title.value, bin: f.bin.value, method: f.method.value, prep: lines(f.prep.value),
    exceptions: lines(f.exceptions.value), mistake: f.mistake.value, source_title: f.source_title.value,
    source_url: f.source_url.value, verified: f.verified.value, note: f.note.value,
  };
  try {
    const res = await api(`/api/admin/rules/${encodeURIComponent(f.rule_id.value)}`, body);
    show($("editor"), false);
    status(`Saved change #${res.change.id} to ${res.rule.title}. It applies now.`);
    await load(true);
  } catch (err) { status(err.message, true); }
});

load();
