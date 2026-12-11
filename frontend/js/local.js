// Local tab: map of nearest NYC drop-off sites + your DSNY pickup schedule (with calendar reminders).

import { api } from "./api.js";
import { t } from "./i18n.js";
import { announce, toast } from "./a11y.js";
import { $, escapeHtml, show } from "./ui.js";
import { ico } from "./constants.js";

// Leaflet is served by BinWise itself (frontend/vendor, copied from the npm package leaflet@1.9.4, BSD-2-Clause),
// so no outside script runs on the page and the file can't change under us (its hash is checked in the tests).
const LEAFLET_JS = "/static/vendor/leaflet-1.9.4/leaflet.js";
const LEAFLET_CSS = "/static/vendor/leaflet-1.9.4/leaflet.css";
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
const PLACES_KEY = "binwise_places_v1"; // saved addresses (this device; synced to the account when signed in)
const MAX_PLACES = 5;
const FAVS_KEY = "binwise_favorites_v1";
const MAX_FAVS = 20;
const CALENDAR_WEEKS = 4;
const TRANSIT_HUB = "https://nyc-transit-hub-bwtw.onrender.com/plan/";

export const SITE_TYPES = {
  food_scraps: { icon: ico("leaf"), color: "#8a5426" },
  electronics: { icon: ico("plug"), color: "#c96500" },
  textiles: { icon: ico("shirt"), color: "#7b3fa0" },
  special_waste: { icon: ico("alert"), color: "#b3261e" },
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
let lastCalendar = null;
let places = loadPlaces();
let favorites = loadFavorites();
let shownSites = [];

function loadFavorites() {
  try {
    const list = JSON.parse(localStorage.getItem(FAVS_KEY) || "[]");
    return Array.isArray(list) ? list.filter((f) => Number.isFinite(f?.lat) && Number.isFinite(f?.lng) && f.name).slice(0, MAX_FAVS) : [];
  } catch { return []; }
}

const favKey = (f) => `${f.type}|${f.lat.toFixed(5)},${f.lng.toFixed(5)}`;
const isFavorite = (site) => favorites.some((f) => favKey(f) === favKey(site));

function storeFavorites() {
  try { localStorage.setItem(FAVS_KEY, JSON.stringify(favorites)); } catch { /* ignore */ }
  document.dispatchEvent(new CustomEvent("binwise:places"));
}

function toggleFavorite(site) {
  if (isFavorite(site)) favorites = favorites.filter((f) => favKey(f) !== favKey(site));
  else if (favorites.length < MAX_FAVS) {
    favorites.push({ type: site.type, name: site.name.slice(0, 160), address: (site.address || "").slice(0, 200),
      lat: site.lat, lng: site.lng, label: "" });
  } else { toast(t("favs_full")); return; }
  storeFavorites();
  renderFavorites();
}

/** Favourite sites, for account sync. */
export function getFavorites() { return favorites.slice(); }

export function mergeFavorites(list) {
  const seen = new Set();
  favorites = [...(list || []), ...favorites].filter((f) => Number.isFinite(f?.lat) && Number.isFinite(f?.lng) && f.name)
    .filter((f) => (seen.has(favKey(f)) ? false : seen.add(favKey(f)))).slice(0, MAX_FAVS);
  try { localStorage.setItem(FAVS_KEY, JSON.stringify(favorites)); } catch { /* ignore */ }
  renderFavorites();
}

function renderFavorites() {
  const box = document.getElementById("favSites");
  if (!box) return;
  show(box, favorites.length > 0);
  box.innerHTML = favorites.length ? `<h4>${t("favs_title")}</h4><ul class="fav-list">${favorites.map((f, i) => `<li>
      <span><strong>${escapeHtml(f.name)}</strong> <span class="muted small">${t(`site_${f.type}`)} · ${escapeHtml(f.address)}</span></span>
      <span class="fav-actions">
        <a class="btn small" href="${directionsUrl(f)}" target="_blank" rel="noopener">${t("directions")}</a>
        <button type="button" class="btn small ghost" data-unfav="${i}" aria-label="${escapeHtml(t("unfav", { name: f.name }))}">${t("remove")}</button>
      </span></li>`).join("")}</ul>` : "";
  box.querySelectorAll("[data-unfav]").forEach((b) => b.addEventListener("click", () => toggleFavorite(favorites[Number(b.dataset.unfav)])));
  document.querySelectorAll("#siteList [data-fav]").forEach((b) => {
    const on = isFavorite(shownSites[Number(b.dataset.fav)]);
    b.setAttribute("aria-pressed", String(on));
    b.textContent = on ? "★" : "☆";
  });
}

function loadPlaces() {
  try {
    const list = JSON.parse(localStorage.getItem(PLACES_KEY) || "[]");
    return Array.isArray(list) ? list.filter((p) => Number.isFinite(p?.lat) && Number.isFinite(p?.lng)).slice(0, MAX_PLACES) : [];
  } catch { return []; }
}

function storePlaces() {
  try { localStorage.setItem(PLACES_KEY, JSON.stringify(places)); } catch { /* ignore */ }
  document.dispatchEvent(new CustomEvent("binwise:places", { detail: places }));
}

/** Saved addresses, for account sync. */
export function getPlaces() { return places.slice(); }

/** Replace saved addresses (from the account); keeps this device's extra ones up to the limit. */
export function mergePlaces(list) {
  const key = (p) => `${p.lat.toFixed(4)},${p.lng.toFixed(4)}`;
  const seen = new Set();
  places = [...(list || []), ...places].filter((p) => Number.isFinite(p?.lat) && Number.isFinite(p?.lng))
    .filter((p) => (seen.has(key(p)) ? false : seen.add(key(p)))).slice(0, MAX_PLACES);
  try { localStorage.setItem(PLACES_KEY, JSON.stringify(places)); } catch { /* ignore */ }
  renderPlaces();
}

function renderPlaces() {
  const box = document.getElementById("savedPlaces");
  if (!box) return;
  const isSaved = here && places.some((p) => Math.abs(p.lat - here.lat) < 1e-4 && Math.abs(p.lng - here.lng) < 1e-4);
  box.innerHTML = places.map((p, i) => `<span class="place-chip">
      <button type="button" class="chip small" data-place="${i}">${escapeHtml(p.label || t("your_location"))}</button>
      <button type="button" class="chip-x" data-remove="${i}" aria-label="${escapeHtml(t("remove_place", { name: p.label || "" }))}">×</button>
    </span>`).join("")
    + (here && !isSaved && places.length < MAX_PLACES && !here.gps
      ? `<button type="button" class="btn small" id="savePlaceBtn">${t("save_place")}</button>` : "");
  box.querySelectorAll("[data-place]").forEach((b) => b.addEventListener("click", () => setLocation(places[Number(b.dataset.place)])));
  box.querySelectorAll("[data-remove]").forEach((b) => b.addEventListener("click", () => {
    places.splice(Number(b.dataset.remove), 1);
    storePlaces();
    renderPlaces();
  }));
  document.getElementById("savePlaceBtn")?.addEventListener("click", () => {
    places.push({ label: here.label, lat: here.lat, lng: here.lng });
    storePlaces();
    renderPlaces();
    toast(t("place_saved"));
  });
}

// Coordinates leave the device rounded: ~100 m is plenty for "nearest site"; DSNY sections need ~10 m.
const round = (x, places) => Math.round(x * 10 ** places) / 10 ** places;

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

// Subway/bus + walking directions in NYC Transit Hub (Aditya's own app); only the destination is sent.
function transitUrl(site) {
  const q = new URLSearchParams({ to_lat: site.lat.toFixed(5), to_lon: site.lng.toFixed(5), to_name: site.name.slice(0, 80) });
  return `${TRANSIT_HUB}?${q}`;
}

function hoursHtml(site, source) {
  if (!site.hours) return `<span class="site-hours unknown">${t("hours_unknown")}</span>`;
  const when = source?.updated ? t("hours_listed_date", { date: source.updated }) : t("hours_listed");
  return `<span class="site-hours"><span class="sr-only">${t("hours")}: </span>${escapeHtml(site.hours)} <span class="muted">(${when})</span></span>`;
}

function siteHtml(site, source) {
  return `<strong>${escapeHtml(site.name)}</strong><br>${escapeHtml(site.address)}
    <br>${hoursHtml(site, source)}
    ${site.notes ? `<br><span class="muted">${escapeHtml(site.notes)}</span>` : ""}
    <br><a href="${directionsUrl(site)}" target="_blank" rel="noopener">${t("directions")}</a>
    · <a href="${transitUrl(site)}" target="_blank" rel="noopener">${t("transit_directions")}</a>`;
}

function sourceHtml(source, accepts) {
  const when = source.updated ? t("source_updated", { date: source.updated }) : t("source_no_date");
  const acc = (accepts || []).map((a) => `<li><strong>${escapeHtml(a.title)}</strong>: ${escapeHtml(a.method)}
      <a href="${escapeHtml(a.source_url)}" target="_blank" rel="noopener">${escapeHtml(a.source_title)}</a>
      <span class="muted">(${t("rule_checked", { date: a.verified })})</span></li>`).join("");
  return `<details class="accepts"><summary>${t("accepts_title")}</summary><ul>${acc}</ul></details>
    <p class="muted small">${t("sites_from")} <a href="${escapeHtml(source.url)}" target="_blank" rel="noopener">${escapeHtml(source.name)}</a> · ${when}</p>`;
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
    const data = await api(`/api/local/sites?type=${activeType}&lat=${round(here.lat, 3)}&lng=${round(here.lng, 3)}&limit=${LIST_SIZE}`);
    const sites = data.sites;
    shownSites = sites;
    $("siteSource").innerHTML = sourceHtml(data.source, data.accepts);
    $("siteList").innerHTML = sites.map((s, i) => `<li class="site-item">
        <button type="button" class="site-main" data-i="${i}">
          <span class="site-name">${escapeHtml(s.name)}</span>
          <span class="site-addr">${escapeHtml(s.address)}</span>
          ${hoursHtml(s, data.source)}
        </button>
        <div class="site-side">
          <span class="site-dist">${s.miles} ${t("miles")}</span>
          <a class="btn small" href="${directionsUrl(s)}" target="_blank" rel="noopener">${t("directions")}</a>
          <a class="btn small ghost" href="${transitUrl(s)}" target="_blank" rel="noopener">${t("transit_short")}</a>
          <button type="button" class="btn small ghost fav-btn" data-fav="${i}" aria-pressed="false"
            aria-label="${escapeHtml(t("fav_label", { name: s.name }))}">☆</button>
        </div>
      </li>`).join("") || `<li class="muted">${t("no_sites")}</li>`;
    announce(t("sites_found", { n: sites.length }));
    $("siteList").querySelectorAll("[data-fav]").forEach((b) => b.addEventListener("click", () => toggleFavorite(sites[Number(b.dataset.fav)])));
    renderFavorites();

    if (L && map) {
      markersLayer.clearLayers();
      const markers = sites.map((s) => L.marker([s.lat, s.lng], { icon: pin(L, activeType), title: s.name })
        .bindPopup(siteHtml(s, data.source)).addTo(markersLayer));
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

function upcomingHtml(cal) {
  const fmt = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
  const rows = cal.days.map((d) => `<li class="${d.holiday ? "holiday" : ""}">
      <span class="up-date">${escapeHtml(fmt(d.date))}</span>
      <span class="up-streams">${d.streams.map((k) => t(`sched_${k}`)).join(", ")}</span>
      ${d.holiday ? `<span class="up-holiday">${t("holiday_no_pickup", { name: escapeHtml(d.holiday) })}</span>` : ""}
    </li>`).join("");
  const gaps = [...cal.missing, ...cal.unreadable].map((k) => t(`sched_${k}`));
  return `<h4 class="up-title">${t("upcoming_title", { n: CALENDAR_WEEKS })}</h4><ul class="upcoming">${rows}</ul>
    ${gaps.length ? `<p class="warn small">${t("sched_missing", { kinds: gaps.join(", ") })}</p>` : ""}
    <p class="muted small">${escapeHtml(cal.holiday_note)} <a href="${escapeHtml(cal.holiday_source)}" target="_blank" rel="noopener">${t("holiday_source")}</a>
      (${t("rule_checked", { date: cal.holiday_verified })})</p>`;
}

async function loadSchedule() {
  if (!here) return;
  $("schedule").innerHTML = `<p class="muted">${t("loading_schedule")}</p>`;
  try {
    const cal = await api(`/api/local/calendar?lat=${round(here.lat, 4)}&lng=${round(here.lng, 4)}&weeks=${CALENDAR_WEEKS}`);
    const s = cal.schedule;
    lastSchedule = s;
    lastCalendar = cal;
    $("schedule").innerHTML = `<p class="muted small">${escapeHtml(here.label || "")} · DSNY ${escapeHtml(s.section)}</p>
      <ul class="sched-list">
        ${scheduleRow("trash", ico("trash"), s.trash)}
        ${scheduleRow("recycling", ico("can"), s.recycling)}
        ${scheduleRow("compost", ico("leaf"), s.compost)}
        ${scheduleRow("bulk", ico("home"), s.bulk)}
      </ul>
      <p class="muted small">${t("sched_note")}</p>
      ${upcomingHtml(cal)}`;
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
  // No reminder the evening before a DSNY holiday (DSNY's list; make-up days are announced separately).
  const exdates = (key) => (lastCalendar?.holidays || []).filter((h) => {
    const d = new Date(`${h.date}T12:00:00`);
    return parseDays(lastSchedule[key]).some((day) => DAY_INDEX[day] === d.getDay());
  }).map((h) => {
    const d = new Date(`${h.date}T12:00:00`);
    d.setDate(d.getDate() - 1);
    return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}T${pad(REMINDER_HOUR)}0000`;
  });
  const events = kinds.filter(([, days]) => parseDays(days).length).map(([key, days], i) => {
    const byday = parseDays(days).map((d) => PREV_DAY[DAY_CODES[d]]).join(",");
    const ex = exdates(key);
    return ["BEGIN:VEVENT", `UID:binwise-${key}-${now.getTime()}-${i}@binwise`, `DTSTAMP:${stamp}`,
      `DTSTART;TZID=America/New_York:${dt}`, "DURATION:PT15M", `RRULE:FREQ=WEEKLY;BYDAY=${byday}`,
      ...(ex.length ? [`EXDATE;TZID=America/New_York:${ex.join(",")}`] : []),
      `SUMMARY:BinWise: put out ${t(`sched_${key}`)} tonight`,
      "DESCRIPTION:DSNY picks up tomorrow. Set out after 4 PM (or 6 PM in bags). No reminder before DSNY holidays: check nyc.gov/sanitation for holiday changes.",
      "BEGIN:VALARM", "TRIGGER:PT0M", "ACTION:DISPLAY", "DESCRIPTION:Put your bins out", "END:VALARM",
      "END:VEVENT"].join("\r\n");
  });
  // Calendar lines longer than 75 characters must be folded (RFC 5545), or strict apps reject the file.
  const fold = (line) => line.match(/.{1,74}/g).join("\r\n ");
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//BinWise//NYC//EN", "CALSCALE:GREGORIAN", ...events, "END:VCALENDAR"]
    .join("\r\n").split("\r\n").map(fold).join("\r\n");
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
  renderPlaces();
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
    (pos) => setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude, label: t("your_location"), gps: true }),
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
  renderPlaces();
  renderFavorites();
}
