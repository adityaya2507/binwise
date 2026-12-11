// Crop geometry for the photo review step.
import test from "node:test";
import assert from "node:assert/strict";
import { clampRect, moveRect, resizeRect, cropPixels, MIN_CROP, DEFAULT_CROP } from "../frontend/js/crop-math.js";

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} vs ${b}`);

test("the crop box never leaves the photo", () => {
  const r = moveRect(DEFAULT_CROP, 0.5, -0.5);
  close(r.x + r.w, 1);
  close(r.y, 0);
});

test("the crop box can't shrink below the minimum or grow past the edge", () => {
  const small = resizeRect({ x: 0.2, y: 0.2, w: 0.3, h: 0.3 }, -1, -1);
  close(small.w, MIN_CROP);
  close(small.h, MIN_CROP);
  const big = resizeRect({ x: 0.2, y: 0.3, w: 0.3, h: 0.3 }, 5, 5);
  close(big.x + big.w, 1);
  close(big.y + big.h, 1);
});

test("clampRect fixes out-of-range input", () => {
  const r = clampRect({ x: -1, y: 2, w: 3, h: 0 });
  assert.deepEqual([r.x, r.w, r.h], [0, 1, MIN_CROP]);
  close(r.y, 1 - MIN_CROP);
});

test("pixels: whole 4000x3000 photo is scaled to 1024 on the long side", () => {
  assert.deepEqual(cropPixels({ x: 0, y: 0, w: 1, h: 1 }, 4000, 3000, 1024), { sx: 0, sy: 0, sw: 4000, sh: 3000, dw: 1024, dh: 768 });
});

test("pixels: a small crop is not enlarged", () => {
  const p = cropPixels({ x: 0.5, y: 0.5, w: 0.2, h: 0.2 }, 1000, 1000, 1024);
  assert.deepEqual(p, { sx: 500, sy: 500, sw: 200, sh: 200, dw: 200, dh: 200 });
});
