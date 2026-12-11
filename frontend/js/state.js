// Per-device progress, kept in localStorage (wrapped: storage can be blocked).

import { STATE_KEY, MAX_HISTORY, DAY_MS } from "./constants.js";

function defaults() {
  return { items: 0, byBin: {}, history: [], days: [], quizRight: 0, quizTotal: 0, disposed: {}, lookups: {} };
}

function load() {
  try { return { ...defaults(), ...JSON.parse(localStorage.getItem(STATE_KEY) || "{}") }; }
  catch { return defaults(); }
}

export let state = load();

export function save() {
  try { localStorage.setItem(STATE_KEY, JSON.stringify(state)); } catch { /* ignore */ }
}

export function reset() {
  state = defaults();
  save();
}

const dayKey = (d) => d.toISOString().slice(0, 10);

export function recordItems(items) {
  state.items += items.length;
  items.forEach((it) => { state.byBin[it.bin] = (state.byBin[it.bin] || 0) + 1; });
  state.history.unshift({ t: Date.now(), items: items.map((it) => ({ name: it.name, bin: it.bin })) });
  state.history = state.history.slice(0, MAX_HISTORY);
  const today = dayKey(new Date());
  if (!state.days.includes(today)) state.days.push(today);
  save();
}

const MAX_LOOKUPS = 200;

/** The user said they actually put this item out (scanned ≠ recycled: only this counts as a disposal). */
export function recordDisposal(binKey) {
  state.disposed[binKey] = (state.disposed[binKey] || 0) + 1;
  const today = dayKey(new Date());
  if (!state.days.includes(today)) state.days.push(today);
  save();
}

/** An item looked up in the guide (for "most looked up"). */
export function recordLookup(name) {
  state.lookups[name] = (state.lookups[name] || 0) + 1;
  const keys = Object.keys(state.lookups);
  if (keys.length > MAX_LOOKUPS) delete state.lookups[keys.sort((a, b) => state.lookups[a] - state.lookups[b])[0]];
  save();
}

export function recordQuiz(correct) {
  state.quizTotal += 1;
  if (correct) state.quizRight += 1;
  save();
}

export function streak() {
  const days = new Set(state.days);
  let d = new Date();
  if (!days.has(dayKey(d))) d = new Date(d.getTime() - DAY_MS);
  let count = 0;
  while (days.has(dayKey(d))) { count += 1; d = new Date(d.getTime() - DAY_MS); }
  return count;
}
