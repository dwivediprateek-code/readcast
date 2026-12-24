"use strict";
/* Saving the script: the autosave, the Earlier scripts list, and picking up another device's edit when the tab comes back.
   Loaded before app.js; it reads app.js state (ep, draft, tab, visit ...) only inside functions, like topics.js. */

const CLASH = "Not saved: this script was changed on another device.";
let saveTimer = null;
let saving = null;         // the save at the end of the queue, while one is on its way
let dirty = false;         // the draft has changes the server has not taken
let revision = 0;         // counts edits, so a save knows whether more came in while it was away
let base = null;           // the version of the server copy the draft started from: only follow() and this page's own saves set it, never ep
let conflict = false;      // the server's script moved on: nothing is sent until the person chooses
let unsure = null;         // a save whose answer never came, sent again as it was before anything newer

/* The draft becomes a copy of the server's script. Always redraw after: the line editors hold on to the old turns. */
function follow(data) {
  draft = data.script ? structuredClone(data.script) : null;
  base = data.script_version;
  dirty = conflict = false;
  unsure = null;
}

function say(text, bad) { const el = $("saved"); if (el) { el.textContent = text; el.className = "saved" + (bad ? " bad" : ""); } }

function touched() {
  say("");
  dirty = true;
  revision++;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { saveTimer = null; save(); }, 800);
}

/* Saves go out one at a time, so each starts from the version the one before it was given. */
function save() {
  const turn = (saving || Promise.resolve()).then(send);
  const mine = saving = turn.finally(() => { if (saving === mine) saving = null; });
  return mine;
}

/* One turn in the queue. Everything is read as it is now, not as it was when the save was asked for.
   A half-typed script is kept on the page, never sent: the server refuses empty lines. */
async function send() {
  if (conflict) return false;
  if (!dirty || !ep || !draft) return true;
  if (unsure) {
    if (!await put(unsure)) return false;
    if (!dirty) return true;   // nothing was typed since that save
  }
  if (!draft.title.trim()) { say("Not saved: the episode needs a title.", true); return false; }
  if (draft.turns.some((t) => !t.text.trim())) { say("Not saved: one line is empty.", true); return false; }
  return put({ body: structuredClone({ ...draft, base_version: base }), revision });
}

async function put(attempt) {
  const id = ep.id;
  say("Saving…");
  try {
    const data = await api("/api/episodes/" + id + "/script", "PUT", attempt.body);
    if (!ep || ep.id !== id) return true;   // another episode is on screen: this answer is not about it
    ep = data;
    base = data.script_version;
    unsure = null;
    if (revision === attempt.revision) dirty = false;   // stays dirty until the server has it, so a signed-out page can keep the edit
    if (!saveTimer) say(ep.stale ? "Saved. Record again to hear the changes." : "Saved.");
    return true;
  } catch (err) {
    if (!ep || ep.id !== id) return true;
    dirty = true;
    if (err.conflict) { conflict = true; unsure = null; say(CLASH, true); return false; }
    if (!err.status || err.status >= 500) unsure = attempt;   // it may have landed: find out before sending anything newer
    else if (err.status !== 409) unsure = null;                // 409 here is "working", which says nothing about that save
    say("Not saved: " + err.message, true);
    return false;
  }
}

async function flush() {
  await Promise.all([saving, topicSaves]);   // a script save and chip saves (topics.js) still on their way
  if (!dirty || !draft) return true;
  clearTimeout(saveTimer);
  saveTimer = null;
  const ok = await save();
  if (!ok) toast(($("saved") && $("saved").textContent) || "The script was not saved.");
  return ok;
}
window.addEventListener("beforeunload", (event) => { if (dirty && !leaving) event.preventDefault(); });  // leaving = signing in or out: a late save failure must not bring the prompt back

async function listVersions(root) {
  try {
    const { versions } = await api("/api/episodes/" + ep.id + "/scripts");
    if (!versions.length) { root.replaceChildren(h("p", { class: "small soft" }, "None yet. Writing or rewriting keeps the old script here.")); return; }
    root.replaceChildren(h("ul", { class: "versions" }, versions.reverse().map((v) => h("li", {},
      h("span", {}, day(v.created) + ", " + new Date(v.created).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }), h("span", { class: "soft", style: "display:block" }, count(v.words, "word"))),
      h("button", { class: "btn", type: "button", disabled: busy(ep), onclick: async () => {
        try {
          if (!await flush()) return;
          ep = await api("/api/episodes/" + ep.id + "/scripts/" + v.n + "/restore", "POST");
          follow(ep);
          drawEpisode();
          toast("Restored. The script it replaced is kept too.");
        } catch (err) { fail(err); }
      } }, "Restore")))));
  } catch (err) { root.replaceChildren(h("p", { class: "small" }, err.message)); }
}

document.addEventListener("visibilitychange", async () => {   // back on this tab: take edits made on another device before any are typed here, so an old copy never saves over them
  if (document.visibilityState !== "visible" || !ep || dirty || saving || starting) return;
  const mine = visit, id = ep.id, seen = revision;
  try {
    const data = await api("/api/episodes/" + id);
    if (mine !== visit || !ep || ep.id !== id || dirty || saving || revision !== seen) return;   // typed or saved meanwhile: this answer is older
    if (data.script_version === base && data.status === ep.status && data.title === ep.title) return;
    const y = scrollY; adopt(data, tab); scrollTo(0, y);
  } catch (err) { /* the next thing they do reports any trouble */ }
});
window.addEventListener("popstate", async () => { await flush(); route(); });
