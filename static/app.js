"use strict";

// ---------- constants ----------
const MAX_IMAGE_SIDE = 1024;
const JPEG_QUALITY = 0.8;
const MAX_HISTORY = 30;
const STORAGE_KEY = "binwise_state_v1";
const LANGUAGE_KEY = "binwise_language";
const DAY_MS = 24 * 60 * 60 * 1000;

const BINS = {
  BLUE_RECYCLING: { label: "Blue bin", sub: "Metal · Glass · Plastic · Cartons", color: "var(--blue)", emoji: "🔵", diverted: true },
  GREEN_PAPER:    { label: "Green bin", sub: "Paper · Cardboard", color: "var(--green)", emoji: "🟢", diverted: true },
  BROWN_COMPOST:  { label: "Brown bin", sub: "Compost · Food scraps", color: "var(--brown)", emoji: "🟤", diverted: true },
  TRASH:          { label: "Trash", sub: "Landfill", color: "var(--trash)", emoji: "⚫", diverted: false },
  SPECIAL_DROPOFF:{ label: "Special drop-off", sub: "E-waste · Batteries · Hazardous", color: "var(--special)", emoji: "🟠", diverted: true },
  DONATE_REUSE:   { label: "Donate / Reuse", sub: "Give it a second life", color: "var(--donate)", emoji: "🟣", diverted: true },
};

const QUICK_ITEMS = ["Greasy pizza box", "Iced coffee cup with lid & straw", "Chip bag", "Old phone charger",
  "Styrofoam takeout box", "Banana peel", "Amazon box", "Vape pen", "Broken drinking glass"];

const QUIZ_ITEMS = [
  { name: "Greasy pizza box", emoji: "🍕", bin: "BROWN_COMPOST", why: "Grease ruins paper recycling, but food-soiled paper is compostable." },
  { name: "Plastic water bottle", emoji: "🧴", bin: "BLUE_RECYCLING", why: "Rigid plastic bottles go blue. Cap can stay on." },
  { name: "Foam takeout container", emoji: "🥡", bin: "TRASH", why: "NYC doesn't recycle plastic foam." },
  { name: "Cereal box", emoji: "🥣", bin: "GREEN_PAPER", why: "Clean smooth cardboard goes green." },
  { name: "Banana peel", emoji: "🍌", bin: "BROWN_COMPOST", why: "All food scraps go in the brown bin." },
  { name: "Old laptop", emoji: "💻", bin: "SPECIAL_DROPOFF", why: "Electronics are illegal to trash in NYC." },
  { name: "Milk carton", emoji: "🥛", bin: "BLUE_RECYCLING", why: "Cartons go with metal, glass & plastic — not paper!" },
  { name: "Chip bag", emoji: "🥔", bin: "TRASH", why: "Shiny plastic film isn't recyclable curbside." },
  { name: "Used napkin", emoji: "🧻", bin: "BROWN_COMPOST", why: "Food-soiled paper composts." },
  { name: "Glass pasta sauce jar", emoji: "🫙", bin: "BLUE_RECYCLING", why: "Glass bottles and jars go blue. Rinse it." },
  { name: "Broken drinking glass", emoji: "🥃", bin: "TRASH", why: "Only glass bottles & jars are recyclable; wrap it safely." },
  { name: "Lithium-ion battery", emoji: "🔋", bin: "SPECIAL_DROPOFF", why: "Fire hazard — stores that sell them must take them back." },
  { name: "Wearable hoodie", emoji: "🧥", bin: "DONATE_REUSE", why: "Usable clothing should be donated." },
  { name: "Aluminum foil tray", emoji: "🍽️", bin: "BLUE_RECYCLING", why: "Foil wrap and trays are metal — blue bin." },
  { name: "Plastic shopping bag", emoji: "🛍️", bin: "SPECIAL_DROPOFF", why: "Bags jam machines — use a store take-back bin." },
  { name: "Junk mail", emoji: "✉️", bin: "GREEN_PAPER", why: "Mail and envelopes (even window ones) go green." },
  { name: "Coffee grounds", emoji: "☕", bin: "BROWN_COMPOST", why: "Grounds and paper filters compost." },
  { name: "Toothpaste tube", emoji: "🪥", bin: "TRASH", why: "Squeeze tubes aren't accepted in NYC recycling." },
];

// ---------- state ----------
const $ = (id) => document.getElementById(id);
let currentImage = null;
let lastResult = null;
let demoMode = false;
let quizIndex = 0;
let quizAnswered = false;

function defaultState() {
  return { items: 0, byBin: {}, history: [], days: [], quizRight: 0, quizTotal: 0 };
}

function loadState() {
  try {
    return { ...defaultState(), ...JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") };
  } catch {
    return defaultState();
  }
}

function saveState() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch { /* storage may be blocked */ }
}

let state = loadState();

// ---------- utils ----------
function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function show(el, on = true) { el.classList.toggle("hidden", !on); }

function language() { return $("language").value || "English"; }

async function api(path, body) {
  const res = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}

function resizeImage(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Couldn't read that file."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("That doesn't look like an image."));
      img.onload = () => {
        const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", JPEG_QUALITY));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

function speak(text) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}

// ---------- tabs ----------
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${btn.dataset.tab}`));
    if (btn.dataset.tab === "impact") renderImpact();
  });
});

// ---------- scan ----------
async function setImageFile(file) {
  if (!file) return;
  try {
    currentImage = await resizeImage(file);
    $("preview").src = currentImage;
    show($("preview"));
    show($("dropHint"), false);
    show($("clearBtn"));
    classify();
  } catch (e) {
    showError(e.message);
  }
}

function clearImage() {
  currentImage = null;
  $("preview").removeAttribute("src");
  show($("preview"), false);
  show($("dropHint"));
  show($("clearBtn"), false);
  $("fileInput").value = "";
}

function showError(msg) {
  $("error").textContent = msg;
  show($("error"), !!msg);
}

async function classify() {
  const text = $("textInput").value.trim();
  if (!currentImage && !text) {
    showError("Take a photo or type what you're throwing away.");
    return;
  }
  showError("");
  show($("notice"), false);
  show($("loading"));
  $("results").innerHTML = "";
  show($("funFact"), false);
  show($("followUp"), false);
  $("sortBtn").disabled = true;
  try {
    const result = await api("/api/classify", { image: currentImage, text: text || null, language: language() });
    lastResult = result;
    renderResults(result);
    recordScan(result);
  } catch (e) {
    showError(e.message);
  } finally {
    show($("loading"), false);
    $("sortBtn").disabled = false;
  }
}

function renderResults(result) {
  const notices = [];
  if (result.fallback_reason) notices.push(result.fallback_reason);
  if (result.needs_better_photo || (!result.items.length && result.clarifying_question)) {
    notices.push(result.clarifying_question || "I couldn't spot anything to sort. Try a closer, brighter photo.");
  }
  if (notices.length) {
    $("notice").textContent = notices.join(" ");
    show($("notice"));
  }

  const cards = result.items.map((item, i) => {
    const bin = BINS[item.bin] || BINS.TRASH;
    const conf = Math.round(Math.max(0, Math.min(1, item.confidence)) * 100);
    const prep = item.prep_steps?.length
      ? `<ul class="prep">${item.prep_steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>` : "";
    const mistake = item.common_mistake ? `<div class="mistake">⚠️ Common mistake: ${escapeHtml(item.common_mistake)}</div>` : "";
    const unsure = conf < 60 ? " — not sure, double-check" : "";
    return `
      <article class="result-card" style="--bin-color:${bin.color}">
        <div class="result-head">
          <div>
            <div class="result-bin">${bin.emoji} ${bin.label}</div>
            <div class="result-name">${escapeHtml(item.name)} · <span class="small">${escapeHtml(bin.sub)}</span></div>
          </div>
          <button class="speak" data-speak="${i}" title="Read aloud">🔊</button>
        </div>
        <div class="result-body">
          <p>${escapeHtml(item.reason)}</p>
          ${prep}
          ${mistake}
          <div class="confidence">
            <span>Confidence ${conf}%${unsure}</span>
            <div class="conf-bar"><div class="conf-fill" style="width:${conf}%"></div></div>
          </div>
        </div>
      </article>`;
  });

  if (result.items.length > 1) {
    const counts = {};
    result.items.forEach((it) => { counts[it.bin] = (counts[it.bin] || 0) + 1; });
    const pills = Object.entries(counts).map(([b, n]) => {
      const bin = BINS[b] || BINS.TRASH;
      return `<span class="summary-pill" style="background:${bin.color}">${n} → ${bin.label}</span>`;
    }).join("");
    cards.unshift(`<div class="summary">${pills}</div>`);
  }
  $("results").innerHTML = cards.join("");

  $("results").querySelectorAll("[data-speak]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const it = result.items[Number(btn.dataset.speak)];
      const bin = BINS[it.bin] || BINS.TRASH;
      speak(`${it.name}: ${bin.label}. ${it.reason} ${(it.prep_steps || []).join(". ")}`);
    });
  });

  if (result.fun_fact) {
    $("funFact").innerHTML = `💡 <strong>Did you know?</strong> ${escapeHtml(result.fun_fact)}`;
    show($("funFact"));
  }
  if (result.items.length) {
    show($("followUp"));
    show($("followUpAnswer"), false);
  }
}

function todayKey() { return new Date().toISOString().slice(0, 10); }

function recordScan(result) {
  if (!result.items.length) return;
  const bins = result.items.map((it) => it.bin);
  state.items += bins.length;
  bins.forEach((b) => { state.byBin[b] = (state.byBin[b] || 0) + 1; });
  state.history.unshift({ t: Date.now(), items: result.items.map((it) => ({ name: it.name, bin: it.bin })) });
  state.history = state.history.slice(0, MAX_HISTORY);
  const today = todayKey();
  if (!state.days.includes(today)) state.days.push(today);
  saveState();
  api("/api/stats", { bins }).catch(() => { /* community stats are best-effort */ });
}

$("cameraBtn").addEventListener("click", () => $("fileInput").click());
$("dropzone").addEventListener("click", () => $("fileInput").click());
$("dropzone").addEventListener("keydown", (e) => { if (e.key === "Enter") $("fileInput").click(); });
$("fileInput").addEventListener("change", (e) => setImageFile(e.target.files[0]));
$("clearBtn").addEventListener("click", clearImage);
$("sortBtn").addEventListener("click", classify);
$("textInput").addEventListener("keydown", (e) => { if (e.key === "Enter") classify(); });

["dragenter", "dragover"].forEach((ev) => $("dropzone").addEventListener(ev, (e) => {
  e.preventDefault(); $("dropzone").classList.add("drag");
}));
["dragleave", "drop"].forEach((ev) => $("dropzone").addEventListener(ev, (e) => {
  e.preventDefault(); $("dropzone").classList.remove("drag");
}));
$("dropzone").addEventListener("drop", (e) => setImageFile(e.dataTransfer.files[0]));
document.addEventListener("paste", (e) => {
  const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (file) setImageFile(file);
});

$("quickChips").innerHTML = QUICK_ITEMS.map((q) => `<button class="chip">${escapeHtml(q)}</button>`).join("");
$("quickChips").querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
  clearImage();
  $("textInput").value = chip.textContent;
  classify();
}));

// follow-up on a scan
async function followUp() {
  const q = $("followUpInput").value.trim();
  if (!q) return;
  const context = (lastResult?.items || []).map((it) => `${it.name} → ${it.bin}`).join("; ");
  $("followUpAnswer").textContent = "Thinking…";
  show($("followUpAnswer"));
  try {
    const res = await api("/api/ask", { question: q, context, language: language() });
    $("followUpAnswer").textContent = res.answer;
  } catch (e) {
    $("followUpAnswer").textContent = e.message;
  }
}
$("followUpBtn").addEventListener("click", followUp);
$("followUpInput").addEventListener("keydown", (e) => { if (e.key === "Enter") followUp(); });

// ---------- ask ----------
function addMsg(text, who) {
  const div = document.createElement("div");
  div.className = `msg ${who}`;
  div.textContent = text;
  $("chatLog").appendChild(div);
  div.scrollIntoView({ behavior: "smooth", block: "end" });
  return div;
}

$("askForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("askInput").value.trim();
  if (!q) return;
  $("askInput").value = "";
  addMsg(q, "user");
  const pending = addMsg("…", "bot");
  try {
    const res = await api("/api/ask", { question: q, language: language() });
    pending.textContent = res.answer;
  } catch (err) {
    pending.textContent = err.message;
  }
});

// ---------- quiz ----------
function shuffle(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

let quizDeck = shuffle(QUIZ_ITEMS);

function renderQuiz() {
  if (quizIndex >= quizDeck.length) { quizDeck = shuffle(QUIZ_ITEMS); quizIndex = 0; }
  const q = quizDeck[quizIndex];
  quizAnswered = false;
  $("quizEmoji").textContent = q.emoji;
  $("quizItem").textContent = q.name;
  show($("quizFeedback"), false);
  show($("quizNext"), false);
  $("quizOptions").innerHTML = Object.entries(BINS).map(([key, b]) =>
    `<button class="quiz-opt" data-bin="${key}" style="background:${b.color}">${b.emoji} ${b.label}</button>`).join("");
  $("quizOptions").querySelectorAll(".quiz-opt").forEach((btn) => btn.addEventListener("click", () => answerQuiz(btn.dataset.bin)));
  updateQuizScore();
}

function answerQuiz(choice) {
  if (quizAnswered) return;
  quizAnswered = true;
  const q = quizDeck[quizIndex];
  const correct = choice === q.bin;
  state.quizTotal += 1;
  if (correct) state.quizRight += 1;
  saveState();
  $("quizOptions").querySelectorAll(".quiz-opt").forEach((btn) => {
    if (btn.dataset.bin === q.bin) btn.classList.add("right");
    else btn.classList.add("wrong");
  });
  $("quizFeedback").innerHTML = `${correct ? "✅ <strong>Nice!</strong>" : `❌ <strong>It's ${BINS[q.bin].label}.</strong>`} ${escapeHtml(q.why)}`;
  show($("quizFeedback"));
  show($("quizNext"));
  updateQuizScore();
}

function updateQuizScore() {
  $("quizScore").textContent = state.quizTotal ? `${state.quizRight}/${state.quizTotal} correct` : "";
}

$("quizNext").addEventListener("click", () => { quizIndex += 1; renderQuiz(); });

// ---------- impact ----------
function streak() {
  const days = new Set(state.days);
  let count = 0;
  let d = new Date();
  if (!days.has(d.toISOString().slice(0, 10))) d = new Date(d.getTime() - DAY_MS);
  while (days.has(d.toISOString().slice(0, 10))) {
    count += 1;
    d = new Date(d.getTime() - DAY_MS);
  }
  return count;
}

async function renderImpact() {
  const diverted = Object.entries(state.byBin).reduce((sum, [b, n]) => sum + (BINS[b]?.diverted ? n : 0), 0);
  $("statItems").textContent = state.items;
  $("statDiverted").textContent = diverted;
  $("statStreak").textContent = streak();
  $("statQuiz").textContent = state.quizTotal ? `${Math.round((state.quizRight / state.quizTotal) * 100)}%` : "–";

  const max = Math.max(1, ...Object.values(state.byBin));
  $("binBars").innerHTML = Object.entries(BINS).map(([key, b]) => {
    const n = state.byBin[key] || 0;
    return `<div class="bin-bar"><span>${b.emoji} ${b.label}</span>
      <div class="bin-track"><div class="bin-fill" style="width:${(n / max) * 100}%;background:${b.color}"></div></div>
      <strong>${n}</strong></div>`;
  }).join("");

  $("history").innerHTML = state.history.length
    ? state.history.map((h) => `<li><span>${h.items.map((it) => `${(BINS[it.bin] || BINS.TRASH).emoji} ${escapeHtml(it.name)}`).join(", ")}</span>
        <span class="muted">${new Date(h.t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</span></li>`).join("")
    : `<li class="muted">No scans yet — go sort something!</li>`;

  try {
    const comm = await api("/api/stats");
    $("commItems").textContent = comm.total_items;
    $("commScans").textContent = comm.scans;
  } catch { /* offline is fine */ }
}

$("resetBtn").addEventListener("click", () => {
  state = defaultState();
  saveState();
  renderImpact();
  updateQuizScore();
});

// ---------- init ----------
async function init() {
  try {
    const health = await api("/api/health");
    demoMode = health.demo_mode;
    show($("modeBadge"), demoMode);
    let saved = "English";
    try { saved = localStorage.getItem(LANGUAGE_KEY) || "English"; } catch { /* ignore */ }
    $("language").innerHTML = health.languages.map((l) => `<option ${l === saved ? "selected" : ""}>${escapeHtml(l)}</option>`).join("");
  } catch {
    $("language").innerHTML = "<option>English</option>";
  }
  $("language").addEventListener("change", () => {
    try { localStorage.setItem(LANGUAGE_KEY, language()); } catch { /* ignore */ }
  });
  renderQuiz();
}

init();
