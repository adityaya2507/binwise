// Ask tab: questions (typed or spoken) answered from the verified rules and NYC's data first.
// Each answer shows its official sources, says when it's uncertain or not covered by a verified
// rule, and links to the nearest drop-off sites when it's about where to take something.

import { api } from "./api.js";
import { getLanguage, t } from "./i18n.js";
import { announce, speak, listen, settings } from "./a11y.js";
import { ico } from "./constants.js";
import { $, escapeHtml } from "./ui.js";
import { savedLocation, showSitesFor } from "./local.js";

function formatDate(iso) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function addMsg(text, who) {
  const li = document.createElement("li");
  li.className = `msg ${who}`;
  li.textContent = text;
  $("chatLog").appendChild(li);
  li.scrollIntoView({ block: "end" });
  return li;
}

function badge(res) {
  if (res.safety) return `<p class="ask-badge safety">${escapeHtml(t("ask_safety"))}</p>`;
  if (res.kind === "not_covered") return `<p class="ask-badge uncertain">${escapeHtml(t("ask_not_verified"))}</p>`;
  if (res.uncertain) return `<p class="ask-badge uncertain">${escapeHtml(t("ask_uncertain"))}</p>`;
  if (res.ai) return `<p class="ask-badge">${escapeHtml(t("ask_ai_from_rules"))}</p>`;
  return `<p class="ask-badge verified">${escapeHtml(t("ask_verified"))}</p>`;
}

function sitesHtml(sites) {
  if (!sites?.length) return "";
  return `<ul class="ask-sites">${sites.map((s) => `<li><strong>${escapeHtml(s.name)}</strong>
    <span>${escapeHtml(s.address)}${s.miles !== "" ? ` · ${escapeHtml(t("miles_away", { n: s.miles }))}` : ""}</span>
    <span class="muted small">${escapeHtml(s.hours ? `${t("hours_listed")}: ${s.hours}` : t("hours_unknown"))}</span></li>`).join("")}</ul>`;
}

function sourcesHtml(sources) {
  if (!sources?.length) return "";
  return `<p class="rule-source">${escapeHtml(t("ask_sources"))}: ${sources.map((s) => `<a href="${escapeHtml(s.url)}" target="_blank" rel="noopener">${escapeHtml(s.title)}</a>${s.verified ? ` (${escapeHtml(t("rule_checked", { date: formatDate(s.verified) }))})` : ""}`).join(" · ")}</p>`;
}

function render(li, res) {
  const nearBtn = res.action === "open_local"
    ? `<button type="button" class="btn small" data-near="${escapeHtml(res.site_type || "")}">${ico("pin")} ${escapeHtml(t(res.site_type ? "find_dropoff" : "ask_open_near"))}</button>` : "";
  li.innerHTML = `<p>${escapeHtml(res.answer)}</p>${badge(res)}${sitesHtml(res.sites)}${sourcesHtml(res.sources)}${nearBtn}`;
  const btn = li.querySelector("[data-near]");
  if (btn) btn.addEventListener("click", () => (btn.dataset.near ? showSitesFor(btn.dataset.near) : document.getElementById("t-local").click()));
  li.scrollIntoView({ block: "end" });
}

async function send(question) {
  const q = question.trim();
  if (!q) return;
  $("askInput").value = "";
  addMsg(q, "user");
  const pending = addMsg("…", "bot");
  try {
    const res = await api("/api/ask", { question: q, language: getLanguage(), ...(savedLocation() || {}) });
    render(pending, res);
    announce(res.answer);
    if (settings.autoRead) speak(res.answer);
  } catch (e) {
    pending.textContent = e.message;
    announce(e.message, true);
  }
}

export function initAsk() {
  $("askForm").addEventListener("submit", (e) => { e.preventDefault(); send($("askInput").value); });
  $("askVoiceBtn").addEventListener("click", () => listen(send, $("askVoiceBtn")));
  $("askExamples").querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", () => send(b.textContent)));
}
