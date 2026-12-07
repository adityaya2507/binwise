// Accounts: sign up / sign in / sign out / delete, and the saved-history list.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { announce, toast } from "./a11y.js";
import { $, escapeHtml, show, bin, binLabel } from "./ui.js";

let currentUser = null;
let mode = "login"; // or "signup"
const listeners = [];

export function getUser() { return currentUser; }
export function onUserChange(fn) { listeners.push(fn); }

function setUser(user) {
  currentUser = user;
  $("accountBtnText").textContent = user ? user.email.split("@")[0] : t("sign_in");
  $("accountBtn").setAttribute("aria-label", user ? `${t("account")}: ${user.email}` : t("sign_in"));
  listeners.forEach((fn) => fn(user));
}

async function call(path, body, method) {
  const res = await fetch(path, {
    method: method || "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Error ${res.status}`);
  return data;
}

// ---------- dialog ----------
function renderDialog() {
  const signedIn = Boolean(currentUser);
  show($("authForms"), !signedIn);
  show($("accountInfo"), signedIn);
  $("authError").textContent = "";
  show($("authError"), false);
  if (signedIn) {
    $("accountEmail").textContent = currentUser.email;
    return;
  }
  const signup = mode === "signup";
  $("authTitle").textContent = t(signup ? "create_account" : "sign_in");
  $("authSubmit").textContent = t(signup ? "create_account" : "sign_in");
  $("authSwitch").textContent = t(signup ? "have_account" : "no_account");
  $("authPassword").autocomplete = signup ? "new-password" : "current-password";
  show($("passwordHint"), signup);
}

function authError(msg) {
  $("authError").textContent = msg;
  show($("authError"), true);
  announce(msg, true);
}

export function openAccount() {
  renderDialog();
  $("accountDialog").showModal();
  if (!currentUser) $("authEmail").focus();
}

async function submitAuth(e) {
  e.preventDefault();
  const body = { email: $("authEmail").value, password: $("authPassword").value };
  $("authSubmit").disabled = true;
  try {
    const { user } = await call(mode === "signup" ? "/api/auth/signup" : "/api/auth/login", body);
    $("authPassword").value = "";
    setUser(user);
    $("accountDialog").close();
    const msg = `${t("signed_in_as")} ${user.email}`;
    toast(msg);
    announce(msg);
  } catch (err) {
    authError(err.message);
  } finally {
    $("authSubmit").disabled = false;
  }
}

async function signOut() {
  await call("/api/auth/logout").catch(() => {});
  setUser(null);
  $("accountDialog").close();
  toast(t("signed_out"));
  announce(t("signed_out"));
}

async function deleteAccount(e) {
  e.preventDefault();
  try {
    await call("/api/account", { password: $("deletePassword").value }, "DELETE");
    $("deletePassword").value = "";
    setUser(null);
    $("accountDialog").close();
    toast(t("account_deleted"));
    announce(t("account_deleted"));
  } catch (err) {
    authError(err.message);
  }
}

// ---------- saved history (Impact tab) ----------
export async function renderSavedHistory() {
  const signedIn = Boolean(currentUser);
  show($("savedSignedOut"), !signedIn);
  show($("savedSignedIn"), signedIn);
  if (!signedIn) return;
  try {
    const data = await api("/api/history");
    $("savedCount").textContent = data.total;
    show($("clearHistoryBtn"), data.total > 0);
    $("savedHistory").innerHTML = data.scans.length
      ? data.scans.map((s) => {
          const when = new Date(s.created_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
          const label = s.query_text || (s.had_photo ? `📷 ${t("photo")}` : "");
          const items = s.items.map((it) => `<span class="mini-pill" style="--bin:${bin(it.bin).color}">${escapeHtml(it.name)} → ${escapeHtml(binLabel(it.bin))}</span>`).join(" ");
          return `<li class="saved-item">
            <div class="saved-main">
              <div class="saved-query">${escapeHtml(label)}</div>
              <div class="saved-items">${items}</div>
              <time class="muted small" datetime="${s.created_at}">${when}</time>
            </div>
            <button type="button" class="icon-btn danger" data-del="${s.id}" aria-label="${t("delete")}: ${escapeHtml(label)}"><span aria-hidden="true">🗑️</span></button>
          </li>`;
        }).join("")
      : `<li class="muted">${t("no_saved")}</li>`;
    $("savedHistory").querySelectorAll("[data-del]").forEach((btn) => btn.addEventListener("click", async () => {
      await call(`/api/history/${btn.dataset.del}`, null, "DELETE").catch((err) => toast(err.message));
      announce(t("deleted"));
      renderSavedHistory();
    }));
  } catch (err) {
    $("savedHistory").innerHTML = `<li class="muted">${escapeHtml(err.message)}</li>`;
  }
}

export async function initAccount() {
  $("accountBtn").addEventListener("click", openAccount);
  $("closeAccount").addEventListener("click", () => $("accountDialog").close());
  $("accountDialog").addEventListener("click", (e) => { if (e.target === $("accountDialog")) $("accountDialog").close(); });
  $("authForm").addEventListener("submit", submitAuth);
  $("authSwitch").addEventListener("click", () => { mode = mode === "login" ? "signup" : "login"; renderDialog(); });
  $("showPassword").addEventListener("change", (e) => { $("authPassword").type = e.target.checked ? "text" : "password"; });
  $("signOutBtn").addEventListener("click", signOut);
  $("deleteForm").addEventListener("submit", deleteAccount);
  $("savedSignInBtn").addEventListener("click", openAccount);
  $("clearHistoryBtn").addEventListener("click", async () => {
    await call("/api/history", null, "DELETE").catch((err) => toast(err.message));
    announce(t("deleted"));
    renderSavedHistory();
  });
  onUserChange(() => renderSavedHistory());
  try {
    const { user } = await api("/api/auth/me");
    setUser(user);
  } catch {
    setUser(null);
  }
}

export function refreshAccountLabels() {
  setUser(currentUser);
  if ($("accountDialog").open) renderDialog();
}
