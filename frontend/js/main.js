// Entry point: tabs, settings dialog, language, keyboard shortcuts.

import { LANGUAGE_NAMES, setLanguage, getLanguage, applyTranslations, t } from "./i18n.js";
import { settings, saveSettings, applySettings, stopSpeaking, announce } from "./a11y.js";
import { TEXT_SCALE_STEP, MIN_TEXT_SCALE, MAX_TEXT_SCALE } from "./constants.js";
import { api } from "./api.js";
import { $, show } from "./ui.js";
import { initScan, startVoice, openCamera, readAllResults, retranslateResults } from "./scan.js";
import { initGuide, renderGuide } from "./guide.js";
import { initLocal, onLocalTabShown, refreshLocalLabels } from "./local.js";
import { initCommunity, renderCommunity } from "./community.js";
import { initAsk } from "./ask.js";
import { initCampus } from "./campus.js";
import { initQuiz, renderQuiz } from "./quiz.js";
import { initImpact, renderImpact } from "./impact.js";
import { initAccount, refreshAccountLabels } from "./account.js";
import { initCamera } from "./camera.js";

const TOGGLES = ["highContrast", "autoRead", "captions", "vibration", "flash", "reduceMotion", "readableFont"];

// ---------- tabs (WAI-ARIA tabs pattern, arrow-key navigation) ----------
const TAB_KEY = "binwise_tab"; // restore the open tab after a reload (same browser tab only)

function selectTab(btn, focus = false) {
  const tabs = [...document.querySelectorAll("[role=tab]")];
  tabs.forEach((b) => {
    const on = b === btn;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
    $(b.getAttribute("aria-controls")).hidden = !on;
  });
  if (focus) btn.focus();
  document.body.dataset.tab = btn.dataset.tab; // the big "Not sure which bin?" header only on Scan
  try { sessionStorage.setItem(TAB_KEY, btn.id); } catch { /* ignore */ }
  if (btn.dataset.tab === "impact") { renderImpact(); renderCommunity(); }
  if (btn.dataset.tab === "local") onLocalTabShown();
}

function initTabs() {
  const tabs = [...document.querySelectorAll("[role=tab]")];
  tabs.forEach((btn, i) => {
    btn.addEventListener("click", () => selectTab(btn));
    btn.addEventListener("keydown", (e) => {
      const dir = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (dir) {
        e.preventDefault();
        const rtl = document.documentElement.dir === "rtl" && (e.key === "ArrowRight" || e.key === "ArrowLeft");
        selectTab(tabs[(i + (rtl ? -dir : dir) + tabs.length) % tabs.length], true);
      } else if (e.key === "Home") { e.preventDefault(); selectTab(tabs[0], true); }
      else if (e.key === "End") { e.preventDefault(); selectTab(tabs[tabs.length - 1], true); }
    });
  });
}

// ---------- language ----------
function detectLanguage(available) {
  if (settings.language && available.includes(settings.language)) return settings.language;
  const browser = (navigator.language || "en").slice(0, 2);
  return available.includes(browser) ? browser : "en";
}

function changeLanguage(code) {
  setLanguage(code);
  settings.language = code;
  saveSettings();
  applySettings();
  applyTranslations();
  renderQuiz();
  renderImpact();
  refreshAccountLabels();
  renderGuide();
  refreshLocalLabels();
  if (!$("tab-impact").hidden) renderCommunity();
  retranslateResults();
  announce(`${t("language")}: ${LANGUAGE_NAMES[code]}`);
  document.dispatchEvent(new CustomEvent("binwise:language", { detail: code }));
}

// A signed-in account can bring its saved language to this device.
document.addEventListener("binwise:set-language", (e) => {
  const code = e.detail;
  if (code && code !== getLanguage() && LANGUAGE_NAMES[code] && [...$("language").options].some((o) => o.value === code)) {
    $("language").value = code;
    changeLanguage(code);
  }
});

// ---------- settings dialog ----------
function syncSettingsUI() {
  TOGGLES.forEach((key) => { $(`set-${key}`).checked = settings[key]; });
  $("textScaleValue").textContent = `${settings.textScale}%`;
  $("language").value = getLanguage();
}

function initSettings() {
  const dialog = $("a11yDialog");
  $("a11yBtn").addEventListener("click", () => { syncSettingsUI(); dialog.showModal(); });
  $("closeA11y").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });

  TOGGLES.forEach((key) => $(`set-${key}`).addEventListener("change", (e) => {
    settings[key] = e.target.checked;
    saveSettings();
    applySettings();
    if (key === "autoRead" && !e.target.checked) stopSpeaking();
  }));

  const step = (delta) => {
    settings.textScale = Math.min(MAX_TEXT_SCALE, Math.max(MIN_TEXT_SCALE, settings.textScale + delta));
    saveSettings();
    applySettings();
    syncSettingsUI();
    announce(`${t("text_size")}: ${settings.textScale}%`);
  };
  $("textSmaller").addEventListener("click", () => step(-TEXT_SCALE_STEP));
  $("textBigger").addEventListener("click", () => step(TEXT_SCALE_STEP));
  $("language").addEventListener("change", (e) => changeLanguage(e.target.value));
}

// ---------- keyboard shortcuts (ignored while typing) ----------
function initShortcuts() {
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName);
    if (e.key === "Escape") stopSpeaking();
    if (typing || e.ctrlKey || e.metaKey || e.altKey || $("a11yDialog").open || $("accountDialog").open || $("aboutDialog").open || $("cameraDialog").open) return;
    const scanTab = document.querySelector("[data-tab=scan]");
    if (e.key === "/") { e.preventDefault(); selectTab(scanTab); $("textInput").focus(); }
    else if (e.key === "c") { selectTab(scanTab); openCamera(); }
    else if (e.key === "v") { selectTab(scanTab); startVoice(); }
    else if (e.key === "r") readAllResults();
  });
}

// ---------- about ----------
function initAbout() {
  const dialog = $("aboutDialog");
  $("aboutBtn").addEventListener("click", () => dialog.showModal());
  $("closeAbout").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
}

// ---------- boot ----------
async function init() {
  let languages = Object.keys(LANGUAGE_NAMES);
  try {
    const health = await api("/api/health");
    show($("modeBadge"), health.demo_mode);
    languages = health.languages.filter((l) => LANGUAGE_NAMES[l]);
  } catch { /* backend offline: UI still works */ }

  $("language").innerHTML = languages.map((code) =>
    `<option value="${code}" lang="${code}">${LANGUAGE_NAMES[code]}</option>`).join("");
  setLanguage(detectLanguage(languages));
  applySettings();
  applyTranslations();

  initTabs();
  initSettings();
  initCamera();
  initScan();
  // "Search" on the Scan screen opens the guide with its search box focused (works offline, no AI).
  $("searchAltBtn")?.addEventListener("click", () => {
    selectTab($("t-guide"));
    const box = $("guideSearch");
    const typed = $("textInput")?.value.trim();
    if (typed && !box.value) { box.value = typed; box.dispatchEvent(new Event("input", { bubbles: true })); }
    box.focus();
  });
  initAsk();
  initQuiz();
  initImpact();
  initAccount();
  initGuide();
  initLocal();
  initCommunity();
  initCampus();
  initAbout();
  initShortcuts();
  if ("speechSynthesis" in window) speechSynthesis.getVoices(); // warm up voice list
  restoreTab();
  initOffline();
}

function restoreTab() {
  let id = null;
  try { id = sessionStorage.getItem(TAB_KEY); } catch { /* ignore */ }
  const btn = id && document.getElementById(id);
  if (btn && btn.getAttribute("role") === "tab" && btn.id !== "t-scan") selectTab(btn);
}

// Offline: a banner says what still works; the service worker keeps the app shell and guide available.
function initOffline() {
  const update = () => show($("offlineBanner"), !navigator.onLine);
  window.addEventListener("online", update);
  window.addEventListener("offline", update);
  update();
  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/sw.js").catch(() => { /* the app still works online */ });
  }
}

init();
