// Guide tab: instant, offline A–Z search of NYC sorting rules (no AI call).

import { BINS } from "./constants.js";
import { GUIDE_ITEMS } from "./guide-data.js";
import { t } from "./i18n.js";
import { announce } from "./a11y.js";
import { $, escapeHtml, bin, binLabel } from "./ui.js";

const ANNOUNCE_DELAY_MS = 600;
let activeBin = null;
let announceTimer = null;

// "battery" should find "batteries", "cups" should find "cup"
function variants(word) {
  const v = [word];
  if (word.endsWith("ies")) v.push(word.slice(0, -3) + "y");
  else if (word.endsWith("y")) v.push(word.slice(0, -1) + "ies");
  if (word.endsWith("es")) v.push(word.slice(0, -2));
  if (word.endsWith("s")) v.push(word.slice(0, -1));
  return v;
}

function matches(item, query) {
  if (activeBin && item.bin !== activeBin) return false;
  return !query || query.split(/\s+/).every((word) => variants(word).some((w) => item.search.includes(w)));
}

export function renderGuide() {
  const query = $("guideSearch").value.trim().toLowerCase();
  const list = GUIDE_ITEMS.filter((it) => matches(it, query));
  $("guideFilters").innerHTML = [`<button type="button" class="chip ${activeBin ? "" : "active"}" data-bin="" aria-pressed="${!activeBin}">${t("all")}</button>`]
    .concat(Object.keys(BINS).map((key) => `<button type="button" class="chip ${activeBin === key ? "active" : ""}" data-bin="${key}" aria-pressed="${activeBin === key}">
      <span aria-hidden="true">${BINS[key].icon}</span> ${escapeHtml(binLabel(key))}</button>`)).join("");
  $("guideFilters").querySelectorAll("[data-bin]").forEach((b) => b.addEventListener("click", () => {
    activeBin = b.dataset.bin || null;
    renderGuide();
  }));

  $("guideList").innerHTML = list.length
    ? list.map((it) => `<li class="guide-item" style="--bin:${bin(it.bin).color}">
        <span class="guide-dot ${bin(it.bin).pattern}" aria-hidden="true">${bin(it.bin).icon}</span>
        <div class="guide-text">
          <div class="guide-name">${escapeHtml(it.name)}</div>
          <div class="guide-tip">${escapeHtml(it.tip)}</div>
        </div>
        <span class="guide-bin">${escapeHtml(binLabel(it.bin))}</span>
      </li>`).join("")
    : `<li class="muted guide-empty">${t("guide_none")} <button type="button" class="link-btn" id="guideAskAi">${t("guide_ask_ai")}</button></li>`;
  $("guideCount").textContent = t("guide_count", { n: list.length });

  const askAi = $("guideAskAi");
  if (askAi) askAi.addEventListener("click", () => {
    $("textInput").value = $("guideSearch").value;
    document.getElementById("t-scan").click();
    document.getElementById("sortBtn").click();
  });

  clearTimeout(announceTimer);
  announceTimer = setTimeout(() => announce(t("guide_count", { n: list.length })), ANNOUNCE_DELAY_MS);
}

export function initGuide() {
  $("guideSearch").addEventListener("input", renderGuide);
  renderGuide();
}
