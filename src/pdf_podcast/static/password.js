"use strict";
/* The Change password dialog. Loaded after account.js; app.js doesn't know about it.
   It uses api(), which treats only a 401 as "signed out": a wrong current password is a 403 and stays on this form. */

const passwordBox = $("password");
const passwordForm = $("password-form");
const passwordStatus = $("password-status");
const passwordFields = ["password-current", "password-new", "password-again"].map($);
let passwordBusy = false;

const charCount = (text) => [...text].length;                     // the server counts characters, not UTF-16 units
const passwordSay = (text, bad) => { passwordStatus.textContent = text; passwordStatus.classList.toggle("bad", Boolean(bad)); passwordStatus.classList.toggle("fail", Boolean(bad)); };

function showPasswords(shown) {
  for (const field of passwordFields) field.type = shown ? "text" : "password";
  $("password-reveal").textContent = shown ? "Hide passwords" : "Show passwords";
  $("password-reveal").setAttribute("aria-pressed", String(shown));
}

function openPassword() {
  passwordForm.reset();
  showPasswords(false);
  passwordSay("");
  passwordBox.showModal();
  passwordFields[0].focus();
}

passwordBox.addEventListener("close", () => { showPasswords(false); accountButton.focus(); });
passwordBox.addEventListener("click", (event) => { if (event.target === passwordBox) passwordBox.close(); });
$("password-close").addEventListener("click", () => passwordBox.close());
$("password-reveal").addEventListener("click", () => showPasswords($("password-reveal").getAttribute("aria-pressed") !== "true"));

/* The limits are written once here and once in auth.py; tests/test_password_limits.py fails if they differ. */
const PASSWORD_MIN = 8, PASSWORD_MAX = 1024;

/* What can be said before sending: the server checks again, in the same order (length, then spaces). Returns a message and the field to fix, or null. */
function passwordProblem(current, next, again) {
  if (!current) return ["Enter your current password.", passwordFields[0]];
  if (charCount(next) < PASSWORD_MIN || charCount(next) > PASSWORD_MAX) return [`The new password must be ${PASSWORD_MIN} to ${PASSWORD_MAX.toLocaleString("en-US")} characters.`, passwordFields[1]];
  if (!next.trim()) return ["The password can't be only spaces.", passwordFields[1]];
  if (next !== again) return ["The two new passwords don't match.", passwordFields[2]];
  return null;
}

passwordForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (passwordBusy) return;
  const [current, next, again] = passwordFields.map((field) => field.value);
  const problem = passwordProblem(current, next, again);
  if (problem) { passwordSay(problem[0], true); problem[1].focus(); return; }
  passwordBusy = true;
  $("password-go").setAttribute("aria-busy", "true");
  passwordSay("Changing…");
  try {
    await api("/api/account/password", "POST", { current, new: next });
    passwordForm.reset();
    passwordSay("Password changed. Your other devices are signed out.");
    $("password-close").focus();
  } catch (err) {
    passwordSay(err.message, true);
    if (/current password/.test(err.message)) { passwordFields[0].select(); passwordFields[0].focus(); }
  } finally {
    passwordBusy = false;
    $("password-go").removeAttribute("aria-busy");
  }
});
