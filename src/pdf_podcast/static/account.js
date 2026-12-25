"use strict";
/* The account menu (who you are, Podcast feed, Change password, Sign out) and what happens when the session ends under an open page.
   Loaded after core.js and before app.js; it reads app.js state (ep, draft, dirty ...) only when called. */

let leaving = false;          // set while signing out or going to sign in, so nothing else reacts
const HELD = "readcast-" + (ACCOUNT_KEY || "none") + "-held"; // an unsaved script edit, kept in this tab across a sign-in, for this account only
const EXPIRED = "readcast-expired";

/* Drafts held for anyone else (or from before accounts) are not this person's to see: drop them. */
try {
  for (const key of Object.keys(sessionStorage)) if (/^readcast-(held|[0-9a-f]+-held)$/.test(key) && key !== HELD) sessionStorage.removeItem(key);
} catch (err) { /* private window */ }

/* The held draft goes when its episode is not here (404), so it never lands on an episode that isn't this person's. */
function dropHeldFor(path) {
  try {
    const held = JSON.parse(sessionStorage.getItem(HELD) || "null");
    if (held && String(path).includes("/api/episodes/" + held.episode)) sessionStorage.removeItem(HELD);
  } catch (err) { /* nothing held */ }
}

/* A request came back 401: stash any unsaved edit, then reload. The server answers a signed-out page with the sign-in page. */
function signedOut() {
  if (leaving) return;
  leaving = true;
  try {
    if (dirty && draft && ep) sessionStorage.setItem(HELD, JSON.stringify({ episode: ep.id, draft, base }));
    sessionStorage.setItem(EXPIRED, "1");
  } catch (err) { /* private window: the edit is lost, the sign-in still works */ }
  dirty = false;               // so the leave-page prompt doesn't block the reload
  location.reload();
}

/* After sign-in the same episode opens again: put the held edit back and let the normal autosave send it. */
function restoreHeldDraft(data) {
  let held = null;
  try { held = JSON.parse(sessionStorage.getItem(HELD) || "null"); sessionStorage.removeItem(HELD); } catch (err) { return; }
  if (!held || held.episode !== data.id || !held.draft || !data.script) return;
  draft = held.draft;
  base = typeof held.base === "string" && held.base ? held.base : "";   // "" never matches, so a draft that names no version is asked about
  touched();
}

/* Download is a plain link, so check the session first: a signed-out page shows sign-in, not a failed download. */
async function checkedDownload(event) {
  const link = event.currentTarget;
  if (link.dataset.checked) { delete link.dataset.checked; return; }
  event.preventDefault();
  try {
    await request("/api/episodes");
    link.dataset.checked = "1";
    link.click();
  } catch (err) { /* signedOut() is already reloading, or Readcast is not answering */ }
}

/* The player can't see a 401 itself. When it fails, ask the server whether the session is the reason. */
$("player").addEventListener("error", () => { request("/api/episodes").catch(() => {}); });

async function signOut() {
  leaving = true;
  clearTimeout(saveTimer); saveTimer = null;
  clearTimeout(pollTimer);
  dirty = false; draft = null;
  try { sessionStorage.removeItem(HELD); sessionStorage.removeItem(EXPIRED); } catch (err) { /* nothing held */ }
  store.remove("positions");   // this person's saved places go with them; the next person on this device starts clean
  const player = $("player");
  player.pause();
  player.removeAttribute("src");
  player.load();
  if (typeof sample !== "undefined" && sample) { sample.pause(); sample = null; }
  now = null;
  if ("mediaSession" in navigator) navigator.mediaSession.metadata = null;
  document.title = "Readcast";
  try { await fetch("/signout", { method: "POST" }); } catch (err) { /* the page below asks for the password anyway if it worked */ }
  location.replace("/");
}

/* ---------- the menu ---------- */

const accountButton = $("account");
const accountMenu = $("account-menu");
const menuItems = () => [...accountMenu.querySelectorAll("[role=menuitem]")];

function closeMenu(returnFocus) {
  accountMenu.hidden = true;
  accountButton.setAttribute("aria-expanded", "false");
  if (returnFocus) accountButton.focus();
}
const whoName = $("who-name"), whoUsage = $("who-usage"), whoNote = $("who-note");
const gigabytes = (bytes) => String(Math.round(bytes / 1e8) / 10);   // 1 GB = 1,000,000,000 bytes, one decimal
/* "2 of 5 AI scripts · 18 of 20 rewrites left today · 0.4 of 2 GB used" (members only). */
function usageLine(usage) {
  const left = (row) => Math.max(0, row.limit - row.used);
  return `${left(usage.scripts)} of ${usage.scripts.limit} AI scripts · ${left(usage.rewrites)} of ${usage.rewrites.limit} rewrites left today · ${gigabytes(usage.storage.used)} of ${gigabytes(usage.storage.limit)} GB used`;
}
/* Who is signed in, and (for members) their usage and the privacy note. Read when the page loads and again whenever the menu opens. */
async function refreshAccount() {
  try {
    const info = await api("/api/account");
    whoName.textContent = info.username;
    whoNote.hidden = info.role === "owner";
    whoUsage.hidden = !info.usage;
    whoUsage.textContent = info.usage ? usageLine(info.usage) : "";
    $("password-user").value = $("password-user").defaultValue = info.username;   // reset() keeps it
  } catch (err) { /* the menu still works without it */ }
}
refreshAccount();

function openMenu() {
  refreshAccount();
  accountMenu.hidden = false;
  accountButton.setAttribute("aria-expanded", "true");
  menuItems()[0].focus();
}
accountButton.addEventListener("click", () => (accountMenu.hidden ? openMenu() : closeMenu(true)));
accountMenu.addEventListener("keydown", (event) => {
  const items = menuItems(), at = items.indexOf(document.activeElement);
  if (event.key === "Escape") { event.preventDefault(); closeMenu(true); }
  else if (event.key === "ArrowDown") { event.preventDefault(); items[(at + 1) % items.length].focus(); }
  else if (event.key === "ArrowUp") { event.preventDefault(); items[(at - 1 + items.length) % items.length].focus(); }
});
/* Tabbing away closes the menu. Focus going to nothing does not: Safari and iPhone let go of focus when a button is pressed,
   and closing then would hide the item before the tap lands. Tapping outside is handled by the pointerdown below. */
accountMenu.addEventListener("focusout", (event) => {
  const next = event.relatedTarget;
  if (next && !accountMenu.hidden && !accountMenu.contains(next) && next !== accountButton) closeMenu(false);
});
document.addEventListener("pointerdown", (event) => {
  if (!accountMenu.hidden && !accountMenu.contains(event.target) && !accountButton.contains(event.target)) closeMenu(false);
});
$("menu-out").addEventListener("click", () => { closeMenu(false); signOut(); });
$("menu-feed").addEventListener("click", () => { closeMenu(false); openFeed(); });
$("menu-pass").addEventListener("click", () => { closeMenu(false); openPassword(); });

/* ---------- the private feed ---------- */

const feedBox = $("feed");
const feedLink = $("feed-link");
const feedStatus = $("feed-status");
const feedAsk = $("feed-ask");
const coarse = () => matchMedia("(pointer: coarse)").matches;

async function showFeedLink(path) {
  feedLink.value = location.origin + path;
}
async function openFeed() {
  feedStatus.textContent = "";
  feedAsk.hidden = true;
  $("feed-reset").hidden = false;
  try {
    await showFeedLink((await api("/api/feed")).path);
  } catch (err) { toast(err.message); return; }
  feedBox.showModal();
  $("feed-copy").focus();
}
$("feed-close").addEventListener("click", () => feedBox.close());
feedBox.addEventListener("close", () => accountButton.focus());
feedBox.addEventListener("click", (event) => { if (event.target === feedBox) feedBox.close(); });

$("feed-copy").addEventListener("click", async () => {
  try {
    if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("no clipboard");
    await navigator.clipboard.writeText(feedLink.value);
    feedStatus.textContent = "Copied.";
  } catch (err) {
    feedLink.focus();
    feedLink.select();
    feedLink.setSelectionRange(0, feedLink.value.length);
    feedStatus.textContent = coarse() ? "Link selected. Tap Copy in the menu that appears." : "Link selected. Press Ctrl+C (Cmd+C on a Mac) to copy.";
  }
});

$("feed-reset").addEventListener("click", () => {
  $("feed-reset").hidden = true;
  feedAsk.hidden = false;
  $("feed-sure").focus();
});
$("feed-keep").addEventListener("click", () => { feedAsk.hidden = true; $("feed-reset").hidden = false; $("feed-reset").focus(); });
$("feed-sure").addEventListener("click", async () => {
  try {
    await showFeedLink((await api("/api/feed/reset", "POST")).path);
    feedStatus.textContent = "New link ready. The old one no longer works.";
  } catch (err) { feedStatus.textContent = err.message; }
  feedAsk.hidden = true;
  $("feed-reset").hidden = false;
  $("feed-reset").focus();
});
