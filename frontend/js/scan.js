// Scan tab: photo / voice / text input → sorted results.

import { MATERIAL_CHOICES, QUICK_ITEMS } from "./constants.js";
import { api } from "./api.js";
import { t, getLanguage } from "./i18n.js";
import { announce, speak, toast, vibrate, flash, listen, settings } from "./a11y.js";
import { recordItems, recordDisposal } from "./state.js";
import { ico } from "./constants.js";
import { $, escapeHtml, show, bin, binLabel, binSub, binIcon } from "./ui.js";
import { showSitesFor } from "./local.js";
import { openBarcodeScanner, openPhotoCamera, reviewPhotoFile } from "./camera.js";

const SLOW_AFTER_SECONDS = 8;
let inFlight = null; // { controller, timer } while a scan is running

const ELECTRONICS_PATTERN = /phone|laptop|computer|tablet|tv|television|monitor|charger|cable|electronic|printer|console|headphone|camera|e-waste/i;

let currentImage = null;
let lastResult = null;
let lastQuery = null; // what produced lastResult, so we can re-ask in another language

function usePhoto(dataUrl) {
  currentImage = dataUrl;
  $("preview").src = currentImage;
  show($("preview"));
  show($("dropHint"), false);
  show($("clearBtn"));
  classify();
}

// A picked, dropped or pasted photo opens in the review sheet (crop / retake / sort).
async function setImageFile(file) {
  if (!file) return;
  if (!file.type.startsWith("image/")) { showError(t("not_an_image")); return; }
  try {
    await reviewPhotoFile(file, usePhoto);
  } catch (e) {
    showError(e.message);
  }
}

// Numbered boxes on the photo, matching the numbered result cards (only where the AI placed an item).
function drawBoxes(items) {
  const show_ = Boolean(currentImage) && items.some((it) => it.box);
  $("boxes").innerHTML = show_ ? items.map((it, i) => {
    if (!it.box) return "";
    const [x, y, w, h] = it.box;
    return `<div class="obj-box" style="left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${h * 100}%;--bin:${bin(it.bin).color}"><span class="obj-num">${i + 1}</span></div>`;
  }).join("") : "";
  return show_;
}

export function clearImage() {
  currentImage = null;
  $("boxes").innerHTML = "";
  $("preview").removeAttribute("src");
  show($("preview"), false);
  show($("dropHint"));
  show($("clearBtn"), false);
  $("fileInput").value = "";
}

function showError(msg) {
  $("error").textContent = msg;
  show($("error"), Boolean(msg));
  if (msg) {
    announce(msg, true);
    toast(msg);
  }
}

export async function classify() {
  const text = $("textInput").value.trim();
  if (!currentImage && !text) {
    showError(t("need_input"));
    return;
  }
  showError("");
  show($("notice"), false);
  $("results").innerHTML = "";
  $("boxes").innerHTML = "";
  show($("summary"), false);
  show($("extras"), false);
  show($("productBox"), false);
  $("sortBtn").disabled = true;
  $("results").setAttribute("aria-busy", "true");
  startStages();
  try {
    const result = await api("/api/classify", { image: currentImage, text: text || null, language: getLanguage() },
      { signal: inFlight.controller.signal });
    lastQuery = { image: currentImage, text: text || null };
    lastResult = result;
    renderResults(result);
    if (result.saved) toast(`☁️ ${t("saved_to_history")}`);
    if (result.items.length) {
      recordItems(result.items);
      api("/api/stats", { bins: result.items.map((it) => it.bin) }).catch(() => { /* best effort */ });
    }
  } catch (e) {
    showError(e.name === "AbortError" ? t("cancelled") : e.message);
  } finally {
    stopStages();
    $("sortBtn").disabled = false;
    $("results").setAttribute("aria-busy", "false");
  }
}

// What's happening while a scan runs: a clear stage, elapsed seconds, and a way to stop.
function startStages() {
  const started = Date.now();
  const controller = new AbortController();
  $("loadingText").textContent = t("stage_identify");
  $("loadingTime").textContent = "";
  show($("cancelBtn"));
  show($("loading"));
  announce(t("stage_identify"));
  let saidSlow = false;
  const timer = setInterval(() => {
    const secs = Math.round((Date.now() - started) / 1000);
    if (secs >= 3) $("loadingTime").textContent = `${secs} s`;
    if (secs >= SLOW_AFTER_SECONDS && !saidSlow) {
      saidSlow = true;
      $("loadingText").textContent = t("stage_slow");
      announce(t("stage_slow"));
    }
  }, 1000);
  inFlight = { controller, timer };
}

function stopStages() {
  if (inFlight) clearInterval(inFlight.timer);
  inFlight = null;
  show($("loading"), false);
  show($("cancelBtn"), false);
}

export function scanAnother() {
  clearImage();
  $("textInput").value = "";
  $("results").innerHTML = "";
  show($("summary"), false);
  show($("extras"), false);
  show($("productBox"), false);
  show($("notice"), false);
  showError("");
  openCamera();
}

// Language changed after a scan: ask again in the new language (cached per language, not re-saved).
export async function retranslateResults() {
  if (!lastQuery || !lastResult?.items?.length) return;
  show($("loading"));
  $("results").setAttribute("aria-busy", "true");
  try {
    const result = await api("/api/classify", { ...lastQuery, language: getLanguage(), save: false });
    if (result.items?.length) {
      lastResult = result;
      renderResults(result, { quiet: true });
    }
  } catch (e) {
    renderResults(lastResult, { quiet: true }); // at least re-label the bins in the new language
  } finally {
    show($("loading"), false);
    $("results").setAttribute("aria-busy", "false");
  }
}

function siteTypeFor(item) {
  if (item.bin === "BROWN_COMPOST") return "food_scraps";
  if (item.bin === "DONATE_REUSE") return "textiles";
  if (item.bin === "SPECIAL_DROPOFF") {
    return ELECTRONICS_PATTERN.test(`${item.name} ${item.material}`) ? "electronics" : "special_waste";
  }
  return null;
}

// What the AI itself said about how sure it is (a label, not an invented percentage).
function certaintyLine(item) {
  const key = { clear: "certainty_clear", likely: "certainty_likely", unsure: "certainty_unsure" }[item.certainty];
  if (!key) return "";
  return `<p class="certainty ${item.certainty}">${t(key)}</p>`;
}

// Where the rule comes from and when it was last checked; exceptions behind a disclosure.
function ruleSource(item) {
  const r = item.rule;
  if (!r) return "";
  const checked = r.verified
    ? t("rule_checked", { date: new Date(`${r.verified}T12:00:00`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) })
    : t("rule_official_only");
  const exceptions = r.exceptions?.length
    ? `<details class="rule-exceptions"><summary>${t("rule_exceptions")}</summary><ul>${r.exceptions.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul></details>` : "";
  return `${exceptions}<p class="rule-source">${t("rule_source")}: <a href="${escapeHtml(r.source_url)}" target="_blank" rel="noopener">${escapeHtml(r.source_title)}</a> · ${checked}</p>`;
}

// "Not sure" asks for the material; every answer can be corrected the same way. No AI call.
function correctionPicker(item, i) {
  const open = item.bin === "UNKNOWN";
  const question = open ? `<p class="clarify-q">${escapeHtml(item.question || t("pick_material"))}</p>` : "";
  const buttons = MATERIAL_CHOICES.map(([value, label]) =>
    `<button type="button" class="chip" data-fix="${i}" data-category="${value}">${escapeHtml(label)}</button>`).join("");
  return `<details class="correct" ${open ? "open" : ""}><summary>${t(open ? "pick_material" : "wrong_answer")}</summary>${question}<div class="chips">${buttons}</div></details>`;
}

async function correctItem(index, category) {
  const item = lastResult?.items?.[index];
  if (!item) return;
  try {
    const fixed = await api("/api/decide", { category, name: item.name, material: item.material, soiled: item.soiled });
    lastResult.items[index] = { ...fixed, box: item.box };
    renderResults(lastResult, { quiet: true });
    announce(`${fixed.name}: ${binLabel(fixed.bin)}`);
  } catch (e) {
    $("notice").textContent = e.message;
    show($("notice"));
  }
}

function spokenSummary(item) {
  const steps = (item.prep_steps || []).join(". ");
  return `${item.name}: ${binLabel(item.bin)}. ${item.reason} ${steps}`.trim();
}

export function readAllResults() {
  if (!lastResult?.items?.length) return;
  speak(lastResult.items.map(spokenSummary).join(" … "));
}

function renderResults(result, { quiet = false } = {}) {
  const notices = [];
  if (result.fallback_reason) notices.push(result.fallback_reason);
  if (result.needs_better_photo || (!result.items.length && result.clarifying_question)) {
    notices.push(result.clarifying_question || t("need_input"));
  }
  if (notices.length) {
    $("notice").textContent = notices.join(" ");
    show($("notice"));
    announce(notices.join(" "), true);
  }
  if (!result.items.length) return;

  const numbered = drawBoxes(result.items);
  const cards = result.items.map((item, i) => {
    const b = bin(item.bin);
    const prep = item.prep_steps?.length
      ? `<div class="section-label">${t("prep")}</div>
         <ol class="prep">${item.prep_steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ol>` : "";
    const siteType = siteTypeFor(item);
    const findBtn = siteType
      ? `<button type="button" class="btn small find-btn" data-site="${siteType}">${ico("pin")} ${t(siteType === "food_scraps" ? "find_compost" : "find_dropoff")}</button>` : "";
    const mistake = item.common_mistake
      ? `<div class="mistake">${ico("alert")} <strong>${t("mistake")}:</strong> ${escapeHtml(item.common_mistake)}</div>` : "";
    return `
      <li class="result-card ${b.pattern}" style="--bin:${b.color}">
        <article aria-labelledby="res-${i}">
          <div class="result-head">
            ${binIcon(item.bin)}
            <div class="result-title">
              <span class="goes-in">${t("goes_in")}</span>
              <h3 id="res-${i}" class="result-bin">${binLabel(item.bin)}</h3>
              <span class="result-sub">${escapeHtml(binSub(item.bin))}</span>
            </div>
            <button class="icon-btn speak-btn" data-speak="${i}" aria-label="${t("read_aloud")}: ${escapeHtml(item.name)}">
              ${ico("volume")}
            </button>
          </div>
          <div class="result-body">
            <p class="item-name">${numbered && item.box ? `<span class="card-num" style="--bin:${b.color}" aria-hidden="true">${i + 1}</span>` : ""}<span aria-hidden="true">${b.icon}</span> ${escapeHtml(item.name)}
              ${item.material ? `<span class="material">${escapeHtml(item.material)}</span>` : ""}</p>
            <p>${escapeHtml(item.reason)}</p>
            ${prep}
            ${mistake}
            ${findBtn}
            ${item.bin !== "UNKNOWN" ? `<button type="button" class="btn small ghost done-btn" data-done="${i}" aria-pressed="false">${ico("target")} ${t("did_dispose")}</button>` : ""}
            ${item.inferred ? `<p class="inferred">${escapeHtml(t("barcode_inferred", { listed: item.listed_as || item.name }))}</p>` : ""}
            ${certaintyLine(item)}
            ${ruleSource(item)}
            ${correctionPicker(item, i)}
          </div>
        </article>
      </li>`;
  });
  $("results").innerHTML = cards.join("");

  // summary chips
  const counts = {};
  result.items.forEach((it) => { counts[it.bin] = (counts[it.bin] || 0) + 1; });
  $("summary").innerHTML = Object.entries(counts).map(([k, n]) =>
    `<span class="summary-pill" style="background:${bin(k).color}">${n} × ${escapeHtml(binLabel(k))}</span>`).join("");
  show($("summary"), result.items.length > 1);

  $("sceneText").textContent = result.scene_description || "";
  show($("scene"), Boolean(result.scene_description));
  $("funFactText").textContent = result.fun_fact || "";
  show($("funFact"), Boolean(result.fun_fact));
  show($("followUpAnswer"), false);
  show($("extras"));

  $("results").querySelectorAll("[data-done]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.getAttribute("aria-pressed") === "true") return;
      recordDisposal(lastResult.items[Number(btn.dataset.done)].bin);
      btn.setAttribute("aria-pressed", "true");
      btn.disabled = true;
      btn.lastChild.textContent = ` ${t("did_dispose_done")}`;
      announce(t("did_dispose_done"));
    });
  });
  $("results").querySelectorAll("[data-site]").forEach((btn) => {
    btn.addEventListener("click", () => showSitesFor(btn.dataset.site));
  });
  $("results").querySelectorAll("[data-fix]").forEach((btn) => {
    btn.addEventListener("click", () => correctItem(Number(btn.dataset.fix), btn.dataset.category));
  });
  $("results").querySelectorAll("[data-speak]").forEach((btn) => {
    btn.addEventListener("click", () => speak(spokenSummary(result.items[Number(btn.dataset.speak)])));
  });

  if (quiet) {
    announce(t("results_ready", { n: result.items.length }));
    return;
  }
  // multi-sensory feedback
  const first = result.items[0];
  const summaryText = `${t("results_ready", { n: result.items.length })} ` +
    result.items.map((it) => `${it.name}: ${binLabel(it.bin)}`).join("; ");
  announce(summaryText);
  vibrate(bin(first.bin).vibrate);
  flash(bin(first.bin).color);
  if (settings.autoRead) readAllResults();
  $("resultsHeading").focus();
}

async function followUp() {
  const q = $("followUpInput").value.trim();
  if (!q) return;
  const context = (lastResult?.items || []).map((it) => `${it.name} → ${it.bin}`).join("; ");
  $("followUpAnswer").textContent = "…";
  show($("followUpAnswer"));
  try {
    const res = await api("/api/ask", { question: q, context, language: getLanguage() });
    $("followUpAnswer").textContent = res.answer;
    announce(res.answer);
    if (settings.autoRead) speak(res.answer);
  } catch (e) {
    $("followUpAnswer").textContent = e.message;
  }
}

// ---------- barcode ----------
function productHtml(res) {
  const listed = res.packaging_listed?.length
    ? `<ul>${res.packaging_listed.map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>` : `<p class="muted">${t("barcode_none_listed")}</p>`;
  const head = res.found
    ? `<p><strong>${t("barcode_product")}:</strong> ${escapeHtml(res.product_name)}${res.brands ? ` · ${escapeHtml(res.brands)}` : ""} <span class="muted small">(${t("barcode_code")} ${escapeHtml(res.code)})</span></p>
       <div class="section-label">${t("barcode_listed")}</div>${listed}` : "";
  const message = res.message ? `<p>${escapeHtml(res.message)}</p>` : "";
  return `${head}${message}
    <p class="rule-source">${t("barcode_data_source")}: <a href="${escapeHtml(res.source.url)}" target="_blank" rel="noopener">${escapeHtml(res.source.title)}</a>
      · <a href="${escapeHtml(res.edit_url)}" target="_blank" rel="noopener">${t("barcode_fix")}</a></p>
    <button type="button" class="btn small" id="barcodePhotoBtn">${ico("camera")} ${t("barcode_photo")}</button>`;
}

export async function lookupBarcode(code) {
  clearImage();
  showError("");
  show($("notice"), false);
  $("results").innerHTML = "";
  show($("summary"), false);
  show($("extras"), false);
  $("loadingText").textContent = t("barcode_looking", { code });
  $("loadingTime").textContent = "";
  show($("loading"));
  announce(t("barcode_looking", { code }));
  try {
    const res = await api(`/api/barcode/${encodeURIComponent(code)}`);
    $("productBox").innerHTML = productHtml(res);
    show($("productBox"));
    $("barcodePhotoBtn").addEventListener("click", openCamera);
    lastQuery = null; // nothing to re-ask the AI in another language
    lastResult = { items: res.items, scene_description: "", needs_better_photo: false, clarifying_question: "" };
    if (res.items.length) {
      renderResults(lastResult);
      recordItems(res.items);
    } else if (res.found) {
      // No packaging listed: let the person pick the material; the verified rules decide from there.
      lastResult.items = [{
        name: res.product_name || t("barcode_product"), material: "", category: "unknown", soiled: "unknown",
        certainty: "unsure", ai_bin: "UNKNOWN", bin: "UNKNOWN", reason: "", prep_steps: [], common_mistake: "",
        rule: null, needs_confirmation: true, question: t("barcode_pick"),
      }];
      renderResults(lastResult);
      announce(res.message, true);
    } else {
      announce(res.message, true);
    }
  } catch (e) {
    showError(e.message);
  } finally {
    show($("loading"), false);
  }
}

export function scanBarcode() {
  openBarcodeScanner(lookupBarcode);
}

export function startVoice() {
  listen((text) => {
    clearImage();
    $("textInput").value = text;
    classify();
  }, $("voiceBtn"));
}

export function openCamera() {
  openPhotoCamera(usePhoto);
}

export function renderQuickChips() {
  $("quickChips").innerHTML = QUICK_ITEMS.map((q) => `<button type="button" class="chip">${escapeHtml(q)}</button>`).join("");
  $("quickChips").querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
    clearImage();
    $("textInput").value = chip.textContent;
    classify();
  }));
}

export function initScan() {
  const dz = $("dropzone");
  $("cameraBtn").addEventListener("click", openCamera);
  $("voiceBtn").addEventListener("click", startVoice);
  $("barcodeBtn").addEventListener("click", scanBarcode);
  dz.addEventListener("click", openCamera);
  dz.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openCamera(); }
  });
  $("fileInput").addEventListener("change", (e) => setImageFile(e.target.files[0]));
  $("clearBtn").addEventListener("click", clearImage);
  $("scanForm").addEventListener("submit", (e) => { e.preventDefault(); classify(); });
  $("readAllBtn").addEventListener("click", readAllResults);
  $("scanAnotherBtn").addEventListener("click", scanAnother);
  $("cancelBtn").addEventListener("click", () => inFlight?.controller.abort());
  $("followUpForm").addEventListener("submit", (e) => { e.preventDefault(); followUp(); });

  ["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
  dz.addEventListener("drop", (e) => setImageFile(e.dataTransfer.files[0]));
  document.addEventListener("paste", (e) => {
    const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
    if (file) setImageFile(file);
  });
  renderQuickChips();
}
