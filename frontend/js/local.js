// Local tab: map of nearest NYC drop-off sites + your DSNY pickup schedule (with calendar reminders).

import { api } from "./api.js";
import { t } from "./i18n.js";
import { announce, toast } from "./a11y.js";
import { $, escapeHtml, show } from "./ui.js";

const LEAFLET_JS = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js";
const LEAFLET_CSS = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css";
const TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · Data: NYC Open Data / DSNY';
const NYC_CENTER = [40.7128, -74.006];
const DEFAULT_ZOOM = 11;
const NEAR_ZOOM = 14;
const LIST_SIZE = 10;
const FIT_NEAREST = 3; // zoom the map to you + the 3 closest sites
const GEO_TIMEOUT_MS = 10000;
const REMINDER_HOUR = 20; // 8 pm the evening before pickup
const LOCATION_KEY = "binwise_location_v1";

export const SITE_TYPES = {
  food_scraps: { icon: "🍂", color: "#8a5426" },
  electronics: { icon: "🔌", color: "#c96500" },
  textiles: { icon: "👕", color: "#7b3fa0" },
  special_waste: { icon: "⚠️", color: "#b3261e" },
};

const DAY_CODES = { Sun: "SU", Mon: "MO", Tue: "TU", Wed: "WE", Thu: "TH", Fri: "FR", Sat: "SA" };
const DAY_INDEX = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };
const PREV_DAY = { SU: "SA", MO: "SU", TU: "MO", WE: "TU", TH: "WE", FR: "TH", SA: "FR" };

let leafletPromise = null;
let map = null;
let markersLayer = null;
let youMarker = null;
let activeType = "food_scraps";
let here = loadLocation();
let lastSchedule = null;

function loadLocation() {
  try { return JSON.parse(localStorage.getItem(LOCATION_KEY) || "null"); } catch { return null; }
}

function saveLocation(loc) {
  here = loc;
  try { localStorage.setItem(LOCATION_KEY, JSON.stringify(loc)); } catch { /* ignore */ }
}

function loadLeaflet() {
  if (window.L) return Promise.resolve(window.L);
  if (!leafletPromise) {
    leafletPromise = new Promise((resolve, reject) => {
      const css = document.createElement("link");
      css.rel = "stylesheet";
      css.href = LEAFLET_CSS;
      document.head.appendChild(css);
      const js = document.createElement("script");
      js.src = LEAFLET_JS;
      js.onload = () => resolve(window.L);
      js.onerror = () => reject(new Error("map library failed to load"));
      document.head.appendChild(js);
    });
  }
  return leafletPromise;
}

async function ensureMap() {
  if (map) return map;
  const L = await loadLeaflet();
  map = L.map("map", { zoomControl: true, attributionControl: true }).setView(NYC_CENTER, DEFAULT_ZOOM);
  L.tileLayer(TILE_URL, { maxZoom: 19, attribution: TILE_ATTRIBUTION }).addTo(map);
  markersLayer = L.layerGroup().addTo(map);
  return map;
}

function pin(L, type) {
  const st = SITE_TYPES[type];
  return L.divIcon({
    className: "site-pin",
    html: `<span style="--pin:${st.color}"><i>${st.icon}</i></span>`,
    iconSize: [34, 34],
    iconAnchor: [17, 34],
    popupAnchor: [0, -30],
  });
}

function directionsUrl(site) {
  return `https://www.google.com/maps/dir/?api=1&destination=${site.lat},${site.lng}`;
}

function siteHtml(site) {
  return `<strong>${escapeHtml(site.name)}</strong><br>${escapeHtml(site.address)}
    ${site.hours ? `<br><span class="muted">🕒 ${escapeHtml(site.hours)}</span>` : ""}
    ${site.notes ? `<br><span class="muted">${escapeHtml(site.notes)}</span>` : ""}
    <br><a href="${directionsUrl(site)}" target="_blank" rel="noopener">${t("directions")} ↗</a>`;
}

// ---------- drop-off sites ----------
async function loadSites() {
  renderTypeChips();
  if (!here) {
    $("siteList").innerHTML = `<li class="muted">${t("local_need_location")}</li>`;
    return;
  }
  $("siteList").innerHTML = `<li class="muted">${t("loading_sites")}</li>`;
  try {
    const L = await loadLeaflet().catch(() => null);
    const data = await api(`/api/local/sites?type=${activeType}&lat=${here.lat}&lng=${here.lng}&limit=${LIST_SIZE}`);
    const sites = data.sites;
    $("siteList").innerHTML = sites.map((s, i) => `<li class="site-item">
        <button type="button" class="site-main" data-i="${i}">
          <span class="site-name">${escapeHtml(s.name)}</span>
          <span class="site-addr">${escapeHtml(s.address)}</span>
          ${s.hours ? `<span class="site-hours">🕒 ${escapeHtml(s.hours)}</span>` : ""}
        </button>
        <div class="site-side">
          <span class="site-dist">${s.miles} ${t("miles")}</span>
          <a class="btn small" href="${directionsUrl(s)}" target="_blank" rel="noopener">${t("directions")}</a>
        </div>
      </li>`).join("") || `<li class="muted">${t("no_sites")}</li>`;
    announce(t("sites_found", { n: sites.length }));

    if (L && map) {
      markersLayer.clearLayers();
      const markers = sites.map((s) => L.marker([s.lat, s.lng], { icon: pin(L, activeType), title: s.name })
        .bindPopup(siteHtml(s)).addTo(markersLayer));
      map.invalidateSize();
      const bounds = L.latLngBounds([[here.lat, here.lng], ...sites.slice(0, FIT_NEAREST).map((s) => [s.lat, s.lng])]);
      map.fitBounds(bounds, { padding: [30, 30], maxZoom: NEAR_ZOOM });
      $("siteList").querySelectorAll(".site-main").forEach((b) => b.addEventListener("click", () => {
        const m = markers[Number(b.dataset.i)];
        map.setView(m.getLatLng(), NEAR_ZOOM + 2);
        m.openPopup();
        $("map").scrollIntoView({ behavior: "smooth", block: "center" });
      }));
    }
  } catch (e) {
    $("siteList").innerHTML = `<li class="error">${escapeHtml(e.message)}</li>`;
  }
}

function renderTypeChips() {
  $("siteTypes").innerHTML = Object.entries(SITE_TYPES).map(([key, st]) =>
    `<button type="button" class="chip ${key === activeType ? "active" : ""}" data-type="${key}" aria-pressed="${key === activeType}">
      <span aria-hidden="true">${st.icon}</span> ${t(`site_${key}`)}</button>`).join("");
  $("siteTypes").querySelectorAll("[data-type]").forEach((b) => b.addEventListener("click", () => {
    activeType = b.dataset.type;
    loadSites();
  }));
}

// ---------- pickup schedule ----------
function parseDays(text) {
  return (text || "").split(/[,\s]+/).map((d) => d.slice(0, 3)).filter((d) => d in DAY_INDEX);
}

function nextDate(days) {
  const now = new Date();
  for (let i = 0; i < 8; i++) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
    if (days.some((day) => DAY_INDEX[day] === d.getDay()) && (i > 0 || now.getHours() < 6)) return d;
  }
  return null;
}

function scheduleRow(key, icon, text) {
  const days = parseDays(text);
  const next = nextDate(days);
  const nextText = next ? next.toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" }) : "–";
  return `<li class="sched-row"><span class="sched-icon" aria-hidden="true">${icon}</span>
    <span class="sched-label">${t(`sched_${key}`)}</span>
    <span class="sched-days">${escapeHtml(text || "–")}</span>
    <span class="sched-next">${t("next")}: <strong>${escapeHtml(nextText)}</strong></span></li>`;
}

async function loadSchedule() {
  if (!here) return;
  $("schedule").innerHTML = `<p class="muted">${t("loading_schedule")}</p>`;
  try {
    const s = await api(`/api/local/schedule?lat=${here.lat}&lng=${here.lng}`);
    lastSchedule = s;
    $("schedule").innerHTML = `<p class="muted small">${escapeHtml(here.label || "")} · DSNY ${escapeHtml(s.section)}</p>
      <ul class="sched-list">
        ${scheduleRow("trash", "🗑️", s.trash)}
        ${scheduleRow("recycling", "♻️", s.recycling)}
        ${scheduleRow("compost", "🟤", s.compost)}
        ${scheduleRow("bulk", "🛋️", s.bulk)}
      </ul>
      <p class="muted small">${t("sched_note")}</p>`;
    show($("icsBtn"), true);
    announce(`${t("sched_recycling")}: ${s.recycling}. ${t("sched_trash")}: ${s.trash}.`);
  } catch (e) {
    $("schedule").innerHTML = `<p class="error">${escapeHtml(e.message)}</p>`;
    show($("icsBtn"), false);
  }
}

// Weekly reminders the evening before each pickup, as a calendar file (works with Apple, Google, Outlook).
function downloadCalendar() {
  if (!lastSchedule) return;
  const pad = (n) => String(n).padStart(2, "0");
  const now = new Date();
  const stamp = `${now.getUTCFullYear()}${pad(now.getUTCMonth() + 1)}${pad(now.getUTCDate())}T${pad(now.getUTCHours())}${pad(now.getUTCMinutes())}00Z`;
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const dt = `${start.getFullYear()}${pad(start.getMonth() + 1)}${pad(start.getDate())}T${pad(REMINDER_HOUR)}0000`;
  const kinds = [["trash", lastSchedule.trash], ["recycling", lastSchedule.recycling], ["compost", lastSchedule.compost]];
  const events = kinds.filter(([, days]) => parseDays(days).length).map(([key, days], i) => {
    const byday = parseDays(days).map((d) => PREV_DAY[DAY_CODES[d]]).join(",");
    return ["BEGIN:VEVENT", `UID:binwise-${key}-${now.getTime()}-${i}@binwise`, `DTSTAMP:${stamp}`,
      `DTSTART;TZID=America/New_York:${dt}`, "DURATION:PT15M", `RRULE:FREQ=WEEKLY;BYDAY=${byday}`,
      `SUMMARY:BinWise: put out ${t(`sched_${key}`)} tonight`,
      "DESCRIPTION:DSNY picks up tomorrow. Set out after 4 PM (or 6 PM in bags). binwise",
      "BEGIN:VALARM", "TRIGGER:PT0M", "ACTION:DISPLAY", "DESCRIPTION:Put your bins out", "END:VALARM",
      "END:VEVENT"].join("\r\n");
  });
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//BinWise//NYC//EN", "CALSCALE:GREGORIAN", ...events, "END:VCALENDAR"].join("\r\n");
  const url = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "binwise-pickup-reminders.ics" });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(t("ics_done"));
}

// ---------- location ----------
async function setLocation(loc) {
  saveLocation(loc);
  $("locLabel").textContent = loc.label || t("your_location");
  await ensureMap().catch(() => null);
  if (map && window.L) {
    if (youMarker) youMarker.remove();
    youMarker = window.L.circleMarker([loc.lat, loc.lng], { radius: 10, color: "#fff", weight: 3, fillColor: "#1764d6", fillOpacity: 1 })
      .addTo(map).bindTooltip(t("you_are_here"), { permanent: true, direction: "top", offset: [0, -10] });
  }
  loadSites();
  loadSchedule();
}

function useMyLocation() {
  if (!navigator.geolocation) {
    toast(t("geo_unsupported"));
    return;
  }
  $("locLabel").textContent = t("locating");
  navigator.geolocation.getCurrentPosition(
    (pos) => setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude, label: t("your_location") }),
    () => { toast(t("geo_denied")); $("addressInput").focus(); },
    { timeout: GEO_TIMEOUT_MS, maximumAge: 60000 },
  );
}

async function searchAddress(e) {
  e.preventDefault();
  const q = $("addressInput").value.trim();
  if (q.length < 3) return;
  try {
    const loc = await api(`/api/local/geocode?q=${encodeURIComponent(q)}`);
    setLocation(loc);
  } catch (err) {
    toast(err.message);
    announce(err.message, true);
  }
}

/** The saved Near me location, rounded to ~100 m (enough for "nearest"), or null. */
export function savedLocation() {
  if (!here) return null;
  return { lat: Math.round(here.lat * 1000) / 1000, lng: Math.round(here.lng * 1000) / 1000 };
}

// Called from scan results: "find a drop-off near me" for this kind of item
export function showSitesFor(type) {
  if (type in SITE_TYPES) activeType = type;
  document.getElementById("t-local").click();
}

export async function onLocalTabShown() {
  await ensureMap().catch(() => toast(t("map_failed")));
  await new Promise((r) => requestAnimationFrame(r)); // let the tab become visible before sizing the map
  if (map) map.invalidateSize();
  if (here) setLocation(here);
  else renderTypeChips();
}

export function refreshLocalLabels() {
  renderTypeChips();
  if (here && !$("tab-local").hidden) { loadSites(); loadSchedule(); }
}

export function initLocal() {
  $("useLocationBtn").addEventListener("click", useMyLocation);
  $("addressForm").addEventListener("submit", searchAddress);
  $("icsBtn").addEventListener("click", downloadCalendar);
  if (here) $("locLabel").textContent = here.label || t("your_location");
  renderTypeChips();
}
