// Live camera sheet: a full-screen camera preview used for barcodes (and photos, see scan.js).
// Barcodes are read on the device with the browser's BarcodeDetector where it exists (Chrome and
// Edge on Android, some desktop browsers); everywhere else, and when the camera is refused, the
// number can be typed. Nothing from the camera leaves the device except what the user sends.

import { t } from "./i18n.js";
import { announce, vibrate } from "./a11y.js";
import { $, show } from "./ui.js";

const BARCODE_FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"];
const DETECT_EVERY_MS = 250;
const CONFIRM_READS = 2; // the same number twice in a row, so a half-seen barcode isn't used

let stream = null;
let detectTimer = null;
let onBarcode = null;
let lastRead = { code: "", count: 0 };

export const barcodeSupported = () => "BarcodeDetector" in window;
export const cameraSupported = () => Boolean(navigator.mediaDevices?.getUserMedia);

export function stopCamera() {
  clearInterval(detectTimer);
  detectTimer = null;
  if (stream) stream.getTracks().forEach((track) => track.stop());
  stream = null;
  const video = $("camVideo");
  if (video) video.srcObject = null;
}

function closeSheet() {
  stopCamera();
  if ($("cameraDialog").open) $("cameraDialog").close();
}

function setStatus(text, isError = false) {
  $("camStatus").textContent = text;
  $("camStatus").classList.toggle("error-text", isError);
  if (text) announce(text, isError);
}

/** Why the camera failed, in words a person can act on. */
export function cameraErrorMessage(err) {
  const name = err?.name || "";
  if (name === "NotAllowedError" || name === "SecurityError") return t("cam_denied");
  if (name === "NotFoundError" || name === "OverconstrainedError") return t("cam_none");
  if (name === "NotReadableError") return t("cam_busy");
  return t("cam_failed");
}

export async function startStream() {
  if (!cameraSupported()) throw Object.assign(new Error("no camera API"), { name: "NotFoundError" });
  stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false,
  });
  const video = $("camVideo");
  video.srcObject = stream;
  await video.play().catch(() => {});
}

/** A barcode-looking string: 8 to 14 digits (spaces and dashes ignored). */
export function cleanBarcode(text) {
  const digits = String(text || "").replace(/[\s-]/g, "");
  return /^\d{8,14}$/.test(digits) ? digits : "";
}

async function startDetecting() {
  const detector = new window.BarcodeDetector({ formats: BARCODE_FORMATS });
  const video = $("camVideo");
  detectTimer = setInterval(async () => {
    if (video.readyState < 2) return;
    try {
      const codes = await detector.detect(video);
      const code = cleanBarcode(codes[0]?.rawValue);
      if (!code) return;
      lastRead = code === lastRead.code ? { code, count: lastRead.count + 1 } : { code, count: 1 };
      if (lastRead.count >= CONFIRM_READS) {
        vibrate([60]);
        finish(code);
      }
    } catch { /* a frame that couldn't be read; keep trying */ }
  }, DETECT_EVERY_MS);
}

function finish(code) {
  const cb = onBarcode;
  closeSheet();
  if (cb) cb(code);
}

/** Open the barcode scanner; calls back with the digits once read or typed. */
export async function openBarcodeScanner(callback) {
  onBarcode = callback;
  lastRead = { code: "", count: 0 };
  const dialog = $("cameraDialog");
  dialog.dataset.mode = "barcode";
  $("camTitle").textContent = t("barcode_title");
  $("barcodeInput").value = "";
  show($("barcodeForm"));
  show($("camGuide"));
  setStatus(t("cam_starting"));
  dialog.showModal();
  if (!barcodeSupported()) {
    setStatus(t("barcode_unsupported"));
    $("barcodeInput").focus();
    return;
  }
  try {
    await startStream();
    setStatus(t("barcode_aim"));
    startDetecting();
  } catch (err) {
    setStatus(`${cameraErrorMessage(err)} ${t("barcode_type_instead")}`, true);
    $("barcodeInput").focus();
  }
}

export function initCamera() {
  const dialog = $("cameraDialog");
  dialog.addEventListener("close", stopCamera);
  $("camClose").addEventListener("click", closeSheet);
  $("barcodeForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const code = cleanBarcode($("barcodeInput").value);
    if (!code) { setStatus(t("barcode_invalid"), true); $("barcodeInput").focus(); return; }
    finish(code);
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden && dialog.open) closeSheet(); });
}
