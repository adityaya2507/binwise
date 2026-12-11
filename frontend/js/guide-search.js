// Guide search: instant, offline, no AI. Handles plurals, synonyms (each item's aliases),
// misspellings (small edit distance), partial words and questions ("can I recycle a pizza box?").

// Words that carry no meaning about the item in a question.
const STOPWORDS = new Set(("a an the my our your this that these those is are be it its of for to in on at with " +
  "can could should would do does did i we you how where what which when who whats wheres " +
  "recycle recycled recycling recyclable dispose disposal throw away out put go goes get rid " +
  "nyc new york city please old used empty bin bins into").split(" "));

export function normalize(text) {
  return String(text || "").toLowerCase().replace(/['’]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
}

function stem(word) {
  if (word.length > 4 && word.endsWith("ies")) return word.slice(0, -3) + "y";
  if (word.length > 4 && /(ches|shes|xes|sses)$/.test(word)) return word.slice(0, -2);
  if (word.length > 3 && word.endsWith("s") && !word.endsWith("ss")) return word.slice(0, -1);
  return word;
}

export function queryWords(query) {
  const words = normalize(query).split(" ").filter(Boolean);
  const meaningful = words.filter((w) => !STOPWORDS.has(w));
  return (meaningful.length ? meaningful : words).map(stem);
}

// Optimal string alignment distance (Levenshtein + adjacent swaps), stopping early past `max`.
export function editDistance(a, b, max = 2) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  const prev2 = new Array(b.length + 1).fill(0);
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i += 1) {
    const cur = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let v = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, prev2[j - 2] + 1);
      cur.push(v);
      rowMin = Math.min(rowMin, v);
    }
    prev2.splice(0, prev2.length, ...prev);
    prev = cur;
    if (rowMin > max) return max + 1;
  }
  return prev[b.length];
}

const allowedTypos = (word) => (word.length >= 8 ? 2 : word.length >= 4 ? 1 : 0);

/** How well one query word matches a list of item words: 3 exact, 2 prefix, 1 typo, 0 none. */
function wordScore(word, itemWords) {
  let best = 0;
  for (const w of itemWords) {
    if (w === word) return 3;
    if (word.length >= 2 && w.startsWith(word)) best = Math.max(best, 2);
    else if (best < 1 && allowedTypos(word) && editDistance(word, w, allowedTypos(word)) <= allowedTypos(word)) best = 1;
  }
  return best;
}

function indexItem(item) {
  if (!item._name) {
    item._name = normalize(item.name).split(" ").map(stem);
    item._alias = normalize(item.aliases).split(" ").filter(Boolean).map(stem);
  }
  return item;
}

/**
 * Items for a query, best first. Every query word must match the item's name or aliases (exactly,
 * as a prefix, or with a small typo); if nothing matches every word, items matching most words.
 */
export function searchItems(items, query, { limit = 50 } = {}) {
  const words = queryWords(query);
  if (!words.length) return items.slice(0, limit);
  const full = normalize(query);
  const scored = [];
  for (const item of items) {
    indexItem(item);
    let score = 0;
    let matched = 0;
    for (const word of words) {
      const s = Math.max(wordScore(word, item._name) * 1.2, wordScore(word, item._alias));
      if (s > 0) matched += 1;
      score += s;
    }
    if (!matched) continue;
    const name = normalize(item.name);
    if (name.startsWith(full)) score += 4;
    else if (words.length > 1 && name.includes(full)) score += 3;
    else if (words.length > 1 && normalize(item.aliases).includes(full)) score += 2.5;
    scored.push({ item, score, matched });
  }
  const all = scored.filter((s) => s.matched === words.length);
  const pool = all.length ? all : scored.filter((s) => s.matched >= Math.max(1, words.length - 1));
  return pool.sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name)).slice(0, limit).map((s) => s.item);
}
