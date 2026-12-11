// Quiz engine: answers come only from the verified rules; daily challenge is stable per day;
// levels, mistake review and achievements behave.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  buildQuestions, dailyQuestions, levelQuestions, reviewQuestions, recordAnswer, defaultProgress,
  earnedAchievements, longestRun, MISCONCEPTIONS, LEVELS, ANSWER_BINS, DAILY_SIZE, seededRandom,
} from "../frontend/js/quiz-engine.js";

const guide = JSON.parse(readFileSync(new URL("../frontend/data/guide.json", import.meta.url)));
const rulesFile = JSON.parse(readFileSync(new URL("../backend/data/nyc_rules.json", import.meta.url)));
const questions = buildQuestions(guide);

test("one question per guide item, each answer is the verified rule's bin", () => {
  assert.equal(questions.length, guide.items.length);
  for (const q of questions) {
    assert.equal(q.bin, rulesFile.rules[q.rule].bin, q.name);
    assert.ok(ANSWER_BINS.includes(q.bin));
    assert.ok(q.method && q.source_url.startsWith("https://"), q.name);
  }
});

test("misconception notes only exist for real rule categories and agree with their bin", () => {
  const recycleWords = /recyclable|recycling day|go with mixed paper|collects them with metal/i;
  for (const [rule, text] of Object.entries(MISCONCEPTIONS)) {
    assert.ok(rulesFile.rules[rule], rule);
    const bin = rulesFile.rules[rule].bin;
    if (bin === "TRASH" && rule !== "glass_other") assert.ok(/trash/i.test(text), rule);
    if (bin === "BLUE_RECYCLING" || bin === "GREEN_PAPER") assert.ok(recycleWords.test(text), rule);
  }
});

test("every level has enough questions for a round", () => {
  for (const level of LEVELS) {
    const round = levelQuestions(questions, level, 10, seededRandom(1));
    assert.equal(round.length, 10, level);
    assert.ok(round.every((q) => q.level === level));
    assert.equal(new Set(round.map((q) => q.name)).size, round.length, "no repeated item in a round");
    const rules = new Set(questions.filter((q) => q.level === level).map((q) => q.rule)).size;
    assert.equal(new Set(round.map((q) => q.rule)).size, Math.min(rules, 10), "covers as many rules as it can");
  }
});

test("daily challenge: same questions all day, different on another day, includes myths", () => {
  const morning = dailyQuestions(questions, new Date(2026, 11, 11, 8));
  const evening = dailyQuestions(questions, new Date(2026, 11, 11, 22));
  const tomorrow = dailyQuestions(questions, new Date(2026, 11, 12, 8));
  assert.equal(morning.length, DAILY_SIZE);
  assert.deepEqual(morning.map((q) => q.name), evening.map((q) => q.name));
  assert.notDeepEqual(morning.map((q) => q.name), tomorrow.map((q) => q.name));
  assert.ok(morning.filter((q) => q.level === "advanced").length >= 2);
});

test("wrong answers go to review; a right answer clears them", () => {
  const q = questions.find((x) => x.rule === "carton");
  let p = recordAnswer(defaultProgress(), q, false);
  assert.equal(p.mistakes[q.name], 1);
  assert.deepEqual(reviewQuestions(questions, p.mistakes).map((x) => x.name), [q.name]);
  p = recordAnswer(p, q, true);
  assert.equal(p.mistakes[q.name], undefined);
  assert.equal(p.mistakesCleared, 1);
  assert.equal(reviewQuestions(questions, p.mistakes).length, 0);
});

test("streaks and achievements come only from the player's own answers", () => {
  const easy = questions.find((x) => x.level === "beginner");
  let p = defaultProgress();
  assert.deepEqual(earnedAchievements(p), []);
  for (let i = 0; i < 5; i += 1) p = recordAnswer(p, easy, true);
  assert.equal(p.bestStreak, 5);
  assert.ok(earnedAchievements(p).includes("streak_5"));
  p = recordAnswer(p, easy, false);
  assert.equal(p.streak, 0);
  assert.equal(p.bestStreak, 5);
  assert.ok(!earnedAchievements(p).includes("ten_right"));
});

test("daily-challenge runs count consecutive days only", () => {
  assert.equal(longestRun(["2026-12-09", "2026-12-10", "2026-12-11"]), 3);
  assert.equal(longestRun(["2026-12-01", "2026-12-03", "2026-12-04"]), 2);
  assert.equal(longestRun(["2026-12-31", "2027-01-01"]), 2);
  assert.equal(longestRun([]), 0);
});
