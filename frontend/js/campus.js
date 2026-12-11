// Campus mode: pick a campus/building profile, see its notes, challenges and campaigns.
// Admins named for that institution also get an aggregate-only dashboard, a CSV report, QR codes and campaigns.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { announce, toast } from "./a11y.js";
import { $, escapeHtml, show, binLabel } from "./ui.js";
import { BINS, ico } from "./constants.js";

const CAMPUS_KEY = "binwise_campus_v1";
let campus = loadCampus();

function loadCampus() {
  try { return localStorage.getItem(CAMPUS_KEY) || ""; } catch { return ""; }
}

/** The chosen campus profile id ("" for none), for account sync. */
export function getCampus() { return campus; }

export function setCampus(id, { sync = true } = {}) {
  campus = id || "";
  try { localStorage.setItem(CAMPUS_KEY, campus); } catch { /* ignore */ }
  $("campusSelect").value = campus;
  if (sync) document.dispatchEvent(new CustomEvent("binwise:places"));
  renderCampus();
}

async function send(path, body, method) {
  const res = await fetch(path, { method, headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined, credentials: "same-origin" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Error ${res.status}`);
  return data;
}

const list = (rows, fmt) => (rows.length ? `<ul class="mini-list">${rows.map(fmt).join("")}</ul>` : `<p class="muted small">${t("campus_hidden")}</p>`);

async function renderAdmin(p) {
  const box = $("campusAdmin");
  show(box, p.is_admin);
  if (!p.is_admin) { box.innerHTML = ""; return; }
  box.innerHTML = `<p class="muted">${t("loading")}</p>`;
  try {
    const d = await api(`/api/institutions/${encodeURIComponent(p.id)}/dashboard`);
    const bins = Object.entries(d.items_by_bin).map(([b, n]) => `<li>${BINS[b]?.icon || ""} ${escapeHtml(binLabel(b))}: <strong>${n}</strong></li>`);
    box.innerHTML = `<h4>${t("campus_dashboard")}</h4>
      <p class="muted small">${escapeHtml(d.note)}</p>
      <div class="stats-grid">
        <div class="stat card"><div class="stat-num">${escapeHtml(String(d.members))}</div><div class="stat-label">${t("campus_members")}</div></div>
        <div class="stat card"><div class="stat-num">${escapeHtml(String(d.active_members))}</div><div class="stat-label">${t("campus_active", { n: d.window_days })}</div></div>
        <div class="stat card"><div class="stat-num">${d.items_identified ?? "–"}</div><div class="stat-label">${t("stat_items")}</div></div>
      </div>
      <div class="learn-grid">
        <div><h5>${t("campus_by_bin")}</h5>${bins.length ? `<ul class="mini-list">${bins.join("")}</ul>` : `<p class="muted small">${t("campus_hidden")}</p>`}</div>
        <div><h5>${t("campus_unsure")}</h5>${list(d.needs_confirmation, (r) => `<li>${escapeHtml(r.name)} <span class="muted">(${r.people})</span></li>`)}</div>
        <div><h5>${t("campus_residences")}</h5>${list(d.residences, (r) => `<li>${escapeHtml(r.residence)}: ${escapeHtml(String(r.members))} / ${escapeHtml(String(r.active))}</li>`)}</div>
      </div>
      <p><a class="btn small" href="/api/institutions/${encodeURIComponent(p.id)}/report.csv" download>${t("campus_csv")}</a>
         <a class="btn small" href="/api/institutions/${encodeURIComponent(p.id)}/qr.svg" download="binwise-${escapeHtml(p.id)}-qr.svg">${t("campus_qr")}</a></p>
      <img class="campus-qr" src="/api/institutions/${encodeURIComponent(p.id)}/qr.svg" alt="${escapeHtml(t("campus_qr_alt", { name: p.short }))}" width="160" height="160">
      <h5>${t("campus_campaigns")}</h5>
      <form id="campaignForm" class="campaign-form">
        <label for="campTitle">${t("campus_camp_title")}</label><input id="campTitle" maxlength="80" required>
        <label for="campMsg">${t("campus_camp_msg")}</label><textarea id="campMsg" maxlength="400" rows="2" required></textarea>
        <button class="btn small primary" type="submit">${t("campus_camp_add")}</button>
      </form>`;
    $("campaignForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await send(`/api/institutions/${encodeURIComponent(p.id)}/campaigns`, { title: $("campTitle").value, message: $("campMsg").value }, "POST");
        toast(t("campus_camp_added"));
        renderCampus();
      } catch (err) { toast(err.message); }
    });
  } catch (err) {
    box.innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
  }
}

export async function renderCampus() {
  const info = $("campusInfo");
  if (!campus) { info.innerHTML = `<p class="muted small">${t("campus_intro")}</p>`; show($("campusAdmin"), false); return; }
  try {
    const p = await api(`/api/institutions/${encodeURIComponent(campus)}`);
    const camps = p.campaigns.map((c) => `<li><strong>${escapeHtml(c.title)}</strong>: ${escapeHtml(c.message)}
        ${p.is_admin ? `<button type="button" class="btn small ghost" data-camp="${c.id}">${t("remove")}</button>` : ""}</li>`).join("");
    info.innerHTML = `<p class="campus-disclaimer">${ico("alert")} ${escapeHtml(p.disclaimer)}</p>
      ${camps ? `<h4>${t("campus_campaigns")}</h4><ul class="mini-list">${camps}</ul>` : ""}
      <h4>${t("campus_challenges")}</h4><ul class="mini-list">${p.challenges.map((c) => `<li><strong>${escapeHtml(c.title)}</strong>: ${escapeHtml(c.detail)}</li>`).join("")}</ul>
      <p class="muted small">${escapeHtml(p.rules_note)}</p>
      <p class="muted small">${escapeHtml(p.locations_note)}</p>
      <p class="muted small">${t("campus_team_hint")}</p>`;
    info.querySelectorAll("[data-camp]").forEach((b) => b.addEventListener("click", async () => {
      try { await send(`/api/institutions/${encodeURIComponent(campus)}/campaigns/${b.dataset.camp}`, null, "DELETE"); renderCampus(); }
      catch (err) { toast(err.message); }
    }));
    renderAdmin(p);
  } catch (err) {
    info.innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
  }
}

export async function initCampus() {
  try {
    const { institutions } = await api("/api/institutions");
    $("campusSelect").insertAdjacentHTML("beforeend", institutions.map((i) =>
      `<option value="${escapeHtml(i.id)}">${escapeHtml(i.name)}</option>`).join(""));
  } catch { /* offline */ }
  $("campusSelect").addEventListener("change", (e) => { setCampus(e.target.value); announce(t("campus_set")); });
  // A campus QR code opens BinWise with ?campus=<id>
  const fromLink = new URLSearchParams(location.search).get("campus");
  if (fromLink && [...$("campusSelect").options].some((o) => o.value === fromLink)) {
    setCampus(fromLink);
    document.getElementById("t-impact")?.click();
    document.getElementById("campusHeading")?.scrollIntoView({ block: "start" });
  } else {
    $("campusSelect").value = campus;
    renderCampus();
  }
}
