"use strict";
/* Saving the script: the autosave, the Earlier scripts list, and picking up another device's edit when the tab comes back.
   Loaded before app.js; it reads app.js state (ep, draft, tab, visit ...) only inside functions, like topics.js. */

let saveTimer = null;
let saving = null;
let dirty = false;         // the draft has changes the server has not taken
let revision = 0;         // counts edits, so a save knows whether more came in while it was away

function say(text, bad) { const el = $("saved"); if (el) { el.textContent = text; el.className = "saved" + (bad ? " bad" : ""); } }

function touched() {
  say("");
  dirty = true;
  revision++;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { saveTimer = null; saving = save(); }, 800);
}

/* A half-typed script is kept on the page, never sent: the server refuses empty lines. */
async function save() {
  if (!ep || !draft) return true;
  if (!draft.title.trim()) { say("Not saved: the episode needs a title.", true); return false; }
  if (draft.turns.some((t) => !t.text.trim())) { say("Not saved: one line is empty.", true); return false; }
  const id = ep.id, sent = revision;
  say("Saving…");
  try {
    const data = await api("/api/episodes/" + id + "/script", "PUT", draft);
    if (revision === sent) dirty = false;   // stays dirty until the server has it, so a signed-out page can keep the edit
    if (ep && ep.id === id) { ep = data; if (!saveTimer) say(ep.stale ? "Saved. Record again to hear the changes." : "Saved."); }
    return true;
  } catch (err) { dirty = true; say("Not saved: " + err.message, true); return false; }
}
async function flush() {
  await Promise.all([saving, topicSaves]);   // a script save and chip saves (topics.js) still on their way
  if (!dirty || !draft) return true;
  clearTimeout(saveTimer);
  saveTimer = null;
  saving = save();
  const ok = await saving;
  saving = null;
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
          draft = structuredClone(ep.script);
          drawEpisode();
          toast("Restored. The script it replaced is kept too.");
        } catch (err) { fail(err); }
      } }, "Restore")))));
  } catch (err) { root.replaceChildren(h("p", { class: "small" }, err.message)); }
}

document.addEventListener("visibilitychange", async () => {   // back on this tab: take edits made on another device before any are typed here, so an old copy never saves over them
  if (document.visibilityState !== "visible" || !ep || dirty || saving || starting) return;
  const mine = visit, id = ep.id;
  try {
    const data = await api("/api/episodes/" + id);
    if (mine !== visit || !ep || ep.id !== id || dirty || saving) return;
    if (JSON.stringify(data.script) === JSON.stringify(ep.script) && data.status === ep.status && data.title === ep.title) return;
    const y = scrollY; adopt(data, tab); scrollTo(0, y);
  } catch (err) { /* the next thing they do reports any trouble */ }
});
