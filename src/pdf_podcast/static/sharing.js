"use strict";
/* Sharing one episode by link, in the app: the Share button, its dialog and the Shared label.
   app.js only calls shareTools() from the episode's tools and sharedTag() from a shelf row. */

const shareBox = $("share");
let sharedNow = null;     // the episode the dialog is about

const canSendLink = () => !!navigator.share && matchMedia("(pointer: coarse)").matches;

/* The small Shared label. On the episode page it always exists and is hidden until the link is made. */
function sharedTag(e, always) {
  return always || e.shared ? h("span", { class: "shared-tag", "data-shared-for": e.id, hidden: !e.shared }, "Shared") : null;
}

/* What sits beside Delete on an episode with a recording. Never disabled while a job runs. */
function shareTools(e) {
  if (!e.audio) return null;
  return [sharedTag(e, true), h("button", { class: "quiet", type: "button", "data-share": e.id, onclick: () => openShare(e) }, "Share")];
}

function markShared(e, on) {
  e.shared = on;
  const row = rows.find((r) => r.id === e.id);   // the shelf's copy, so its label is right when you go back
  if (row) row.shared = on;
  document.querySelectorAll('[data-shared-for="' + e.id + '"]').forEach((el) => { el.hidden = !on; });
}

/* ---------- how the link has been listened to (spec 006) ---------- */

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const two = (n) => String(n).padStart(2, "0");
let statsAsk = 0;         // each load takes a number; an answer that finds a newer number is dropped

function listenedText(seconds) {
  if (!(seconds >= 60)) return "under 1 min";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return minutes + " min";
  return Math.floor(minutes / 60) + " h" + (minutes % 60 ? " " + (minutes % 60) + " min" : "");
}

/* "21 Dec, 14:05" in this device's time zone, with the year only when it isn't the current one. Built by hand so no locale changes it. */
function lastPlayedText(iso, now) {
  const at = new Date(iso);
  if (!iso || Number.isNaN(at.getTime())) return "";
  const year = at.getFullYear() === now.getFullYear() ? "" : " " + at.getFullYear();
  return at.getDate() + " " + MONTHS[at.getMonth()] + year + ", " + two(at.getHours()) + ":" + two(at.getMinutes());
}

function drawStats(s) {
  const box = $("share-stats");
  if (!(s.plays > 0)) { box.replaceChildren(h("p", { class: "small" }, "No plays yet.")); return; }
  const item = (label, value) => h("div", {}, h("dt", {}, label), h("dd", {}, value));
  box.replaceChildren(
    h("dl", { class: "stats" }, item("Plays", String(s.plays)), item("Listened", listenedText(s.listened)),
      item("Finished", s.finished + " of " + s.plays + (s.plays === 1 ? " play" : " plays")), item("Last played", lastPlayedText(s.last, new Date()))),
    h("p", { class: "soft small" }, "A play is a visit that listened for 10 seconds or more (or to all of a shorter episode). No names or devices are recorded."));
}

async function loadStats(retry) {
  const id = sharedNow.id;
  const mine = ++statsAsk;
  try {
    const stats = await api("/api/episodes/" + id + "/share/stats");
    if (mine !== statsAsk) return;
    drawStats(stats);
    if (retry) focusLink();
  } catch (err) {
    if (mine !== statsAsk) return;
    const again = h("button", { class: "btn", type: "button", onclick: (event) => { event.currentTarget.disabled = true; loadStats(true); } }, "Try again");
    $("share-stats").replaceChildren(h("p", { class: "small" }, "Couldn't load listening stats."), again);
    if (retry) again.focus();   // a retry that fails again keeps the keyboard on Try again
  }
}

function drawShare(link) {
  statsAsk += 1;   // whatever was being asked for belongs to the last picture
  $("share-stats").replaceChildren();
  const on = !!link;
  $("share-make").hidden = on;
  $("share-have").hidden = !on;
  $("share-ask").hidden = true;
  $("share-have").querySelector(".row").hidden = false;   // closing in the middle of "Stop sharing?" must not leave the buttons hidden
  $("share-status").textContent = "";
  if (!on) return;
  $("share-link").value = link.url;
  $("share-private").hidden = !link.private;
  const send = canSendLink();
  $("share-send").hidden = !send;
  $("share-copy").classList.toggle("main", !send);
}

const focusLink = () => ($("share-send").hidden ? $("share-copy") : $("share-send")).focus();

async function openShare(e) {
  sharedNow = e;
  $("share-status").textContent = "";
  try {
    const link = await api("/api/episodes/" + e.id + "/share");
    drawShare(link.shared ? link : null);
  } catch (err) { toast(err.message); return; }
  shareBox.showModal();
  if ($("share-make").hidden) { focusLink(); loadStats(false); } else $("share-create").focus();
}

function closeShare() { shareBox.close(); }
shareBox.addEventListener("close", () => {
  statsAsk += 1;
  const button = sharedNow && document.querySelector('[data-share="' + sharedNow.id + '"]');
  if (button) button.focus();
});
$("share-close").addEventListener("click", closeShare);
shareBox.addEventListener("click", (event) => { if (event.target === shareBox) closeShare(); });

$("share-create").addEventListener("click", async () => {
  const button = $("share-create");
  if (button.disabled) return;
  button.disabled = true;   // one tap, one request
  try {
    const link = await api("/api/episodes/" + sharedNow.id + "/share", "POST");
    markShared(sharedNow, true);
    drawShare(link);
    drawStats({ plays: 0 });   // a new link has no plays, so there is nothing to ask
    focusLink();
  } catch (err) { $("share-status").textContent = err.message; } finally { button.disabled = false; }
});

$("share-copy").addEventListener("click", async () => {
  const box = $("share-link");
  try {
    if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("no clipboard");
    await navigator.clipboard.writeText(box.value);
    $("share-status").textContent = "Copied.";
  } catch (err) {
    box.focus();
    box.select();
    box.setSelectionRange(0, box.value.length);
    $("share-status").textContent = matchMedia("(pointer: coarse)").matches ? "Link selected. Tap Copy in the menu that appears." : "Link selected. Press Ctrl+C (Cmd+C on a Mac) to copy.";
  }
});

$("share-send").addEventListener("click", async () => {
  try { await navigator.share({ title: sharedNow.title, url: $("share-link").value }); } catch (err) { /* closed without sending */ }
});

$("share-stop").addEventListener("click", () => { $("share-have").querySelector(".row").hidden = true; $("share-ask").hidden = false; $("share-sure").focus(); });
$("share-keep").addEventListener("click", () => { $("share-ask").hidden = true; $("share-have").querySelector(".row").hidden = false; $("share-stop").focus(); });
$("share-sure").addEventListener("click", async () => {
  const button = $("share-sure");
  if (button.disabled) return;
  button.disabled = true;
  try {
    await api("/api/episodes/" + sharedNow.id + "/share", "DELETE");
    markShared(sharedNow, false);
    $("share-have").querySelector(".row").hidden = false;
    drawShare(null);
    $("share-status").textContent = "Sharing stopped. The old link no longer works.";
    $("share-create").focus();
  } catch (err) { $("share-status").textContent = err.message; } finally { button.disabled = false; }
});
