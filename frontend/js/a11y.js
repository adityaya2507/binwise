// Accessibility layer: settings, screen-reader announcements, text-to-speech with captions,
// voice input, vibration and visual flash. Every audio cue has a visual twin and vice versa.

import {
  SETTINGS_KEY, SPEECH_LOCALES, RTL_LANGUAGES, MIN_TEXT_SCALE, MAX_TEXT_SCALE,
  CAPTION_LINGER_MS, TOAST_MS,
} from "./constants.js";
import { t, getLanguage } from "./i18n.js";

const DEFAULT_SETTINGS = {
  language: null,          // null = detect from browser
  textScale: 100,
  highContrast: false,
  autoRead: false,
  captions: true,
  vibration: true,
  flash: false,
  reduceMotion: false,
  readableFont: false,
};

export let settings = loadSettings();

function loadSettings() {
  try { return { ...DEFAULT_SETTINGS, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") }; }
  catch { return { ...DEFAULT_SETTINGS }; }
}

export function saveSettings() {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch { /* ignore */ }
}

export function applySettings() {
  const root = document.documentElement;
  const scale = Math.min(MAX_TEXT_SCALE, Math.max(MIN_TEXT_SCALE, settings.textScale));
  root.style.fontSize = `${scale}%`;
  root.classList.toggle("high-contrast", settings.highContrast);
  root.classList.toggle("reduce-motion", settings.reduceMotion || matchMedia("(prefers-reduced-motion: reduce)").matches);
  root.classList.toggle("readable-font", settings.readableFont);
  const lang = getLanguage();
  root.lang = lang;
  root.dir = RTL_LANGUAGES.includes(lang) ? "rtl" : "ltr";
}

// ---------- screen reader ----------
export function announce(message, urgent = false) {
  const region = document.getElementById(urgent ? "srAlert" : "srStatus");
  region.textContent = "";
  // a fresh text node after a tick makes screen readers re-announce identical messages
  setTimeout(() => { region.textContent = message; }, 50);
}

// ---------- toast (visual notice for everything) ----------
export function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => el.classList.remove("show"), TOAST_MS);
}

// ---------- haptics + flash (for deaf / hard-of-hearing users) ----------
export function vibrate(pattern) {
  if (settings.vibration && navigator.vibrate) navigator.vibrate(pattern);
}

export function flash(color) {
  if (!settings.flash) return;
  const el = document.getElementById("flash");
  el.style.background = color;
  el.classList.remove("on");
  void el.offsetWidth; // restart animation
  el.classList.add("on");
}

// ---------- text to speech + captions ----------
const captionEl = () => document.getElementById("caption");

export function speak(text) {
  if (!text) return;
  if (settings.captions) {
    captionEl().textContent = text;
    captionEl().classList.add("show");
  }
  if (!("speechSynthesis" in window)) {
    hideCaptionSoon();
    return;
  }
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = SPEECH_LOCALES[getLanguage()] || "en-US";
  const voice = speechSynthesis.getVoices().find((v) => v.lang?.startsWith(u.lang.slice(0, 2)));
  if (voice) u.voice = voice;
  u.onend = hideCaptionSoon;
  u.onerror = hideCaptionSoon;
  speechSynthesis.speak(u);
}

export function stopSpeaking() {
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  captionEl().classList.remove("show");
}

function hideCaptionSoon() {
  setTimeout(() => captionEl().classList.remove("show"), CAPTION_LINGER_MS);
}

// ---------- voice input ----------
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export function voiceSupported() {
  return Boolean(Recognition);
}

// Listens once and calls onText with the transcript. Returns a stop function.
export function listen(onText, button) {
  if (!Recognition) {
    toast(t("voice_unsupported"));
    announce(t("voice_unsupported"), true);
    return () => {};
  }
  const rec = new Recognition();
  rec.lang = SPEECH_LOCALES[getLanguage()] || "en-US";
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  const stop = () => {
    button?.classList.remove("listening");
    button?.setAttribute("aria-pressed", "false");
  };
  rec.onresult = (e) => onText(e.results[0][0].transcript);
  rec.onerror = stop;
  rec.onend = stop;
  button?.classList.add("listening");
  button?.setAttribute("aria-pressed", "true");
  toast(t("listening"));
  announce(t("listening"));
  rec.start();
  return () => rec.stop();
}
