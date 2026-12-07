// Teams + leaderboard, and the personal insights dashboard (Impact tab).

import { BINS } from "./constants.js";
import { api } from "./api.js";
import { t } from "./i18n.js";
import { announce, toast } from "./a11y.js";
import { getUser, onUserChange, openAccount } from "./account.js";
import { $, escapeHtml, show, binLabel } from "./ui.js";

const CHART_HEIGHT = 120;
const CHART_BAR_GAP = 2;
const MEDALS = ["🥇", "🥈", "🥉"];
let presets = [];

async function send(path, method, body) {
  const res = await fetch(path, {
    method, headers: { "Content-Type": "application/json" }, credentials: "same-origin",
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Error ${res.status}`);
  return data;
}

// ---------- leaderboard ----------
export async function renderLeaderboard() {
  try {
    const data = await api("/api/leaderboard");
    $("lbMonth").textContent = data.month;
    $("leaderboard").innerHTML = data.teams.length
      ? data.teams.map((row, i) => `<li class="lb-row ${row.team === data.my_team ? "mine" : ""}">
          <span class="lb-rank" aria-hidden="true">${MEDALS[i] || i + 1}</span>
          <span class="lb-team">${escapeHtml(row.team)}${row.team === data.my_team ? ` <span class="badge-mini">${t("your_team")}</span>` : ""}</span>
          <span class="lb-stat"><strong>${row.items_month}</strong> <span class="muted small">${t("this_month")}</span></span>
          <span class="lb-stat muted small">${row.items_all} ${t("all_time")} · ${row.members} 👤</span>
        </li>`).join("")
      : `<li class="muted">${t("lb_empty")}</li>`;
  } catch (e) {
    $("leaderboard").innerHTML = `<li class="muted">${escapeHtml(e.message)}</li>`;
  }
}

async function renderTeamPicker() {
  const user = getUser();
  show($("teamSignedOut"), !user);
  show($("teamSignedIn"), Boolean(user));
  if (!user) return;
  if (!presets.length) presets = (await api("/api/teams").catch(() => ({ presets: [] }))).presets;
  const { team } = await api("/api/me/team").catch(() => ({ team: null }));
  $("teamSelect").innerHTML = [`<option value="">${t("choose_team")}</option>`]
    .concat(presets.map((p) => `<option ${p === team ? "selected" : ""}>${escapeHtml(p)}</option>`))
    .concat(team && !presets.includes(team) ? [`<option selected>${escapeHtml(team)}</option>`] : [])
    .concat([`<option value="__custom">${t("custom_team")}</option>`]).join("");
  $("currentTeam").textContent = team ? `${t("your_team")}: ${team}` : t("no_team");
  show($("customTeamRow"), false);
}

async function saveTeam(name) {
  try {
    const { team } = await send("/api/me/team", "PUT", { team: name });
    toast(`${t("joined")} ${team}`);
    announce(`${t("joined")} ${team}`);
    await renderTeamPicker();
    renderLeaderboard();
  } catch (e) {
    toast(e.message);
  }
}

// ---------- insights ----------
function barChart(perDay) {
  const max = Math.max(1, ...perDay.map((d) => d.items));
  const w = 100 / perDay.length;
  const bars = perDay.map((d, i) => {
    const h = Math.round((d.items / max) * (CHART_HEIGHT - 16));
    const label = `${new Date(d.day + "T12:00:00").toLocaleDateString([], { month: "short", day: "numeric" })}: ${d.items}`;
    return `<rect x="${i * w + CHART_BAR_GAP / 4}%" y="${CHART_HEIGHT - h}" width="${w - CHART_BAR_GAP / 2}%" height="${Math.max(h, d.items ? 2 : 0)}" rx="2" class="bar"><title>${label}</title></rect>`;
  }).join("");
  const total = perDay.reduce((s, d) => s + d.items, 0);
  return `<svg class="chart" viewBox="0 0 100 ${CHART_HEIGHT}" preserveAspectRatio="none" role="img" aria-label="${t("chart_label", { n: total })}">${bars}</svg>
    <div class="chart-axis muted small"><span>${t("days_ago_30")}</span><span>${t("today")}</span></div>`;
}

function donut(byBin) {
  const total = Object.values(byBin).reduce((a, b) => a + b, 0);
  if (!total) return "";
  let acc = 0;
  const stops = Object.keys(BINS).filter((k) => byBin[k]).map((k) => {
    const start = (acc / total) * 100;
    acc += byBin[k];
    return `${BINS[k].color} ${start}% ${(acc / total) * 100}%`;
  }).join(", ");
  const legend = Object.keys(BINS).filter((k) => byBin[k]).map((k) =>
    `<li><span class="swatch" style="background:${BINS[k].color}" aria-hidden="true"></span>${escapeHtml(binLabel(k))}: <strong>${byBin[k]}</strong></li>`).join("");
  return `<div class="donut-wrap"><div class="donut" style="background:conic-gradient(${stops})" aria-hidden="true"></div><ul class="legend">${legend}</ul></div>`;
}

export async function renderInsights() {
  const user = getUser();
  show($("insightsSignedOut"), !user);
  show($("insightsSignedIn"), Boolean(user));
  if (!user) return;
  try {
    const d = await api("/api/me/insights");
    $("insightsSummary").innerHTML = `<div class="stat card"><div class="stat-num">${d.total_items}</div><div class="stat-label">${t("stat_items")}</div></div>
      <div class="stat card"><div class="stat-num">${d.diverted_percent}%</div><div class="stat-label">${t("kept_out_pct")}</div></div>`;
    $("insightsChart").innerHTML = barChart(d.per_day);
    $("insightsDonut").innerHTML = donut(d.by_bin) || `<p class="muted">${t("no_saved")}</p>`;
    $("topItems").innerHTML = d.top_items.map((x) => `<li>${escapeHtml(x.name)} <span class="muted">× ${x.count}</span></li>`).join("") || `<li class="muted">–</li>`;
    $("trickyItems").innerHTML = d.tricky_items.map((x) => `<li>${escapeHtml(x.name)} <span class="muted">× ${x.count}</span></li>`).join("") || `<li class="muted">${t("no_tricky")}</li>`;
  } catch (e) {
    $("insightsChart").innerHTML = `<p class="muted">${escapeHtml(e.message)}</p>`;
  }
}

export function renderCommunity() {
  renderLeaderboard();
  renderTeamPicker();
  renderInsights();
}

export function initCommunity() {
  $("teamSelect").addEventListener("change", (e) => {
    if (e.target.value === "__custom") {
      show($("customTeamRow"), true);
      $("customTeam").focus();
    } else if (e.target.value) {
      saveTeam(e.target.value);
    }
  });
  $("customTeamForm").addEventListener("submit", (e) => { e.preventDefault(); saveTeam($("customTeam").value); });
  $("leaveTeamBtn").addEventListener("click", async () => {
    await send("/api/me/team", "DELETE").catch(() => {});
    await renderTeamPicker();
    renderLeaderboard();
  });
  $("teamSignInBtn").addEventListener("click", openAccount);
  $("insightsSignInBtn").addEventListener("click", openAccount);
  onUserChange(() => renderCommunity());
}
