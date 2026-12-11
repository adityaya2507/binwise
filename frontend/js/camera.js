// Live camera sheet: a full-screen camera preview for photos and barcodes.
// Photos: live preview → shutter (or pick a file) → review, with optional crop and retake → send.
// Barcodes are read on the device with the browser's BarcodeDetector where it exists (Chrome and
// Edge on Android, some desktop browsers); everywhere else, and when the camera is refused, the
// number can be typed. Nothing from the camera leaves the device except what the user sends.

import { t } from "./i18n.js";
import { announce, vibrate } from "./a11y.js";
import { $, show } from "./ui.js";
import { MAX_IMAGE_SIDE, JPEG_QUALITY } from "./constants.js";
import { DEFAULT_CROP, FULL, clampRect, moveRect, resizeRect, cropPixels } from "./crop-math.js";

const BARCODE_FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"];
const DETECT_EVERY_MS = 250;
const CONFIRM_READS = 2; // the same number twice in a row, so a half-seen barcode isn't used

let stream = null;
let detectTimer = null;
let onBarcode = null;
let lastRead = { code: "", count: 0 };
let onPhoto = null;
let reviewImage = null;   // the captured or picked photo, full size
let crop = null;          // null = whole photo; else a rect in fractions
let drag = null;
let reviewFrom = "camera"; // where Retake goes back to
const KEY_STEP = 0.02;

export const barcodeSupported = () => "BarcodeDetector" in window;
export const cameraSupported = () => Boolean(navigator.mediaDevices?.getUserMedia);

function setView(view) { // "live" | "review"
  show($("camStage"), view === "live");
  show($("camReview"), view === "review");
  const photo = $("cameraDialog").dataset.mode === "photo";
  show($("camShutterRow"), photo && view === "live");
  show($("camReviewRow"), photo && view === "review");
  show($("barcodeForm"), !photo);
  show($("camGuide"), !photo);
}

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
  setView("live");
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

// ---------- photos ----------
function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(t("not_an_image")));
    img.src = src;
  });
}

export function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error(t("not_an_image")));
    reader.onload = () => resolve(reader.result);
    reader.readAsDataURL(file);
  });
}

/** The photo as a JPEG data URL: cropped if a crop is set, longest side at most MAX_IMAGE_SIDE.
 * Drawing onto a canvas also drops the photo's metadata (EXIF, including any GPS position). */
export function exportImage(img, rect = FULL) {
  const { sx, sy, sw, sh, dw, dh } = cropPixels(rect, img.naturalWidth || img.width, img.naturalHeight || img.height, MAX_IMAGE_SIDE);
  const canvas = document.createElement("canvas");
  canvas.width = dw;
  canvas.height = dh;
  canvas.getContext("2d").drawImage(img, sx, sy, sw, sh, 0, 0, dw, dh);
  return canvas.toDataURL("image/jpeg", JPEG_QUALITY);
}

function drawCropBox() {
  const box = $("cropBox");
  show(box, Boolean(crop));
  $("camCropBtn").setAttribute("aria-pressed", String(Boolean(crop)));
  $("camCropText").textContent = t(crop ? "cam_crop_off" : "cam_crop");
  if (!crop) return;
  Object.assign(box.style, { left: `${crop.x * 100}%`, top: `${crop.y * 100}%`, width: `${crop.w * 100}%`, height: `${crop.h * 100}%` });
}

async function showReview(src, from) {
  stopCamera();
  reviewFrom = from;
  reviewImage = await loadImage(src);
  $("camReviewImg").src = src;
  crop = null;
  drawCropBox();
  setView("review");
  setStatus(t("cam_review"));
  $("camUse").focus();
}

function capture() {
  const video = $("camVideo");
  if (!video.videoWidth) return;
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video, 0, 0);
  vibrate([30]);
  showReview(canvas.toDataURL("image/jpeg", 0.92), "camera");
}

async function startLivePhoto() {
  setView("live");
  if (!cameraSupported()) { // very old browsers: the system camera / file picker
    closeSheet();
    $("fileInput").click();
    return;
  }
  setStatus(t("cam_starting"));
  try {
    await startStream();
    setStatus(t("cam_aim"));
    $("camShutter").focus();
  } catch (err) {
    setStatus(`${cameraErrorMessage(err)} ${t("cam_upload_instead")}`, true);
    $("camUpload").focus();
  }
}

/** Open the camera for a photo; calls back with a compressed JPEG data URL. */
export function openPhotoCamera(callback) {
  onPhoto = callback;
  const dialog = $("cameraDialog");
  dialog.dataset.mode = "photo";
  $("camTitle").textContent = t("cam_title");
  if (!dialog.open) dialog.showModal();
  startLivePhoto();
}

/** Review a picked or pasted file in the same sheet (crop, retake, send). */
export async function reviewPhotoFile(file, callback) {
  onPhoto = callback;
  const dialog = $("cameraDialog");
  dialog.dataset.mode = "photo";
  $("camTitle").textContent = t("cam_title");
  if (!dialog.open) dialog.showModal();
  try {
    await showReview(await fileToDataUrl(file), "file");
  } catch (err) {
    closeSheet();
    throw err;
  }
}

function usePhoto() {
  if (!reviewImage) return;
  const data = exportImage(reviewImage, crop || FULL);
  const cb = onPhoto;
  closeSheet();
  if (cb) cb(data);
}

function pointerFraction(e) {
  const r = $("camReviewImg").getBoundingClientRect();
  return { fx: (e.clientX - r.left) / r.width, fy: (e.clientY - r.top) / r.height };
}

function initCropControls() {
  const box = $("cropBox");
  box.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    box.setPointerCapture(e.pointerId);
    const { fx, fy } = pointerFraction(e);
    drag = { mode: e.target.id === "cropHandle" ? "resize" : "move", fx, fy, start: crop };
  });
  box.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const { fx, fy } = pointerFraction(e);
    const dx = fx - drag.fx;
    const dy = fy - drag.fy;
    crop = drag.mode === "resize" ? resizeRect(drag.start, dx, dy) : moveRect(drag.start, dx, dy);
    drawCropBox();
  });
  const end = () => { drag = null; };
  box.addEventListener("pointerup", end);
  box.addEventListener("pointercancel", end);
  // Keyboard: arrows move the crop, Shift+arrows resize it.
  box.addEventListener("keydown", (e) => {
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!d) return;
    e.preventDefault();
    const [dx, dy] = d.map((v) => v * KEY_STEP);
    crop = e.shiftKey ? resizeRect(crop, dx, dy) : moveRect(crop, dx, dy);
    drawCropBox();
  });
  $("camCropBtn").addEventListener("click", () => {
    crop = crop ? null : clampRect(DEFAULT_CROP);
    drawCropBox();
    if (crop) { box.focus(); announce(t("cam_crop_help")); }
  });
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
  $("camShutter").addEventListener("click", capture);
  $("camUpload").addEventListener("click", () => { closeSheet(); $("fileInput").click(); });
  $("camRetake").addEventListener("click", () => (reviewFrom === "camera" ? startLivePhoto() : (closeSheet(), $("fileInput").click())));
  $("camUse").addEventListener("click", usePhoto);
  initCropControls();
  document.addEventListener("visibilitychange", () => { if (document.hidden && dialog.open) closeSheet(); });
}
