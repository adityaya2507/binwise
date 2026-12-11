// Impact tab: personal + community stats.

import { BINS } from "./constants.js";
import { t } from "./i18n.js";
import { api } from "./api.js";
import { state, streak, reset } from "./state.js";
import { $, escapeHtml, bin, binLabel } from "./ui.js";
import { renderSavedHistory } from "./account.js";

export async function renderImpact() {
  const disposed = state.disposed || {};
  const reported = Object.values(disposed).reduce((a, b) => a + b, 0);
  $("statItems").textContent = state.items;
  $("statDiverted").textContent = reported;
  const lookups = Object.entries(state.lookups || {}).sort((a, b) => b[1] - a[1]).slice(0, 5);
  $("lookupList").innerHTML = lookups.length
    ? lookups.map(([name, n]) => `<li>${escapeHtml(name)} <span class="muted">×${n}</span></li>`).join("")
    : `<li class="muted">${t("no_lookups")}</li>`;
  const done = Object.keys(BINS).filter((k) => disposed[k]);
  $("disposedList").innerHTML = done.length
    ? done.map((k) => `<li>${BINS[k].icon} ${escapeHtml(binLabel(k))}: <strong>${disposed[k]}</strong></li>`).join("")
    : `<li class="muted">${t("no_reported")}</li>`;
  $("learnQuiz").textContent = state.quizTotal
    ? t("learn_quiz", { right: state.quizRight, total: state.quizTotal, pct: Math.round((state.quizRight / state.quizTotal) * 100) })
    : t("learn_quiz_none");
  $("statStreak").textContent = streak();
  $("statQuiz").textContent = state.quizTotal ? `${Math.round((state.quizRight / state.quizTotal) * 100)}%` : "–";

  const max = Math.max(1, ...Object.values(state.byBin));
  $("binBars").innerHTML = Object.keys(BINS).map((key) => {
    const n = state.byBin[key] || 0;
    return `<li class="bin-bar">
      <span><span aria-hidden="true">${BINS[key].icon}</span> ${escapeHtml(binLabel(key))}</span>
      <div class="bin-track" aria-hidden="true"><div class="bin-fill ${BINS[key].pattern}" style="width:${(n / max) * 100}%;--bin:${BINS[key].color}"></div></div>
      <strong>${n}</strong></li>`;
  }).join("");

  $("history").innerHTML = state.history.length
    ? state.history.map((h) => `<li>
        <span>${h.items.map((it) => `<span aria-hidden="true">${bin(it.bin).icon}</span> ${escapeHtml(it.name)} → ${escapeHtml(binLabel(it.bin))}`).join(", ")}</span>
        <time class="muted" datetime="${new Date(h.t).toISOString()}">${new Date(h.t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</time></li>`).join("")
    : `<li class="muted">${t("no_scans")}</li>`;

  renderSavedHistory();
  try {
    const comm = await api("/api/stats");
    $("commItems").textContent = comm.total_items;
    $("commScans").textContent = comm.scans;
  } catch { /* offline is fine */ }
}

export function initImpact() {
  $("resetBtn").addEventListener("click", () => { reset(); renderImpact(); });
}
