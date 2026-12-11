// Crop box geometry (no DOM, tested in Node). Rects are fractions of the image: {x, y, w, h} in 0..1.

export const MIN_CROP = 0.15; // never smaller than 15% of a side: too small to recognise anything
export const FULL = Object.freeze({ x: 0, y: 0, w: 1, h: 1 });
export const DEFAULT_CROP = Object.freeze({ x: 0.1, y: 0.1, w: 0.8, h: 0.8 });

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** Keep a rect inside the image and at least MIN_CROP on each side. */
export function clampRect(r) {
  const w = clamp(r.w, MIN_CROP, 1);
  const h = clamp(r.h, MIN_CROP, 1);
  return { x: clamp(r.x, 0, 1 - w), y: clamp(r.y, 0, 1 - h), w, h };
}

/** Move the whole box by (dx, dy). */
export function moveRect(r, dx, dy) {
  return clampRect({ ...r, x: r.x + dx, y: r.y + dy });
}

/** Resize from the bottom-right corner by (dw, dh), keeping the top-left fixed. */
export function resizeRect(r, dw, dh) {
  const w = clamp(r.w + dw, MIN_CROP, 1 - r.x);
  const h = clamp(r.h + dh, MIN_CROP, 1 - r.y);
  return { x: r.x, y: r.y, w, h };
}

/** The crop in source pixels, and the output size so the longest side is at most maxSide. */
export function cropPixels(r, width, height, maxSide) {
  const sx = Math.round(r.x * width);
  const sy = Math.round(r.y * height);
  const sw = Math.max(1, Math.round(r.w * width));
  const sh = Math.max(1, Math.round(r.h * height));
  const scale = Math.min(1, maxSide / Math.max(sw, sh));
  return { sx, sy, sw, sh, dw: Math.round(sw * scale), dh: Math.round(sh * scale) };
}
