// Quiz logic with no DOM, so it can be tested in Node. Every question and every answer comes from
// the offline guide (frontend/data/guide.json), which is built from the verified rules file: the
// quiz can never disagree with the scanner or the guide.

export const LEVELS = ["beginner", "intermediate", "advanced"];
export const ANSWER_BINS = ["BLUE_RECYCLING", "GREEN_PAPER", "BROWN_COMPOST", "TRASH", "SPECIAL_DROPOFF", "DONATE_REUSE"];
export const DAILY_SIZE = 5;
export const ROUND_SIZE = 10;
export const TIMED_SECONDS = 60;

// Rule categories most people already sort right.
const BEGINNER_RULES = new Set([
  "metal", "glass_bottle_jar", "rigid_plastic", "paper", "cardboard", "food_scraps", "yard_waste",
  "electronics", "textiles", "hygiene",
]);

// Rule categories where intuition and DSNY disagree: the common misconceptions.
export const MISCONCEPTIONS = {
  carton: "Cartons feel like paper, but DSNY collects them with metal, glass and plastic.",
  paper_cup: "Paper cups aren't trash in NYC: empty and dry, they go with mixed paper.",
  soft_plastic: "Plastic bags and film look recyclable, but DSNY puts soft plastic in the trash.",
  foam: "Foam is plastic, but NYC doesn't recycle it: it goes in the trash.",
  glass_other: "Only glass bottles and jars are recyclable; other glass and ceramics are trash.",
  ice_cream_tub: "Ice cream tubs look like paper cups, but DSNY doesn't accept them in either recycling stream: they go in the trash.",
  battery_alkaline: "Many people think every battery is hazardous; DSNY allows alkaline batteries in the trash.",
  battery_rechargeable: "Rechargeable batteries can start fires: never in trash or recycling.",
  food_soiled_paper: "Greasy paper can't be recycled, but it can be composted.",
  small_appliance: "Small appliances that aren't electronics (toasters, kettles) go out on recycling day.",
  plastic_tube_pouch: "Squeeze tubes and pouches are plastic, but they go in the trash.",
  wax_paper: "Wax and parchment paper look like paper but go in the trash.",
  tangler: "Cords and hoses tangle the recycling machines, so they go in the trash.",
  mattress: "Mattresses go out on trash day, sealed in a plastic bag.",
  rug: "Rugs go out with the trash, rolled and tied.",
};

/** Every quiz question: one per guide item, with the verified answer and its explanation. */
export function buildQuestions(guide) {
  return guide.items.map((item) => {
    const rule = guide.rules[item.rule];
    return {
      name: item.name,
      rule: item.rule,
      bin: rule.bin,
      method: rule.method,
      note: item.note || "",
      misconception: MISCONCEPTIONS[item.rule] || "",
      source_title: rule.source_title,
      source_url: rule.source_url,
      verified: rule.verified,
      level: MISCONCEPTIONS[item.rule] ? "advanced" : BEGINNER_RULES.has(item.rule) ? "beginner" : "intermediate",
    };
  }).filter((q) => ANSWER_BINS.includes(q.bin));
}

// Small seeded random generator (mulberry32) so the daily challenge is the same for everyone.
export function seededRandom(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function hashString(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}

export function shuffle(arr, random = Math.random) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** Pick n questions, covering as many different rules as possible before repeating one. */
export function pickVaried(questions, n, random = Math.random) {
  const out = [];
  const seen = new Set();
  const shuffled = shuffle(questions, random);
  for (const q of shuffled) {
    if (out.length >= n) break;
    if (!seen.has(q.rule)) { seen.add(q.rule); out.push(q); }
  }
  for (const q of shuffled) {
    if (out.length >= n) break;
    if (!out.includes(q)) out.push(q);
  }
  return shuffle(out, random);
}

export const dayKey = (date) => {
  const d = new Date(date);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

/** The daily challenge: the same 5 questions for everyone on a given (local) day, at least one misconception. */
export function dailyQuestions(questions, date = new Date()) {
  const random = seededRandom(hashString(`binwise-daily-${dayKey(date)}`));
  const tricky = pickVaried(questions.filter((q) => q.level === "advanced"), 2, random);
  const rest = pickVaried(questions.filter((q) => !tricky.some((t) => t.rule === q.rule)), DAILY_SIZE - tricky.length, random);
  return shuffle([...tricky, ...rest], random);
}

export function levelQuestions(questions, level, n = ROUND_SIZE, random = Math.random) {
  return pickVaried(questions.filter((q) => q.level === level), n, random);
}

/** Questions the player got wrong before (most-missed first). */
export function reviewQuestions(questions, mistakes, n = ROUND_SIZE) {
  const byName = new Map(questions.map((q) => [q.name, q]));
  return Object.entries(mistakes)
    .filter(([name, count]) => count > 0 && byName.has(name))
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([name]) => byName.get(name));
}

/** Update the mistake list after an answer: a wrong answer adds the item, a right one clears it. */
export function updateMistakes(mistakes, name, correct) {
  const next = { ...mistakes };
  if (correct) delete next[name];
  else next[name] = (next[name] || 0) + 1;
  return next;
}

// Achievements: earned from the player's own progress on this device. Nothing is invented.
export const ACHIEVEMENTS = [
  { id: "first_right", test: (p) => p.right >= 1 },
  { id: "ten_right", test: (p) => p.right >= 10 },
  { id: "fifty_right", test: (p) => p.right >= 50 },
  { id: "streak_5", test: (p) => p.bestStreak >= 5 },
  { id: "streak_15", test: (p) => p.bestStreak >= 15 },
  { id: "daily_done", test: (p) => (p.dailyDays || []).length >= 1 },
  { id: "daily_3", test: (p) => longestRun(p.dailyDays || []) >= 3 },
  { id: "daily_perfect", test: (p) => p.dailyPerfect >= 1 },
  { id: "timed_10", test: (p) => p.timedBest >= 10 },
  { id: "all_levels", test: (p) => LEVELS.every((l) => (p.levelsPlayed || []).includes(l)) },
  { id: "myth_buster", test: (p) => p.advancedRight >= 10 },
  { id: "mistakes_cleared", test: (p) => p.mistakesCleared >= 5 },
];

export function earnedAchievements(progress) {
  return ACHIEVEMENTS.filter((a) => a.test(progress)).map((a) => a.id);
}

/** Longest run of consecutive days in a list of YYYY-MM-DD keys. */
export function longestRun(days) {
  const sorted = [...new Set(days)].sort();
  let best = 0;
  let run = 0;
  let prev = null;
  for (const d of sorted) {
    const t = Date.parse(`${d}T12:00:00Z`);
    run = prev !== null && Math.round((t - prev) / 86400000) === 1 ? run + 1 : 1;
    best = Math.max(best, run);
    prev = t;
  }
  return best;
}

export function defaultProgress() {
  return {
    right: 0, total: 0, streak: 0, bestStreak: 0, advancedRight: 0, mistakesCleared: 0,
    timedBest: 0, dailyDays: [], dailyPerfect: 0, dailyResults: {}, levelsPlayed: [], mistakes: {},
  };
}

/** Record one answer in the progress object (returns a new object). */
export function recordAnswer(progress, question, correct) {
  const p = { ...defaultProgress(), ...progress };
  const hadMistake = Boolean(p.mistakes[question.name]);
  p.total += 1;
  if (correct) {
    p.right += 1;
    p.streak += 1;
    if (question.level === "advanced") p.advancedRight += 1;
    if (hadMistake) p.mistakesCleared += 1;
  } else {
    p.streak = 0;
  }
  p.bestStreak = Math.max(p.bestStreak, p.streak);
  p.mistakes = updateMistakes(p.mistakes, question.name, correct);
  return p;
}
