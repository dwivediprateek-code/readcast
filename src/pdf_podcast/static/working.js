"use strict";
/* Work in progress: starting a job, stopping it, and the banner that shows how far it is.
   Loaded before app.js; it uses the app's shared state (ep, form, visit ...) and helpers only inside functions, like saving.js. */

/* Asks the server for something, then draws the answer, but only if the person is still on the same screen.
   Without this, a slow answer is drawn over whatever they opened since. */
async function here(ask, draw) {
  const mine = visit;
  const data = await ask();
  if (mine === visit) draw(data);
}

let starting = 0;   // the visit that is starting something: a second tap there would only earn "already working", or do it twice
async function once(ask, draw) {
  if (starting === visit) return;
  const mine = starting = visit;
  try { if (await flush() && mine === visit) await here(ask, draw); } catch (err) { fail(err); } finally { if (starting === mine) starting = 0; }
}

const write = () => once(() => api("/api/episodes/" + ep.id + "/script", "POST", {
  model: form.model, job: form.job, minutes: form.minutes, focus: form.focus, record: form.straight ? voiceSettings() : undefined,
}), started);
const rewrite = (section) => once(() => api("/api/episodes/" + ep.id + "/script/section", "POST", { section }), started);
const record = () => once(() => api("/api/episodes/" + ep.id + "/render", "POST", voiceSettings()), started);

function started(data) {
  heardVersion = ep.audio_version;
  ep = data;
  clock = null;
  drawEpisode();
  scrollTo(0, 0);
  poll();
}

function drawBanner() {
  const root = $("banner");
  if (!root) return;
  if (ep.error && !busy(ep)) {
    root.replaceChildren(h("div", { class: "banner bad", role: "alert" }, h("div", {}, h("strong", {}, "That did not finish"), ep.error)));
    return;
  }
  if (!busy(ep)) { root.replaceChildren(); return; }
  const recording = ep.status === "rendering";
  const finding = ep.work === "topics";
  const p = ep.progress;
  let detail = finding ? "Skimming your sources." : ep.message || "";
  let meter = h("div", { class: "sweep" });
  if (recording && p && p.total) {
    if (!clock) clock = { start: Date.now(), base: p.done };
    const done = p.done - clock.base;
    const left = done > 0 ? (Date.now() - clock.start) / 1000 / done * (p.total - p.done) : 0;
    detail = "Line " + p.done + " of " + p.total + (left > 5 ? ", about " + minutesText(Math.ceil(left / 10) * 10) + " left" : "");
  }
  if (recording && ep.script) {
    const turns = timeline({ ...ep, audio: false });
    meter = strip(blocksOf(turns), turns[turns.length - 1].end, "recording");
    meter.fill(p && p.done ? turns[Math.min(p.done, turns.length) - 1].end / turns[turns.length - 1].end : 0);
  } else if (recording) detail = "Getting the voices ready.";
  const stopping = /^Stopping/.test(ep.message || "");
  root.replaceChildren(h("div", { class: "banner" },
    h("div", { role: "status" }, h("strong", {}, recording ? "Recording" : finding ? "Finding topics" : "Writing"), h("span", { class: "soft num" }, stopping ? "Stopping after this step." : detail)),
    h("button", { class: "btn", type: "button", disabled: stopping, onclick: () => here(() => api("/api/episodes/" + ep.id + "/cancel", "POST"), (data) => { ep = data; drawBanner(); }).catch(fail) }, "Stop"), meter));
}
