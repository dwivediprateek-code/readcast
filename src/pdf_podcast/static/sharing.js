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

function drawShare(link) {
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
  if ($("share-make").hidden) focusLink(); else $("share-create").focus();
}

function closeShare() { shareBox.close(); }
shareBox.addEventListener("close", () => {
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
