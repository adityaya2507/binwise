// Small shared UI helpers.

import { BINS } from "./constants.js";
import { t } from "./i18n.js";

export const $ = (id) => document.getElementById(id);

export function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export function show(el, on = true) {
  el.classList.toggle("hidden", !on);
}

export function bin(key) {
  return BINS[key] || BINS.TRASH;
}

export function binLabel(key) {
  return t(BINS[key] ? key : "TRASH");
}

export function binSub(key) {
  return t(`${BINS[key] ? key : "TRASH"}_sub`);
}

// Simple bin illustration (lid + body) colored per bin; decorative, so hidden from screen readers.
export function binIcon(key, size = 44) {
  const color = bin(key).color;
  return `<svg class="bin-svg" width="${size}" height="${size}" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
    <rect x="9" y="8" width="30" height="6" rx="2" fill="${color}" stroke="#fff" stroke-width="2"/>
    <rect x="19" y="4" width="10" height="5" rx="2" fill="none" stroke="#fff" stroke-width="2"/>
    <path d="M12 16h24l-2.5 26a3 3 0 0 1-3 2.7H17.5a3 3 0 0 1-3-2.7z" fill="${color}" stroke="#fff" stroke-width="2"/>
    <path d="M20 22v16M24 22v16M28 22v16" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".8"/>
  </svg>`;
}
