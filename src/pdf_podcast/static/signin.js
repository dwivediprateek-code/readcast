"use strict";
/* Sign-in page: shows the state the server chose, guards double submits, toggles the password. */
(() => {
  const body = document.body;
  const form = document.getElementById("form");
  const field = document.getElementById("password");
  const user = document.getElementById("username");
  const note = document.getElementById("note");
  const go = document.getElementById("go");
  const reveal = document.getElementById("reveal");
  const state = body.dataset.state || "ready";
  const next = form.elements.next.value;
  let submitting = false;

  const say = (text, bad) => { note.textContent = text; note.classList.toggle("err", Boolean(bad)); note.classList.toggle("fail", Boolean(bad)); };
  const minutes = (n) => (n === 1 ? "1 minute" : n + " minutes");

  if (state === "unset") {
    form.hidden = true;
    document.getElementById("unset").hidden = false;
  } else if (state === "wrong") {
    say("That username or password isn't right.", true);
    field.value = "";
    field.focus();
  } else if (state.startsWith("locked:")) {
    say("Too many tries. Try again in " + minutes(Number(state.slice(7)) || 1) + ".", true);
    field.value = "";
    field.focus();
  } else {
    (user.value ? field : user).focus();
    try {
      if (sessionStorage.getItem("readcast-expired")) {
        say("You were signed out. Sign in again to keep working.");
        sessionStorage.removeItem("readcast-expired");
      }
    } catch (err) { /* private window */ }
  }

  // A failed sign-in answers at /signin; put the address back so a reload asks for the page again.
  if (location.pathname === "/signin") history.replaceState(null, "", next);

  reveal.addEventListener("click", () => {
    const shown = field.type === "text";
    field.type = shown ? "password" : "text";
    reveal.textContent = shown ? "Show" : "Hide";
    reveal.setAttribute("aria-pressed", String(!shown));
    field.focus();
  });

  form.addEventListener("submit", (event) => {
    const empty = !user.value.trim() ? user : !field.value.trim() ? field : null;
    if (submitting || empty) {
      event.preventDefault();
      if (!submitting) {
        say(empty === user ? "Enter your username." : "Enter your password.", true);
        empty.focus();
      }
      return;
    }
    submitting = true;
    go.setAttribute("aria-busy", "true");
    go.textContent = "Signing in…";
  });

  // Coming back with the Back button must not leave the button stuck.
  addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    submitting = false;
    go.removeAttribute("aria-busy");
    go.textContent = "Sign in";
  });
})();
