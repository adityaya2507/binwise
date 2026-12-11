// Quiz tab: daily challenge, three levels, a timed round and a review of your own mistakes.
// Questions and answers come from the verified rules (via the guide data); see quiz-engine.js.

import { BINS } from "./constants.js";
import { t } from "./i18n.js";
import { announce, vibrate, speak, settings } from "./a11y.js";
import { recordQuiz } from "./state.js";
import { $, escapeHtml, show, binLabel } from "./ui.js";
import { loadGuide } from "./guide.js";
import { api } from "./api.js";
import { getUser, onUserChange } from "./account.js";
import {
  ANSWER_BINS, LEVELS, TIMED_SECONDS, DAILY_SIZE, ACHIEVEMENTS, buildQuestions, dailyQuestions, levelQuestions,
  reviewQuestions, recordAnswer, earnedAchievements, defaultProgress, dayKey, shuffle,
} from "./quiz-engine.js";

const PROGRESS_KEY = "binwise_quiz_v1";
const WRONG_VIBRATION = [40, 40, 40];
const MODES = ["daily", ...LEVELS, "timed", "review"];

let questions = [];
let progress = loadProgress();
let round = null; // { mode, deck, index, right, answered, endsAt, timer }

function loadProgress() {
  try { return { ...defaultProgress(), ...JSON.parse(localStorage.getItem(PROGRESS_KEY) || "{}") }; }
  catch { return defaultProgress(); }
}

function saveProgress() {
  try { localStorage.setItem(PROGRESS_KEY, JSON.stringify(progress)); } catch { /* storage blocked */ }
}

function formatDate(iso) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

// ---------- menu ----------
function renderMenu() {
  stopTimer();
  round = null;
  show($("quizMenu"));
  show($("quizPlay"), false);
  show($("quizEnd"), false);
  const today = dayKey(new Date());
  const doneToday = progress.dailyResults[today];
  const mistakes = Object.keys(progress.mistakes).length;
  $("quizModes").innerHTML = MODES.map((mode) => {
    let sub = t(`quiz_mode_${mode}_sub`);
    if (mode === "daily" && doneToday !== undefined) sub = t("quiz_daily_done", { n: doneToday, total: DAILY_SIZE });
    if (mode === "timed" && progress.timedBest) sub += ` · ${t("quiz_best", { n: progress.timedBest })}`;
    if (mode === "review") sub = mistakes ? t("quiz_review_n", { n: mistakes }) : t("quiz_review_none");
    const disabled = mode === "review" && !mistakes;
    return `<button type="button" class="quiz-mode" data-mode="${mode}" ${disabled ? "disabled" : ""}>
      <strong>${escapeHtml(t(`quiz_mode_${mode}`))}</strong><span class="muted small">${escapeHtml(sub)}</span></button>`;
  }).join("");
  $("quizModes").querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => startRound(b.dataset.mode)));
  renderStats();
}

function renderStats() {
  $("quizScore").textContent = progress.total ? `${progress.right}/${progress.total}` : "";
  const earned = new Set(earnedAchievements(progress));
  $("quizAchievements").innerHTML = ACHIEVEMENTS.map((a) => {
    const on = earned.has(a.id);
    return `<li class="achievement ${on ? "earned" : ""}"><span aria-hidden="true">${on ? "★" : "☆"}</span>
      <span>${escapeHtml(t(`ach_${a.id}`))}</span><span class="sr-only">${on ? t("ach_earned") : t("ach_locked")}</span></li>`;
  }).join("");
  $("quizAchCount").textContent = t("ach_count", { n: earned.size, total: ACHIEVEMENTS.length });
}

// ---------- a round ----------
function startRound(mode) {
  if (!questions.length) return;
  let deck;
  if (mode === "daily") deck = dailyQuestions(questions);
  else if (mode === "timed") deck = shuffle(questions);
  else if (mode === "review") deck = reviewQuestions(questions, progress.mistakes);
  else deck = levelQuestions(questions, mode);
  if (!deck.length) return;
  if (LEVELS.includes(mode) && !progress.levelsPlayed.includes(mode)) {
    progress.levelsPlayed = [...progress.levelsPlayed, mode];
  }
  round = { mode, deck, answers: [], index: 0, right: 0, answered: false, endsAt: null, timer: null, earnedBefore: new Set(earnedAchievements(progress)) };
  show($("quizMenu"), false);
  show($("quizEnd"), false);
  show($("quizPlay"));
  $("quizModeLabel").textContent = t(`quiz_mode_${mode}`);
  if (mode === "timed") {
    round.endsAt = Date.now() + TIMED_SECONDS * 1000;
    round.timer = setInterval(tick, 250);
    tick();
  }
  show($("quizTimer"), mode === "timed");
  renderQuestion();
}

function tick() {
  if (!round?.endsAt) return;
  const left = Math.max(0, Math.ceil((round.endsAt - Date.now()) / 1000));
  $("quizTimer").textContent = t("quiz_seconds_left", { n: left });
  if (left === 10) announce(t("quiz_seconds_left", { n: left }));
  if (left <= 0) endRound();
}

function stopTimer() {
  if (round?.timer) clearInterval(round.timer);
}

function renderQuestion() {
  const q = round.deck[round.index];
  round.answered = false;
  $("quizItem").textContent = q.name;
  $("quizProgress").textContent = round.mode === "timed"
    ? t("quiz_timed_score", { n: round.right })
    : t("quiz_progress", { i: round.index + 1, n: round.deck.length });
  show($("quizFeedback"), false);
  show($("quizNext"), false);
  $("quizOptions").innerHTML = ANSWER_BINS.map((key) => {
    const b = BINS[key];
    return `<button type="button" class="quiz-opt ${b.pattern}" data-bin="${key}" style="--bin:${b.color}">
       <span aria-hidden="true">${b.icon}</span> ${escapeHtml(binLabel(key))}</button>`;
  }).join("");
  $("quizOptions").querySelectorAll(".quiz-opt").forEach((btn) => btn.addEventListener("click", () => answer(btn.dataset.bin)));
}

function explanation(q) {
  const checked = q.verified ? t("rule_checked", { date: formatDate(q.verified) }) : t("rule_official_only");
  return `${q.misconception ? `<p>${escapeHtml(q.misconception)}</p>` : ""}
    <p>${escapeHtml(q.method)}</p>${q.note ? `<p class="muted">${escapeHtml(q.note)}</p>` : ""}
    <p class="rule-source">${t("rule_source")}: <a href="${escapeHtml(q.source_url)}" target="_blank" rel="noopener">${escapeHtml(q.source_title)}</a> · ${checked}</p>`;
}

function answer(choice) {
  if (!round || round.answered) return;
  round.answered = true;
  const q = round.deck[round.index];
  const correct = choice === q.bin;
  if (correct) round.right += 1;
  round.answers.push({ name: q.name, bin: choice });
  progress = recordAnswer(progress, q, correct);
  saveProgress();
  recordQuiz(correct); // the Impact tab's quiz accuracy
  $("quizOptions").querySelectorAll(".quiz-opt").forEach((btn) => {
    const isRight = btn.dataset.bin === q.bin;
    btn.classList.add(isRight ? "right" : "wrong");
    btn.setAttribute("aria-disabled", "true");
    if (isRight) btn.setAttribute("aria-label", `${btn.textContent.trim()} ✓`);
  });
  const verdict = correct ? t("quiz_right") : t("quiz_wrong", { bin: binLabel(q.bin) });
  vibrate(correct ? BINS[q.bin].vibrate : WRONG_VIBRATION);
  if (round.mode === "timed") { // keep the pace: short verdict, straight to the next item
    announce(verdict);
    round.index = (round.index + 1) % round.deck.length;
    setTimeout(() => { if (round?.mode === "timed") renderQuestion(); }, correct ? 350 : 900);
    $("quizProgress").textContent = t("quiz_timed_score", { n: round.right });
    return;
  }
  $("quizFeedback").innerHTML = `<p><span aria-hidden="true">${correct ? "✅" : "❌"}</span> <strong>${escapeHtml(verdict)}</strong></p>${explanation(q)}`;
  show($("quizFeedback"));
  const last = round.index >= round.deck.length - 1;
  $("quizNextText").textContent = last ? t("quiz_finish") : t("quiz_next");
  show($("quizNext"));
  const spoken = `${verdict} ${q.misconception} ${q.method}`;
  announce(spoken);
  if (settings.autoRead) speak(spoken);
  $("quizNext").focus();
}

function next() {
  if (!round) return;
  if (round.index >= round.deck.length - 1) { endRound(); return; }
  round.index += 1;
  renderQuestion();
  $("quizItem").focus();
}

function endRound() {
  if (!round) return;
  stopTimer();
  const { mode, right, deck } = round;
  const before = round.earnedBefore;
  show($("quizEndTeam"), false);
  if (mode === "daily") {
    const today = dayKey(new Date());
    if (round.answers.length === deck.length) submitDaily(today, round.answers);
    if (progress.dailyResults[today] === undefined) {
      progress.dailyResults = { ...progress.dailyResults, [today]: right };
      progress.dailyDays = [...new Set([...progress.dailyDays, today])];
      if (right === deck.length) progress.dailyPerfect += 1;
    }
  }
  if (mode === "timed") progress.timedBest = Math.max(progress.timedBest, right);
  saveProgress();
  const fresh = earnedAchievements(progress).filter((id) => !before.has(id));
  round = null;
  show($("quizPlay"), false);
  show($("quizEnd"));
  const total = mode === "timed" ? null : deck.length;
  $("quizEndScore").textContent = total === null ? t("quiz_timed_result", { n: right }) : t("quiz_round_result", { n: right, total });
  $("quizEndNew").innerHTML = fresh.map((id) => `<li><span aria-hidden="true">★</span> ${escapeHtml(t(`ach_${id}`))}</li>`).join("");
  show($("quizEndNewWrap"), fresh.length > 0);
  announce(`${$("quizEndScore").textContent} ${fresh.map((id) => t(`ach_${id}`)).join(", ")}`);
  renderStats();
  $("quizEndScore").focus();
}

// ---------- team quiz board (scored on the server) ----------
async function submitDaily(day, answers) {
  const el = $("quizEndTeam");
  if (!getUser()) { el.textContent = t("quiz_team_signin"); show(el); return; }
  try {
    const res = await api("/api/quiz/daily", { day, answers });
    el.textContent = res.already ? t("quiz_team_already", { n: res.right, total: res.total })
      : res.team ? t("quiz_team_counted", { team: res.team }) : t("quiz_team_counted_none");
    renderBoard();
  } catch (e) {
    el.textContent = t("quiz_team_failed", { error: e.message });
  }
  show(el);
}

async function renderBoard() {
  try {
    const data = await api("/api/quiz/leaderboard");
    $("quizBoardMonth").textContent = data.month;
    $("quizBoard").innerHTML = data.teams.length
      ? data.teams.map((row, i) => `<li class="lb-row ${row.team === data.my_team ? "mine" : ""}">
          <span class="lb-rank" aria-hidden="true">${i + 1}</span>
          <span class="lb-team">${escapeHtml(row.team)}${row.team === data.my_team ? ` <span class="badge-mini">${t("your_team")}</span>` : ""}</span>
          <span class="lb-stat muted small">${escapeHtml(t("quiz_board_row", row))}</span>
        </li>`).join("")
      : `<li class="muted">${escapeHtml(t("quiz_board_empty"))}</li>`;
  } catch {
    $("quizBoard").innerHTML = ""; // offline: the quiz itself still works
  }
}

export function renderQuiz() {
  if (round) { // language changed mid-round: re-label the bins and the current question
    $("quizModeLabel").textContent = t(`quiz_mode_${round.mode}`);
    if (!round.answered) renderQuestion();
    return;
  }
  if (!$("quizEnd").classList.contains("hidden")) { renderStats(); return; }
  renderMenu();
}

export async function initQuiz() {
  $("quizNext").addEventListener("click", next);
  $("quizQuit").addEventListener("click", () => (round?.mode === "timed" ? endRound() : renderMenu()));
  $("quizBack").addEventListener("click", renderMenu);
  const guide = await loadGuide();
  questions = guide ? buildQuestions(guide) : [];
  show($("quizOffline"), !questions.length);
  renderMenu();
  $("quizBoardWrap").addEventListener("toggle", (e) => { if (e.target.open) renderBoard(); });
  onUserChange(() => { if ($("quizBoardWrap").open) renderBoard(); });
}
