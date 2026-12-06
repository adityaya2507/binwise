// Quiz tab: "Which bin?" game.

import { BINS, QUIZ_ITEMS } from "./constants.js";
import { t } from "./i18n.js";
import { announce, vibrate, speak, settings } from "./a11y.js";
import { state, recordQuiz } from "./state.js";
import { $, escapeHtml, show, binLabel } from "./ui.js";

const WRONG_VIBRATION = [40, 40, 40];
let deck = shuffle(QUIZ_ITEMS);
let index = 0;
let answered = false;

function shuffle(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

export function renderQuiz() {
  if (index >= deck.length) { deck = shuffle(QUIZ_ITEMS); index = 0; }
  const q = deck[index];
  answered = false;
  $("quizEmoji").textContent = q.emoji;
  $("quizItem").textContent = q.name;
  show($("quizFeedback"), false);
  show($("quizNext"), false);
  $("quizOptions").innerHTML = Object.entries(BINS).map(([key, b]) =>
    `<button type="button" class="quiz-opt ${b.pattern}" data-bin="${key}" style="--bin:${b.color}">
       <span aria-hidden="true">${b.icon}</span> ${escapeHtml(binLabel(key))}</button>`).join("");
  $("quizOptions").querySelectorAll(".quiz-opt").forEach((btn) =>
    btn.addEventListener("click", () => answer(btn.dataset.bin)));
  updateScore();
}

function answer(choice) {
  if (answered) return;
  answered = true;
  const q = deck[index];
  const correct = choice === q.bin;
  recordQuiz(correct);
  $("quizOptions").querySelectorAll(".quiz-opt").forEach((btn) => {
    const isRight = btn.dataset.bin === q.bin;
    btn.classList.add(isRight ? "right" : "wrong");
    btn.setAttribute("aria-disabled", "true");
    if (isRight) btn.setAttribute("aria-label", `${btn.textContent.trim()} ✓`);
  });
  const verdict = correct ? t("quiz_right") : t("quiz_wrong", { bin: binLabel(q.bin) });
  $("quizFeedback").innerHTML = `<span aria-hidden="true">${correct ? "✅" : "❌"}</span> <strong>${escapeHtml(verdict)}</strong> ${escapeHtml(q.why)}`;
  show($("quizFeedback"));
  show($("quizNext"));
  vibrate(correct ? BINS[q.bin].vibrate : WRONG_VIBRATION);
  announce(`${verdict} ${q.why}`);
  if (settings.autoRead) speak(`${verdict} ${q.why}`);
  updateScore();
  $("quizNext").focus();
}

function updateScore() {
  $("quizScore").textContent = state.quizTotal ? `${state.quizRight}/${state.quizTotal}` : "";
}

export function initQuiz() {
  $("quizNext").addEventListener("click", () => { index += 1; renderQuiz(); $("quizItem").focus(); });
  renderQuiz();
}
