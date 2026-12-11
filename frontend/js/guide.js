// Guide tab: the offline A–Z guide (no AI call). Items and their verified rules come from
// /static/data/guide.json, built from the same rules file the scanner uses; the last copy is kept
// on the device so the guide works offline.

import { recordLookup } from "./state.js";
import { BINS } from "./constants.js";
import { t } from "./i18n.js";
import { announce } from "./a11y.js";
import { $, escapeHtml, bin, binLabel } from "./ui.js";
import { searchItems } from "./guide-search.js";

const ANNOUNCE_DELAY_MS = 600;
const RECENT_KEY = "binwise_guide_recent";
const CACHE_KEY = "binwise_guide_v2";
const MAX_RECENT = 8;
const SAVE_RECENT_AFTER_MS = 1500;
const COMMON = ["greasy pizza box", "coffee cup", "batteries", "plastic bag", "old clothes", "laptop", "styrofoam", "mattress"];

let guide = null;
let guidePromise = null;
let activeBin = null;
let activeGroup = null;
const GROUPS = ["metal", "glass", "plastic", "paper", "food", "electronics", "hazardous", "textiles", "bulky", "other"];
let announceTimer = null;
let recentTimer = null;

function readJSON(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}

function writeJSON(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage full or blocked */ }
}

/** A rules admin can update a rule on the server after guide.json was built; the live rules win (when online). */
export function applyLiveRules(data, live) {
  for (const rule of live?.rules || []) {
    if (!data.rules[rule.id]) continue; // the guide only shows rules it has items for
    const { examples, ...card } = rule;
    data.rules[rule.id] = card;
  }
  if (live?.version) data.rules_version = live.version;
  return data;
}

async function overlayLiveRules(data) {
  try {
    const res = await fetch("/api/rules", { cache: "no-cache" });
    if (res.ok) applyLiveRules(data, await res.json());
  } catch { /* offline: the built-in rules */ }
}

async function fetchGuide() {
  try {
    const res = await fetch("/static/data/guide.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(res.statusText);
    const data = await res.json();
    await overlayLiveRules(data);
    writeJSON(CACHE_KEY, data);
    return data;
  } catch {
    return readJSON(CACHE_KEY, null); // offline: the copy from the last visit
  }
}

/** The guide data (items + verified rules), loaded once and shared with the quiz and barcode lookups. */
export function loadGuide() {
  if (!guidePromise) guidePromise = fetchGuide().then((data) => { guide = data; return data; });
  return guidePromise;
}

const ruleOf = (item) => guide.rules[item.rule];

function rememberSearch(query) {
  const q = query.trim();
  if (q.length < 3) return;
  const recent = readJSON(RECENT_KEY, []).filter((r) => r.toLowerCase() !== q.toLowerCase());
  writeJSON(RECENT_KEY, [q, ...recent].slice(0, MAX_RECENT));
}

function chipRow(id, label, words) {
  if (!words.length) return "";
  return `<div class="guide-suggest" id="${id}"><span class="muted small">${escapeHtml(label)}</span>
    ${words.map((w) => `<button type="button" class="chip small" data-query="${escapeHtml(w)}">${escapeHtml(w)}</button>`).join("")}</div>`;
}

function itemHtml(item) {
  const rule = ruleOf(item);
  const b = bin(rule.bin);
  const checked = rule.verified
    ? t("rule_checked", { date: new Date(`${rule.verified}T12:00:00`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) })
    : t("rule_official_only");
  const list = (xs) => (xs.length ? `<ul>${xs.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>` : "");
  return `<li class="guide-item" style="--bin:${b.color}">
    <details>
      <summary>
        <span class="guide-dot ${b.pattern}" aria-hidden="true">${b.icon}</span>
        <span class="guide-text"><span class="guide-name">${escapeHtml(item.name)}</span>
          <span class="guide-tip">${escapeHtml(rule.method)}</span></span>
        <span class="guide-bin">${escapeHtml(binLabel(rule.bin))}</span>
      </summary>
      <div class="guide-detail">
        ${item.note ? `<p>${escapeHtml(item.note)}</p>` : ""}
        ${rule.prep.length ? `<div class="section-label">${t("prep")}</div>${list(rule.prep)}` : ""}
        ${rule.exceptions.length ? `<div class="section-label">${t("rule_exceptions")}</div>${list(rule.exceptions)}` : ""}
        <p class="rule-source">${t("rule_source")}: <a href="${escapeHtml(rule.source_url)}" target="_blank" rel="noopener">${escapeHtml(rule.source_title)}</a> · ${checked}</p>
      </div>
    </details>
  </li>`;
}

export function renderGuide() {
  if (!guide) {
    $("guideList").innerHTML = `<li class="muted guide-empty">${t("guide_offline_none")}</li>`;
    return;
  }
  const query = $("guideSearch").value.trim();
  let list = searchItems(guide.items, query, { limit: query ? 60 : guide.items.length });
  if (activeBin) list = list.filter((it) => ruleOf(it).bin === activeBin);
  if (activeGroup) list = list.filter((it) => it.group === activeGroup);

  $("guideFilters").innerHTML = [`<button type="button" class="chip ${activeBin ? "" : "active"}" data-bin="" aria-pressed="${!activeBin}">${t("all")}</button>`]
    .concat(Object.keys(BINS).filter((k) => k !== "UNKNOWN").map((key) => `<button type="button" class="chip ${activeBin === key ? "active" : ""}" data-bin="${key}" aria-pressed="${activeBin === key}">
      <span aria-hidden="true">${BINS[key].icon}</span> ${escapeHtml(binLabel(key))}</button>`)).join("");
  $("guideFilters").querySelectorAll("[data-bin]").forEach((b) => b.addEventListener("click", () => {
    activeBin = b.dataset.bin || null;
    renderGuide();
  }));
  $("guideMaterials").innerHTML = [`<button type="button" class="chip small ${activeGroup ? "" : "active"}" data-group="" aria-pressed="${!activeGroup}">${t("all_materials")}</button>`]
    .concat(GROUPS.map((g) => `<button type="button" class="chip small ${activeGroup === g ? "active" : ""}" data-group="${g}" aria-pressed="${activeGroup === g}">${escapeHtml(t(`group_${g}`))}</button>`)).join("");
  $("guideMaterials").querySelectorAll("[data-group]").forEach((b) => b.addEventListener("click", () => {
    activeGroup = b.dataset.group || null;
    renderGuide();
  }));

  const suggest = query ? "" : chipRow("guideRecent", t("guide_recent"), readJSON(RECENT_KEY, [])) + chipRow("guideCommon", t("guide_common"), COMMON);
  $("guideList").innerHTML = (suggest ? `<li class="guide-suggestions">${suggest}</li>` : "") + (list.length
    ? list.map(itemHtml).join("")
    : `<li class="muted guide-empty">${t("guide_none")} <button type="button" class="link-btn" id="guideAskAi">${t("guide_ask_ai")}</button></li>`);
  $("guideCount").textContent = t("guide_count", { n: list.length });
  $("guideList").querySelectorAll("[data-query]").forEach((b) => b.addEventListener("click", () => {
    $("guideSearch").value = b.dataset.query;
    renderGuide();
  }));

  const askAi = $("guideAskAi");
  if (askAi) askAi.addEventListener("click", () => {
    $("textInput").value = $("guideSearch").value;
    document.getElementById("t-scan").click();
    document.getElementById("sortBtn").click();
  });

  clearTimeout(announceTimer);
  announceTimer = setTimeout(() => announce(t("guide_count", { n: list.length })), ANNOUNCE_DELAY_MS);
  clearTimeout(recentTimer);
  if (query && list.length) recentTimer = setTimeout(() => rememberSearch(query), SAVE_RECENT_AFTER_MS);
}

export async function initGuide() {
  $("guideSearch").addEventListener("input", renderGuide);
  // "toggle" doesn't bubble, so listen in the capture phase for any item being opened
  $("guideList").addEventListener("toggle", (e) => {
    if (e.target.open) recordLookup(e.target.querySelector(".guide-name")?.textContent || "");
  }, true);
  await loadGuide();
  renderGuide();
}
