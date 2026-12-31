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

/* One tap sends one Stop. Its answer goes through advance: a job that ended meanwhile unlocks the page. */
function stop(event) {
  event.currentTarget.disabled = true;   // the next banner draw enables it again if the Stop fails
  here(() => api("/api/episodes/" + ep.id + "/cancel", "POST"), advance).catch(fail);
}

function started(data) {
  heardVersion = ep.audio_version;
  ep = data;
  clock = null;
  drawEpisode();
  scrollTo(0, 0);
  poll();
}

/* Redraws the shelf in place. A row that looks the same keeps its node, and a changed one takes the focus over,
   so following a job never drops the keyboard focus or a half-finished tap. */
function redrawRows(root, items, make) {
  const old = new Map([...root.children].map((el) => [el.shown && el.shown.id, el]));
  const next = items.map((row) => {
    const looks = JSON.stringify([row, positions()[row.id]]);
    const was = old.get(row.id);
    return was && was.shown.looks === looks ? was : Object.assign(make(row), { shown: { id: row.id, looks } });
  });
  const focused = root.contains(document.activeElement) ? document.activeElement : null;
  const holder = focused && focused.closest(".ep");
  [...root.children].forEach((el) => { if (!next.includes(el)) el.remove(); });
  next.forEach((el, i) => { if (root.children[i] !== el) root.insertBefore(el, root.children[i] || null); });
  if (focused && !focused.isConnected) {
    const same = next.find((el) => el.shown.id === holder.shown.id);
    const target = same && same.querySelector(focused.matches(".play") ? ".play" : "h3 a");
    if (target) target.focus({ preventScroll: true });
  }
}

/* The parts that change are updated where they are, so Stop keeps the focus while the job moves on. */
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
  if (recording && p && p.total) {
    if (!clock) clock = { start: Date.now(), base: p.done };
    const done = p.done - clock.base;
    const left = done > 0 ? (Date.now() - clock.start) / 1000 / done * (p.total - p.done) : 0;
    detail = "Line " + p.done + " of " + p.total + (left > 5 ? ", about " + minutesText(Math.ceil(left / 10) * 10) + " left" : "");
  } else if (recording && !ep.script) detail = "Getting the voices ready.";
  if (/^Stopping/.test(ep.message || "")) detail = "Stopping after this step.";
  const title = recording ? "Recording" : finding ? "Finding topics" : "Writing";
  const turns = recording && ep.script ? timeline({ ...ep, audio: false }) : [];
  const end = turns.length ? turns[turns.length - 1].end : 0;
  let box = root.querySelector(".banner:not(.bad)");
  if (!box || box.dataset.kind !== title + end) {
    box = h("div", { class: "banner" },
      h("div", { role: "status" }, h("strong", {}, title), h("span", { class: "soft num" })),
      h("button", { class: "btn", type: "button", onclick: stop }, "Stop"),
      end ? strip(blocksOf(turns), end, "recording") : h("div", { class: "sweep" }));
    box.dataset.kind = title + end;
    root.replaceChildren(box);
  }
  const says = box.querySelector(".num");
  if (says.textContent !== detail) says.textContent = detail;
  box.querySelector("button").disabled = /^Stopping/.test(ep.message || "");
  if (end) box.lastChild.fill(p && p.done ? turns[Math.min(p.done, turns.length) - 1].end / end : 0);
}
