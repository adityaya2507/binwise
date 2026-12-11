// Every interface string exists in all 11 languages, with the same {placeholders} as English.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../frontend/js/i18n.js", import.meta.url), "utf8").replace("const STRINGS", "export const STRINGS");
const { STRINGS } = await import(`data:text/javascript;base64,${Buffer.from(src).toString("base64")}`);
const holes = (s) => (String(s).match(/\{\w+\}/g) || []).sort().join(",");

for (const lang of Object.keys(STRINGS).filter((l) => l !== "en")) {
  test(`${lang} has every English string`, () => {
    for (const [key, value] of Object.entries(STRINGS.en)) {
      assert.ok(STRINGS[lang][key], `${lang}.${key} missing`);
      assert.equal(holes(STRINGS[lang][key]), holes(value), `${lang}.${key} placeholders`);
    }
  });
}
