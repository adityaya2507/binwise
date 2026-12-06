// Ask tab: free-form questions (typed or spoken).

import { api } from "./api.js";
import { getLanguage } from "./i18n.js";
import { announce, speak, listen, settings } from "./a11y.js";
import { $ } from "./ui.js";

function addMsg(text, who) {
  const div = document.createElement("li");
  div.className = `msg ${who}`;
  div.textContent = text;
  $("chatLog").appendChild(div);
  div.scrollIntoView({ block: "end" });
  return div;
}

async function send(question) {
  const q = question.trim();
  if (!q) return;
  $("askInput").value = "";
  addMsg(q, "user");
  const pending = addMsg("…", "bot");
  try {
    const res = await api("/api/ask", { question: q, language: getLanguage() });
    pending.textContent = res.answer;
    announce(res.answer);
    if (settings.autoRead) speak(res.answer);
  } catch (e) {
    pending.textContent = e.message;
    announce(e.message, true);
  }
}

export function initAsk() {
  $("askForm").addEventListener("submit", (e) => { e.preventDefault(); send($("askInput").value); });
  $("askVoiceBtn").addEventListener("click", () => listen(send, $("askVoiceBtn")));
}
