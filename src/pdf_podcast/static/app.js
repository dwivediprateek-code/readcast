"use strict";
/* Readcast. One page, two places: the shelf (/) and an episode (/?episode=id&tab=sources|script|listen).
   The <audio> element lives outside both, so moving around never stops playback. */

const $ = (id) => document.getElementById(id);
const audio = $("player");
const view = $("view");
const RATES = [1, 1.25, 1.5, 1.75, 2];
const WPM = 150;

const ICON = {
  play: '<svg viewBox="0 0 20 20"><path d="M5 2.5v15l12.5-7.5z"/></svg>',
  pause: '<svg viewBox="0 0 20 20"><path d="M4 3h4v14H4zM12 3h4v14h-4z"/></svg>',
};

let options = { models: [], voices: [] };
let rows = [];            // shelf
let ep = null;            // episode being looked at
let tab = "listen";
let draft = null;         // editable copy of ep.script
let form = null;          // format, length, voices for ep
let now = null;           // episode loaded in the player
let pollTimer = null;
let saveTimer = null;
let saving = null;
let dirty = false;         // the draft has changes the server has not taken
let heardVersion = 0;     // the recording that existed when this job started
let clock = null;         // for the time-left estimate
let visit = 0;            // guards against a slow response landing on a newer view
let follow = true;

/* ---------- helpers ---------- */

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "html") el.innerHTML = value;           // only ever our own icons
    else if (key === "style") el.style.cssText = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key in el && !key.startsWith("aria")) el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
}

const store = {
  get(key) { try { return localStorage.getItem("readcast-" + key) ?? localStorage.getItem("readout-" + key); } catch (err) { return null; } },
  set(key, value) { try { localStorage.setItem("readcast-" + key, value); } catch (err) { /* private window */ } },
};

async function api(path, method, body, type) {
  const init = { method: method || "GET" };
  if (body !== undefined) {
    init.body = type ? body : JSON.stringify(body);
    init.headers = { "Content-Type": type || "application/json" };
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch (err) {
    throw new Error("Readcast is not answering. Check that it is still running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "That did not work (" + response.status + ").");
  return data;
}

function time(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const hours = Math.floor(s / 3600);
  const mins = Math.floor(s / 60) % 60;
  return (hours ? hours + ":" + String(mins).padStart(2, "0") : mins) + ":" + String(s % 60).padStart(2, "0");
}
const minutesText = (seconds) => (seconds < 60 ? Math.max(1, Math.round(seconds)) + " sec" : Math.round(seconds / 60) + " min");
const count = (n, word) => n.toLocaleString() + " " + word + (n === 1 ? "" : "s");
const words = (text) => String(text || "").split(/\s+/).filter(Boolean).length;
const named = (text) => { const t = String(text || "Section"); return t === "body" ? "Main part" : t[0].toUpperCase() + t.slice(1); };

function day(iso) {
  const date = new Date(iso);
  if (isNaN(date)) return "";
  const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(new Date()) - midnight(date)) / 86400000);
  if (days === 0) return "Today";
  if (days === 1) return "Yesterday";
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: days > 300 ? "numeric" : undefined });
}

let toastTimer = null;
function toast(text, action, run) {
  const el = $("toast");
  el.replaceChildren(h("span", {}, text));
  if (action) el.append(h("button", { type: "button", onclick: () => { el.hidden = true; run(); } }, action));
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, action ? 8000 : 5000);
}
const fail = (err) => toast(err.message || String(err));

function grow(area) {
  if (CSS.supports("field-sizing", "content")) return;
  const fit = () => { area.style.height = "auto"; area.style.height = area.scrollHeight + "px"; };
  area.addEventListener("input", fit);
  requestAnimationFrame(fit);
}

const busy = (e) => !!e && (e.status === "scripting" || e.status === "rendering");
const voiceOf = (id) => options.voices.find((v) => v.id === id) || { name: id, region: "", gender: "" };
/* An imported script brings its own names. Otherwise people go by their voice. */
const nameOf = (script, guest, host, second) => (script.names && script.names[guest ? "guest" : "host"]) || voiceOf(guest ? second : host).name;
const coverOf = (e) => "/api/episodes/" + e.id + "/cover?v=" + (e.audio_version || 0) + "-" + encodeURIComponent((e.title || "").slice(0, 40));

/* ---------- timing ---------- */

/* When each turn is spoken. Newer recordings store exact cues. For an older one,
   turns share out the known duration by length, pinned to chapter marks where they match. */
function timeline(e) {
  const script = e.audio ? e.recorded || e.script : e.script;
  const turns = (script && script.turns) || [];
  if (!turns.length) return [];
  const size = (t) => Math.max(1, t.text.length);
  let section = -1;
  let last = null;
  const out = turns.map((t) => {
    if (t.section !== last) { last = t.section; section += 1; }
    return { speaker: t.speaker, name: t.section, text: t.text, section, start: 0, end: 0 };
  });
  const cues = e.audio ? e.cues || [] : [];
  if (cues.length === out.length) {
    out.forEach((t, i) => { t.start = Number(cues[i].start); t.end = Number(cues[i].end); });
    return out;
  }
  const total = e.audio && e.duration ? e.duration : turns.reduce((n, t) => n + words(t.text), 0) / WPM * 60;
  const marks = e.audio ? e.chapters || [] : [];
  const pinned = marks.length === section + 1;
  const spans = pinned
    ? marks.map((m, i) => [Number(m.start), i + 1 < marks.length ? Number(marks[i + 1].start) : total])
    : [[0, total]];
  spans.forEach(([from, to], i) => {
    const group = pinned ? out.filter((t) => t.section === i) : out;
    const sum = group.reduce((n, t) => n + size(t), 0);
    let at = from;
    for (const t of group) { t.start = at; at += (to - from) * size(t) / sum; t.end = at; }
  });
  return out;
}

function chaptersOf(turns) {
  const out = [];
  for (const t of turns) {
    const prev = out[out.length - 1];
    if (prev && prev.section === t.section) prev.end = t.end;
    else out.push({ section: t.section, title: named(t.name), start: t.start, end: t.end });
  }
  return out;
}

/* ---------- the strip ---------- */

function lanes(blocks, total, on) {
  return h("div", { class: "lanes " + (on ? "on" : "off") }, blocks.map((b) => h("i", {
    class: b.g ? "g" : null,
    style: "left:" + (100 * b.start / total) + "%;width:max(1.5px,calc(" + (100 * (b.end - b.start) / total) + "% - 2px))",
  })));
}

function strip(blocks, total, cls) {
  const el = h("div", { class: "strip " + (cls || "") + (blocks.some((b) => b.g) ? " duo" : "") });
  const on = lanes(blocks, total || 1, true);
  el.append(lanes(blocks, total || 1, false), on);
  el.fill = (part) => { on.style.clipPath = "inset(0 " + (100 - 100 * Math.min(1, Math.max(0, part))) + "% 0 0)"; };
  el.fill(1);
  return el;
}

const blocksOf = (turns) => turns.map((t) => ({ g: t.speaker === "guest", start: t.start, end: t.end }));

function shapeBlocks(shape) {
  let at = 0;
  return (shape || []).map(([who, size]) => { const b = { g: who === "g", start: at, end: at + size }; at += size; return b; });
}

/* A strip you can drag or drive with the arrow keys. */
function scrubber(e, turns, cls) {
  const total = e.duration || (turns.length ? turns[turns.length - 1].end : 1);
  const el = strip(blocksOf(turns), total, cls);
  const head = h("div", { class: "head" });
  el.append(head);
  el.tabIndex = 0;
  el.setAttribute("role", "slider");
  el.setAttribute("aria-label", "Position in " + e.title);
  el.setAttribute("aria-valuemin", "0");
  el.setAttribute("aria-valuemax", String(Math.round(total)));
  el.paint = (t) => {
    el.fill(t / total);
    head.style.left = Math.min(100, 100 * t / total) + "%";
    el.setAttribute("aria-valuenow", String(Math.round(t)));
    el.setAttribute("aria-valuetext", time(t) + " of " + time(total));
  };
  const at = (event) => {
    const box = el.getBoundingClientRect();
    return Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * total;
  };
  el.addEventListener("pointerdown", (event) => {
    el.setPointerCapture(event.pointerId);
    el.dragging = true;
    el.paint(at(event));
  });
  el.addEventListener("pointermove", (event) => { if (el.dragging) el.paint(at(event)); });
  el.addEventListener("pointerup", (event) => { el.dragging = false; if (!heroSeen) follow = true; playAt(e, at(event)); });
  el.addEventListener("pointercancel", () => { el.dragging = false; paint(); });
  el.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 }[event.key];
    if (!step) return;
    event.preventDefault();
    event.stopPropagation();
    seek(e, positionOf(e) + step);
  });
  el.paint(positionOf(e));
  return el;
}

/* ---------- player ---------- */

function positions() { try { return JSON.parse(store.get("positions") || "{}") || {}; } catch (err) { return {}; } }
function remember() {
  if (!now) return;
  const all = positions();
  const t = audio.currentTime;
  if (t < 3 || (now.ep.duration && t > now.ep.duration - 5)) delete all[now.ep.id];
  else all[now.ep.id] = Math.round(t);
  store.set("positions", JSON.stringify(all));
}
const positionOf = (e) => (now && now.ep.id === e.id ? (audio.readyState ? audio.currentTime : now.at) : positions()[e.id] || 0);
const rate = () => (RATES.includes(Number(store.get("rate"))) ? Number(store.get("rate")) : 1);

function load(e, at) {
  if (now && now.ep.id !== e.id) remember();
  const turns = timeline(e);
  now = { ep: e, turns, chapters: chaptersOf(turns), at: at || 0 };
  audio.src = "/api/episodes/" + e.id + "/audio?v=" + (e.audio_version || 0);
  audio.playbackRate = audio.defaultPlaybackRate = rate();
  audio.addEventListener("loadedmetadata", () => {
    if (now && now.ep.id === e.id && now.at) audio.currentTime = now.at;
  }, { once: true });
  if ("mediaSession" in navigator && window.MediaMetadata) {
    navigator.mediaSession.metadata = new MediaMetadata({
      title: e.title, artist: "Readcast", artwork: [{ src: coverOf(e), sizes: "1400x1400", type: "image/png" }],
    });
  }
  drawBar();
}

function seek(e, t) {
  if (!now || now.ep.id !== e.id) load(e, t);
  t = Math.min(Math.max(0, t), (e.duration || 1e9) - 0.5);
  now.at = t;
  if (audio.readyState) audio.currentTime = t;
  paint();
}
const begin = () => audio.play().catch((err) => { if (err.name !== "AbortError") toast("The recording would not play."); });
function playAt(e, t) { seek(e, t); begin(); }
function toggle(e) {
  if (!now || now.ep.id !== e.id) playAt(e, positionOf(e));
  else if (audio.paused) begin();
  else audio.pause();
}

function rateButton() {
  return h("button", {
    class: "quiet rate num", type: "button", "aria-label": "Playback speed", title: "Playback speed",
    onclick: () => {
      store.set("rate", String(RATES[(RATES.indexOf(rate()) + 1) % RATES.length]));
      audio.playbackRate = audio.defaultPlaybackRate = rate();
      document.querySelectorAll(".rate").forEach((b) => { b.textContent = rate() + "×"; });
    },
  }, rate() + "×");
}

function playButton(e, cls) {
  const button = h("button", { class: "play " + (cls || ""), type: "button", onclick: async () => {
    try { toggle(e.recorded || (now && now.ep.id === e.id) ? (now && now.ep.id === e.id ? now.ep : e) : await api("/api/episodes/" + e.id)); } catch (err) { fail(err); }
  } });
  button.dataset.play = e.id;
  button.dataset.title = e.title;
  faceOf(button);
  return button;
}
function faceOf(button) {
  const playing = now && now.ep.id === button.dataset.play && !audio.paused;
  if (button.dataset.face === String(playing)) return;
  button.dataset.face = String(playing);
  button.innerHTML = playing ? ICON.pause : ICON.play;
  button.setAttribute("aria-label", (playing ? "Pause " : "Play ") + button.dataset.title);
}

function drawBar() {
  const bar = $("bar");
  bar.replaceChildren();
  if (now) {
    const e = now.ep;
    bar.append(h("div", { class: "in" },
      playButton(e),
      h("div", { class: "name" }, h("a", { href: urlOf(e.id, "listen"), onclick: link }, e.title), h("span", { class: "chapter" })),
      scrubber(e, now.turns, "seek"),
      h("div", { class: "end" },
        h("span", { class: "clock num small soft" }),
        h("button", { class: "quiet skip", type: "button", "aria-label": "Back 15 seconds", onclick: () => seek(e, audio.currentTime - 15) }, "−15"),
        h("button", { class: "quiet skip", type: "button", "aria-label": "Forward 15 seconds", onclick: () => seek(e, audio.currentTime + 15) }, "+15"),
        rateButton())));
  }
  showBar();
}

/* The bar steps aside while the big player for the same episode is on screen. */
let heroSeen = false;
let heroWatch = null;
function showBar() {
  const same = now && ep && ep.id === now.ep.id && tab === "listen" && heroSeen;
  $("bar").hidden = !now || same;
  document.body.classList.toggle("has-bar", !$("bar").hidden);
  if (!$("bar").hidden) paint();
}

function paint() {
  document.querySelectorAll("[data-play]").forEach(faceOf);
  if (!now) return;
  const t = positionOf(now.ep);
  document.querySelectorAll(".strip.seek").forEach((el) => { if (!el.dragging && (el.closest("#bar") || (ep && ep.id === now.ep.id))) el.paint(t); });
  const chapter = now.chapters.findLast((c) => t >= c.start - 0.05) || now.chapters[0];
  const label = document.querySelector("#bar .chapter");
  if (label && chapter) label.textContent = chapter.title;
  const total = now.ep.duration || audio.duration || 0;
  document.querySelectorAll(".clock").forEach((el) => {
    if (el.closest("#bar") || (ep && ep.id === now.ep.id)) el.textContent = time(t) + " / " + time(total);
  });
  if (!ep || ep.id !== now.ep.id || tab !== "listen") return;
  document.querySelectorAll("[data-chapter]").forEach((b) => b.classList.toggle("on", !!chapter && Number(b.dataset.chapter) === chapter.section));
  readAlong(false);
}

/* ---------- reading along ---------- */

/* The transcript on screen: every word with its time, and the marker that sits behind the one being said. */
let reader = null;
let touchedAt = 0;        // when the reader last scrolled by hand
let frame = 0;
const seen = { t: 0, at: 0 };

/* Some browsers move currentTime only a few times a second. Fill in between so the marker stays with the voice. */
function voiceTime() {
  const t = audio.currentTime;
  const at = performance.now();
  if (t !== seen.t) { seen.t = t; seen.at = at; }
  return audio.paused || audio.seeking || audio.readyState < 3 ? t : t + Math.min(0.25, (at - seen.at) / 1000) * audio.playbackRate;
}

function wordAt(words, t) {
  let low = 0;
  let high = words.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (words[mid].start <= t) low = mid + 1; else high = mid;
  }
  return low - 1;
}

/* How the place is marked. Words need exact times; without them every choice falls back to the sentence. */
const MARKS = [["both", "Sentence and word"], ["sentence", "Sentence only"], ["word", "Word only"]];
const markChoice = () => (MARKS.some(([id]) => id === store.get("mark")) ? store.get("mark") : "both");
function setMarks(r) { r.root.dataset.mark = r.exact ? markChoice() : "sentence"; }
function markPicker() {
  return h("label", { class: "marking" }, "Highlight", h("select", { onchange: (event) => {
    store.set("mark", event.target.value);
    if (reader) { setMarks(reader); readAlong(true); }
  } }, MARKS.map(([id, label]) => h("option", { value: id, selected: id === markChoice() }, label))));
}

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const floorOf = () => innerHeight - ($("bar").hidden ? 0 : $("bar").offsetHeight);

function bringUp(el) {
  scrollTo({ top: scrollY + el.getBoundingClientRect().top - floorOf() * 0.3, behavior: calm.matches ? "auto" : "smooth" });
}

function readAlong(force) {
  const r = reader;
  if (!r || !now || !ep || ep.id !== now.ep.id || tab !== "listen") return;
  const playing = !audio.paused;
  r.root.classList.toggle("live", playing);
  const t = audio.readyState ? voiceTime() : now.at;
  // A touch early: the eye should arrive with the voice, not after it.
  const index = t > 0 || playing ? wordAt(r.words, t + 0.05) : -1;
  if (index === r.index && !force) return;
  if (playing && !force && index === r.index - 1 && r.words[r.index].start - t < 0.3) return;
  const last = r.words[r.index];
  const word = r.words[index];
  r.index = index;
  if (last && (!word || last.sentence !== word.sentence)) last.sentence.classList.remove("now");
  r.mark.hidden = !word;
  if (!word) return;
  word.sentence.classList.add("now");
  const { offsetLeft: x, offsetTop: y, offsetWidth: w, offsetHeight: height } = word.el;
  const newLine = y !== r.y;
  // Along a line it glides. To another line it appears, since crossing the text would pull the eye away.
  r.mark.style.transition = newLine || force ? "none" : "";
  r.mark.style.transform = "translate(" + (x - 4) + "px," + y + "px)";
  r.mark.style.width = w + 8 + "px";
  r.mark.style.height = height + "px";
  r.mark.classList.toggle("g", word.guest);
  r.y = y;
  if (newLine || force) keepUp(word.el);
}

/* Stay a comfortable distance ahead, in few large moves, and never fight someone who is scrolling. */
function keepUp(el) {
  const box = el.getBoundingClientRect();
  const floor = floorOf();
  const visible = box.top > 0 && box.bottom < floor;
  if (!follow && visible && performance.now() - touchedAt > 2500) follow = true;
  if (follow && !audio.paused && (box.top < floor * 0.08 || box.bottom > floor * 0.62)) bringUp(el);
  offerReturn(visible || follow);
}
function offerReturn(near) { if (view.backTo) view.backTo.hidden = near || heroSeen || audio.paused; }

function tick() {
  readAlong(false);
  frame = audio.paused ? 0 : requestAnimationFrame(tick);
}
audio.addEventListener("play", () => { if (!frame) frame = requestAnimationFrame(tick); });
audio.addEventListener("seeked", () => readAlong(true));
window.addEventListener("resize", () => readAlong(true));
if (document.fonts) document.fonts.addEventListener("loadingdone", () => readAlong(true));
window.addEventListener("scroll", () => {
  const word = reader && reader.words[reader.index];
  if (!word || follow || tab !== "listen") return;
  const box = word.el.getBoundingClientRect();
  offerReturn(box.bottom > 0 && box.top < floorOf());
}, { passive: true });

/* Exact times come from the voice model. Until they arrive, or if there are none, only the sentence is marked. */
async function timeWords(r, id) {
  try {
    const { turns } = await api("/api/episodes/" + id + "/words");
    const fits = turns.length === r.turns.length && turns.every((turn, i) => turn.words.length === r.turns[i].length);
    if (!fits || !turns.length) return;
    turns.forEach((turn, i) => turn.words.forEach(([start, end], j) => Object.assign(r.turns[i][j], { start, end })));
    r.exact = true;
    setMarks(r);
    if (r === reader) readAlong(true);
  } catch (err) { /* the sentence marker carries on */ }
}

for (const name of ["timeupdate", "play", "pause", "loadedmetadata", "seeked"]) audio.addEventListener(name, paint);
audio.addEventListener("pause", remember);
audio.addEventListener("ended", remember);
setInterval(() => { if (!audio.paused) remember(); }, 5000);
for (const name of ["wheel", "touchmove"]) window.addEventListener(name, () => { follow = false; touchedAt = performance.now(); }, { passive: true });
if ("mediaSession" in navigator) {
  const on = (name, run) => { try { navigator.mediaSession.setActionHandler(name, run); } catch (err) { /* unsupported */ } };
  on("play", begin);
  on("pause", () => audio.pause());
  on("seekbackward", () => now && seek(now.ep, audio.currentTime - 15));
  on("seekforward", () => now && seek(now.ep, audio.currentTime + 15));
}

/* ---------- moving around ---------- */

const urlOf = (id, t) => "/?episode=" + id + (t ? "&tab=" + t : "");
function link(event) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
  event.preventDefault();
  go(event.currentTarget.getAttribute("href"));
}
async function go(url) {
  if (!await flush()) return;
  history.pushState({}, "", url);
  route();
}

async function route() {
  const mine = ++visit;
  $("toast").hidden = true;
  clearTimeout(pollTimer);
  const query = new URLSearchParams(location.search);
  const id = query.get("episode");
  if (!id) {
    ep = null; draft = null; form = null; dirty = false;
    document.title = "Readcast";
    try { rows = (await api("/api/episodes")).episodes; } catch (err) { if (mine === visit) broken(err); return; }
    if (mine !== visit) return;
    drawShelf();
    scrollTo(0, 0);
    return poll();
  }
  let data;
  try { data = await api("/api/episodes/" + id); } catch (err) { if (mine === visit) broken(err); return; }
  if (mine !== visit) return;
  adopt(data, query.get("tab"));
  scrollTo(0, 0);
}

function broken(err) {
  ep = null;
  view.replaceChildren(h("div", { class: "loading" }, h("p", {}, err.message), h("p", {}, h("a", { href: "/", onclick: link }, "Back to your episodes"))));
  showBar();
}

const stageOf = (e) => (e.audio ? "listen" : e.script ? "script" : "sources");

function adopt(data, wanted) {
  ep = data;
  dirty = false;
  draft = data.script ? structuredClone(data.script) : null;
  form = formFor(data);
  clock = null;
  heardVersion = data.status === "rendering" ? 0 : data.audio_version;
  const open = { sources: true, script: !!data.script, listen: data.audio };
  tab = open[wanted] ? wanted : stageOf(data);
  drawEpisode();
  poll();
}

function pickTab(name) {
  if (name === tab) return;
  flush().then((ok) => {
    if (!ok) return;
    tab = name;
    $("toast").hidden = true;
    history.replaceState({}, "", urlOf(ep.id, tab));
    drawEpisode();
    scrollTo(0, 0);
  });
}

function poll() {
  clearTimeout(pollTimer);
  const mine = visit;
  const active = ep ? busy(ep) : rows.some(busy);
  if (!active) return;
  pollTimer = setTimeout(async () => {
    try {
      if (ep) {
        const data = await api("/api/episodes/" + ep.id);
        if (mine === visit) advance(data);
      } else {
        const fresh = (await api("/api/episodes")).episodes;
        if (mine !== visit) return;
        rows = fresh;
        drawRows();
      }
    } catch (err) { /* the next tick tries again */ }
    if (mine === visit) poll();
  }, 1200);
}

/* A job moved on. Redraw everything only when the stage changed, so nothing flickers. */
function advance(data) {
  const before = ep;
  ep = data;
  if (before.status === data.status) { drawBanner(); return; }
  draft = data.script ? structuredClone(data.script) : null;
  if (!busy(data)) clock = null;
  if (before.status === "rendering" && data.status === "done" && heardVersion !== data.audio_version) {
    if (now && now.ep.id === data.id) { audio.pause(); now = null; audio.removeAttribute("src"); drawBar(); }
    const all = positions(); delete all[data.id]; store.set("positions", JSON.stringify(all));
    tab = "listen";
    toast("Recorded, " + minutesText(data.duration) + ".");
  } else if (before.status === "scripting" && !data.error && JSON.stringify(before.script) !== JSON.stringify(data.script)) {
    tab = "script";
  }
  history.replaceState({}, "", urlOf(data.id, tab));
  drawEpisode();
}

/* ---------- adding sources ---------- */

const asLink = (text) => { const t = text.trim(); return /^https?:\/\/\S+$/i.test(t) ? t : /^(www\.)?[\w-]+(\.[\w-]+)+\/?\S*$/i.test(t) && !/\s/.test(t) ? "https://" + t : ""; };

let adding = false;
async function addAll(jobs, into) {
  if (adding || !jobs.length) return;
  if (into && busy(into)) { toast("Wait for this episode to finish, or stop it first."); return; }
  adding = true;
  const mine = visit;
  const wasTab = tab;
  document.querySelectorAll(".composer").forEach((c) => c.hold(true, jobs));
  let target = into;
  let trouble = null;
  let added = 0;
  for (const job of jobs) {
    try {
      const base = target ? "/api/episodes/" + target.id + "/sources" : "/api/episodes";
      if (job.file) {
        const pdf = /\.pdf$/i.test(job.file.name) || job.file.type === "application/pdf";
        target = await api(base + "?name=" + encodeURIComponent(job.file.name || "upload"), "POST", job.file, pdf ? "application/pdf" : "application/octet-stream");
      } else if (job.url) {
        target = await api(target ? base : "/api/episodes/link", "POST", { url: job.url });
      } else {
        const first = job.text.trim().split("\n")[0].replace(/^#+\s*/, "").slice(0, 80);
        target = await api(base, "POST", { text: job.text, title: first || "Pasted text" });
      }
      added += 1;
    } catch (err) { trouble = err; }
  }
  adding = false;
  document.querySelectorAll(".composer").forEach((c) => c.hold(false, jobs, !trouble));
  if (trouble) fail(trouble);
  if (!added) return;
  if (mine !== visit) { if (!trouble) toast("Added to " + target.title + "."); return; }
  if (!into) {
    await go(urlOf(target.id, target.script ? "script" : "sources"));
    if (target.script) toast(target.message, "Write a new one instead", () => pickTab("sources"));
    return;
  }
  ep = target;
  if (wasTab === tab && tab === "sources") drawEpisode();
  else pickTab("sources");
  const ready = target.sources.slice(-added).find((s) => s.is_script);
  if (ready) toast("“" + ready.title + "” is already a script.", "Use it as the script", () => useScript(ready));
  else if (!trouble) toast(count(added, "source") + " added.");
}

function composer(into) {
  const area = h("textarea", {
    rows: 2, "aria-label": into ? "Add another source" : "Link or text to turn into an episode",
    placeholder: into ? "Paste another link or more text" : "Paste a link or some text, or drop a file anywhere",
  });
  grow(area);
  const submit = h("button", { class: "btn main", type: "submit" }, "Add");
  const pick = h("button", { class: "btn", type: "button", onclick: () => $("file").click() }, "Choose files");
  const says = h("span", { class: "small soft", role: "status" });
  const box = h("form", { class: "composer" + (into ? " small-one" : ""), onsubmit: (event) => {
    event.preventDefault();
    const text = area.value.trim();
    if (!text) { area.focus(); return; }
    const url = asLink(text);
    addAll([url ? { url } : { text }], into ? ep : null);
  } }, area, h("div", { class: "foot" }, pick, says, submit));
  area.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey || asLink(area.value))) { event.preventDefault(); box.requestSubmit(); }
  });
  box.hold = (on, jobs, clear) => {
    area.readOnly = submit.disabled = pick.disabled = on;
    const job = jobs[0];
    says.textContent = !on ? "" : jobs.length > 1 ? "Reading " + jobs.length + " files…" : job.file ? "Reading " + job.file.name + "…"
      : /youtu/.test(job.url || "") ? "Getting the captions. Without captions this takes a few minutes." : job.url ? "Reading the page…" : "Reading the text…";
    if (!on && clear && !job.file) area.value = "";
  };
  return box;
}

$("file").addEventListener("change", (event) => {
  const files = [...event.target.files];
  event.target.value = "";
  addAll(files.map((file) => ({ file })), ep);
});
let dragDepth = 0;
const hasFiles = (event) => event.dataTransfer && [...event.dataTransfer.types].includes("Files");
window.addEventListener("dragenter", (event) => {
  if (!hasFiles(event)) return;
  dragDepth += 1;
  $("dropzone").firstElementChild.textContent = ep ? "Drop to add to this episode" : "Drop to start a new episode";
  $("dropzone").hidden = false;
});
window.addEventListener("dragleave", (event) => { if (hasFiles(event) && --dragDepth <= 0) { dragDepth = 0; $("dropzone").hidden = true; } });
window.addEventListener("dragover", (event) => { if (hasFiles(event)) event.preventDefault(); });
window.addEventListener("drop", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  dragDepth = 0;
  $("dropzone").hidden = true;
  addAll([...event.dataTransfer.files].map((file) => ({ file })), ep);
});

/* ---------- shelf ---------- */

function drawShelf() {
  reader = null;
  heroSeen = false;
  if (heroWatch) heroWatch.disconnect();
  view.replaceChildren(
    h("section", { class: "make" },
      h("h1", {}, "What do you want to listen to?"),
      composer(null),
      h("p", { class: "small soft" }, "Web pages, YouTube videos, PDFs, Word documents, EPUBs and text files. A finished podcast script is recognised and kept word for word.")),
    h("section", {}, h("div", { class: "shelf-head" }, h("h2", {}, "Episodes")), h("div", { id: "rows" })));
  drawRows();
  showBar();
}

function drawRows() {
  const root = $("rows");
  if (!root) return;
  if (!rows.length) { root.replaceChildren(h("p", { class: "soft" }, "Nothing here yet. Add something above and it becomes your first episode.")); return; }
  root.replaceChildren(...rows.map((row) => {
    const at = positions()[row.id] || 0;
    let state = null;
    if (row.status === "scripting") state = h("span", { class: "state" }, "Writing the script");
    else if (row.status === "rendering") state = h("span", { class: "state" }, "Recording" + (row.progress && row.progress.total ? ", " + Math.round(100 * row.progress.done / row.progress.total) + "%" : ""));
    else if (row.status === "error") state = h("span", { class: "state bad" }, "Stopped with a problem");
    else if (!row.audio) state = h("span", { class: "state" }, row.shape.length ? "Script ready to record" : "Ready to write");
    const shape = shapeBlocks(row.shape);
    const line = shape.length ? strip(shape, shape[shape.length - 1].end) : null;
    if (line) line.fill(row.audio ? (at && row.duration ? at / row.duration : 1) : 0);
    return h("article", { class: "ep" },
      row.audio ? h("img", { src: coverOf(row), alt: "", loading: "lazy", width: 104, height: 104 })
        : h("div", { class: "noart", html: '<svg viewBox="0 0 28 20"><rect width="17" height="8" rx="1.5"/><rect x="11" y="12" width="17" height="8" rx="1.5"/></svg>' }),
      h("div", {},
        h("h3", {}, h("a", { href: urlOf(row.id), onclick: link }, row.title)),
        row.dek ? h("p", { class: "dek" }, row.dek) : null,
        h("p", { class: "when" }, h("span", {}, day(row.created)), state)),
      h("div", { class: "side" }, line,
        row.audio ? h("span", { class: "small soft num" }, at ? minutesText(Math.max(1, row.duration - at)) + " left" : minutesText(row.duration)) : null),
      row.audio ? playButton(row) : null);
  }));
}

/* ---------- episode frame ---------- */

function drawEpisode() {
  document.title = ep.title + " | Readcast";
  reader = null;
  view.backTo = null;
  heroSeen = false;
  if (heroWatch) heroWatch.disconnect();
  const tabs = [["sources", "Sources", true], ["script", "Script", !!ep.script], ["listen", "Listen", ep.audio]];
  const body = h("div", { id: "stage", role: "tabpanel", "aria-label": tab });
  view.replaceChildren(
    h("div", { class: "ep-top" },
      h("div", { class: "tabs", role: "tablist", onkeydown: (event) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        if (!step) return;
        event.stopPropagation();
        const open = tabs.filter((t) => t[2]).map((t) => t[0]);
        pickTab(open[(open.indexOf(tab) + step + open.length) % open.length]);
        setTimeout(() => { const on = view.querySelector('[role=tab][aria-selected="true"]'); if (on) on.focus(); }, 50);
      } }, tabs.map(([name, label, open]) => h("button", {
        type: "button", role: "tab", "aria-selected": String(name === tab), tabIndex: name === tab ? 0 : -1, disabled: !open,
        title: open ? null : name === "script" ? "Write the script first" : "Record the audio first", onclick: () => pickTab(name),
      }, label))),
      h("div", { class: "ep-tools" },
        h("button", { class: "quiet danger", type: "button", disabled: busy(ep), onclick: removeEpisode }, "Delete"))),
    h("div", { id: "banner" }), body);
  drawBanner();
  if (tab === "sources") drawSources(body);
  else if (tab === "script") drawScript(body);
  else drawListen(body);
  showBar();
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
  const p = ep.progress;
  let detail = ep.message || "";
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
    h("div", { role: "status" }, h("strong", {}, recording ? "Recording" : "Writing"), h("span", { class: "soft num" }, stopping ? "Stopping after this step." : detail)),
    h("button", { class: "btn", type: "button", disabled: stopping, onclick: async () => {
      try { ep = await api("/api/episodes/" + ep.id + "/cancel", "POST"); drawBanner(); } catch (err) { fail(err); }
    } }, "Stop"), meter));
}

async function removeEpisode() {
  if (!confirm("Delete “" + ep.title + "”? Its sources, script and recording go with it.")) return;
  try {
    await api("/api/episodes/" + ep.id, "DELETE");
    clearTimeout(saveTimer); saveTimer = null; dirty = false;
    if (now && now.ep.id === ep.id) { audio.pause(); audio.removeAttribute("src"); now = null; drawBar(); }
    history.pushState({}, "", "/");
    await route();
    toast("Episode deleted.");
  } catch (err) { fail(err); }
}

/* ---------- the form: format, length, voices ---------- */

function formFor(e) {
  const fresh = !e.script && !e.focus && e.status === "ready";
  const pick = (key, value, fallback) => (fresh && store.get(key)) || value || fallback;
  const model = pick("model", e.model, options.default_model);
  const voice = (id, fallback) => (options.voices.some((v) => v.id === id) ? id : fallback);
  return {
    job: fresh && store.get("job") !== "debate" ? store.get("job") || "deep" : e.job || "deep",
    minutes: Math.min(30, Math.max(2, Number(pick("minutes", e.minutes, 14)) || 14)),
    model: options.models.some((m) => m.id === model) ? model : options.default_model,
    focus: e.focus || "",
    host: voice(pick("host", e.host_voice), options.default_host),
    guest: voice(pick("guest", e.guest_voice), options.default_guest),
    speed: Number(pick("pace", e.speed, 1)) || 1,
    music: !!e.music,
    straight: store.get("straight") === "1",
  };
}
function keep() {
  for (const [key, field] of [["model", "model"], ["job", "job"], ["minutes", "minutes"], ["host", "host"], ["guest", "guest"], ["pace", "speed"]]) store.set(key, String(form[field]));
  store.set("straight", form.straight ? "1" : "0");
}
const voiceSettings = () => ({ host_voice: form.host, guest_voice: form.guest, speed: form.speed, music: form.music });

/* Mirrors cast_for() on the server: several sources in a deep dive make it a conversation. */
const planDuo = () => form.job === "debate" || form.job === "discussion" || (form.job === "deep" && ep.sources.filter((s) => s.included).length > 1);
const scriptDuo = () => !!draft && (ep.mode === "duo" || draft.turns.some((t) => t.speaker === "guest"));

let sample = null;
async function hear(id, button) {
  if (sample) { sample.pause(); sample = null; }
  audio.pause();
  button.classList.add("busy");
  button.disabled = true;
  try {
    const response = await fetch("/api/preview-voice", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice: id, speed: form.speed }) });
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || "Could not play that voice.");
    const url = URL.createObjectURL(await response.blob());
    sample = new Audio(url);
    sample.addEventListener("ended", () => URL.revokeObjectURL(url), { once: true });
    await sample.play();
  } catch (err) { fail(err); }
  button.classList.remove("busy");
  button.disabled = false;
}

const hearButton = (id, cls) => h("button", { class: "hear " + (cls || ""), type: "button", "aria-label": "Hear " + voiceOf(id).name, html: ICON.play, onclick: (event) => hear(id, event.currentTarget) });

function voicePicker(role, done) {
  const box = $("voices");
  const sets = [["Clearest", /^[AB]/], ["Good", /^C/], ["Rougher", /^[DF]/]];
  const choose = (id) => { form[role] = id; keep(); box.close(); done(); };
  box.replaceChildren(
    h("header", {}, h("h2", { id: "voices-title" }, role === "guest" ? "Second voice" : "Host voice"), h("button", { class: "quiet", type: "button", onclick: () => box.close() }, "Close")),
    h("div", { class: "set" }, sets.map(([label, grade]) => [h("h3", {}, label), h("ul", {}, options.voices.filter((v) => grade.test(v.grade)).map((v) =>
      h("li", { class: form[role] === v.id ? "on" : null }, hearButton(v.id, role === "guest" ? "g" : ""),
        h("span", {}, h("b", {}, v.name), h("span", { class: "small soft" }, v.region + " " + v.gender)),
        h("button", { class: "btn", type: "button", onclick: () => choose(v.id) }, "Choose"))))])));
  box.showModal();
}
$("voices").addEventListener("click", (event) => { if (event.target === $("voices")) $("voices").close(); });
$("voices").addEventListener("close", () => { if (sample) sample.pause(); });

function voiceFields(duo, redraw, names) {
  const one = (role, part) => {
    const voice = voiceOf(form[role]);
    const who = (names && names[role]) || part;
    return h("div", { class: "voice" }, hearButton(form[role], role === "guest" ? "g" : ""),
      h("span", {}, h("b", {}, voice.name), h("span", { class: "small soft" }, who + ", " + voice.region + " " + voice.gender)),
      h("button", { class: "quiet", type: "button", "aria-label": "Change the voice for " + who, onclick: () => voicePicker(role, redraw) }, "Change"));
  };
  return h("div", {}, h("p", { class: "lab" }, duo ? "Voices" : "Voice"), one("host", "Host"), duo ? one("guest", "Second host") : null);
}

function soundFields() {
  const out = h("output", {}, form.speed.toFixed(2).replace(/0$/, "") + "×");
  return [
    h("div", {}, h("label", { class: "ranged lab", htmlFor: "pace" }, "Speaking pace", out),
      h("input", { id: "pace", type: "range", min: 0.8, max: 1.3, step: 0.05, value: form.speed, oninput: (event) => {
        form.speed = Number(event.target.value); out.textContent = form.speed.toFixed(2).replace(/0$/, "") + "×"; keep();
      } })),
    h("label", { class: "check" }, h("input", { type: "checkbox", checked: form.music, onchange: (event) => {
      form.music = event.target.checked;
      api("/api/episodes/" + ep.id, "PUT", { music: form.music }).catch(fail);
    } }), h("span", {}, "Music cues", h("small", {}, "Marimba to open and close, a soft whoosh between sections."))),
  ];
}

/* ---------- sources ---------- */

const KINDS = { pdf: "PDF", page: "Web page", transcript: "Video captions", text: "Text" };

function drawSources(root) {
  const locked = busy(ep);
  const unavailable = ep.cards.length > 0 && !ep.debate_ready;
  const several = ep.sources.filter((s) => s.included).length > 1;
  const formats = [
    ["brief", "Brief", "One voice, only the essentials.", [["h", 3]]],
    ["deep", "Deep dive", several ? "Two hosts connect your sources." : "One host goes through it properly. Add a second source for two hosts.", several ? [["h", 5], ["g", 3], ["h", 4], ["g", 5], ["h", 3]] : [["h", 6], ["h", 4], ["h", 7]]],
    ["discussion", "Discussion", "Two people talk it through together. No sides, no arguing.", [["h", 4], ["g", 4], ["h", 1], ["g", 5], ["h", 4], ["g", 1]]],
    ["debate", "Debate", unavailable ? "These sources do not disagree on anything." : "Two hosts argue a disagreement in your sources.", [["h", 3], ["g", 3], ["h", 2], ["g", 2], ["h", 3], ["g", 3]]],
  ];
  const length = h("output", {}, form.minutes + " min");
  const voices = h("div", {});
  const putVoices = () => voices.replaceChildren(voiceFields(planDuo(), putVoices), h("details", { class: "more", style: "margin-top:16px" }, h("summary", {}, "Pace and music"), h("div", { class: "in" }, soundFields())));
  putVoices();
  const submit = h("button", { class: "btn main wide", type: "button", disabled: locked, onclick: write });
  const nameSubmit = () => { submit.textContent = (ep.script ? "Write a new script" : "Write the script") + (form.straight ? " and record it" : ""); };
  nameSubmit();

  root.append(h("div", { class: "plan" },
    h("div", {},
      h("h1", { class: "title-edit" }, ep.title),
      h("section", { class: "block" }, h("h2", {}, "Sources"),
        ep.sources.map((s) => h("label", { class: "src" + (s.included ? "" : " out") },
          h("input", { type: "checkbox", checked: s.included, disabled: locked, "aria-label": "Use " + s.title, onchange: (event) => includeSource(s, event.target) }),
          h("span", {}, h("strong", {}, s.title), h("small", {}, (KINDS[s.kind] || "Source") + ", " + count(s.word_count, "word") + (s.source && s.source !== s.title ? ", " + s.source : "")),
            s.warnings.map((w) => h("small", { class: "warn" }, w))),
          locked ? null : h("button", { class: "quiet", type: "button", title: "Use these exact words, without writing a new script", onclick: () => useScript(s) }, s.is_script ? "Use as the script" : "Read word for word"))),
        locked ? null : composer(ep)),
      ep.cards.length ? h("section", { class: "block" }, h("h2", {}, "Notes"),
        h("p", { class: "soft", style: "margin-bottom:22px" }, "The script can only say what is in these notes."),
        ep.cards.map((card) => h("div", { class: "claims" }, h("h3", {}, card.title || "Source"),
          h("ul", {}, (card.claims || []).map((c) => h("li", {}, c.text, c.status ? h("b", { class: /^confirm/i.test(c.status) ? "yes" : null }, named(c.status.toLowerCase())) : null))),
          card.does_not_say ? h("p", {}, h("b", {}, "Not covered: "), card.does_not_say) : null,
          card.disagreement ? h("p", {}, h("b", {}, "Disagreement: "), card.disagreement) : null))) : null),
    h("aside", { class: "panel" },
      h("fieldset", { class: "formats", disabled: locked }, h("legend", { class: "lab" }, "Format"), formats.map(([id, label, says, shape]) => {
        const blocks = shapeBlocks(shape);
        return h("label", {}, h("input", { type: "radio", name: "job", value: id, checked: form.job === id, disabled: id === "debate" && unavailable, onchange: () => { form.job = id; if (id === "brief" && form.minutes > 5) setLength(3); else if (id !== "brief" && form.minutes < 6) setLength(14); keep(); putVoices(); } }),
          strip(blocks, blocks[blocks.length - 1].end), h("span", {}, h("b", {}, label), h("small", {}, says)));
      })),
      h("div", {}, h("label", { class: "ranged lab", htmlFor: "minutes" }, "Length", length),
        h("input", { id: "minutes", type: "range", min: 2, max: 30, value: form.minutes, disabled: locked, oninput: (event) => setLength(Number(event.target.value)) })),
      h("div", {}, h("label", { class: "lab", htmlFor: "focus" }, "Focus ", h("span", { class: "soft", style: "font-weight:400" }, "(optional)")),
        h("textarea", { id: "focus", maxLength: 500, value: form.focus, disabled: locked, placeholder: "Who it is for, what to answer, what to skip",
          oninput: (event) => { form.focus = event.target.value; },
          onchange: () => api("/api/episodes/" + ep.id + "/sources", "PUT", { focus: form.focus }).catch(fail) })),
      voices,
      h("details", { class: "more" }, h("summary", {}, "Writing model"), h("div", { class: "in" },
        h("select", { "aria-label": "Writing model", onchange: (event) => { form.model = event.target.value; keep(); } }, options.models.map((m) => h("option", { value: m.id, selected: m.id === form.model }, m.label))))),
      h("div", { style: "display:grid;gap:14px" },
        h("label", { class: "check" }, h("input", { type: "checkbox", checked: form.straight, onchange: (event) => { form.straight = event.target.checked; keep(); nameSubmit(); } }),
          h("span", {}, "Record it straight away", h("small", {}, "Skip reading the script first."))),
        submit,
        ep.script ? h("p", { class: "small soft" }, "Your current script is kept under Earlier scripts.") : null))));

  function setLength(n) { form.minutes = n; length.textContent = n + " min"; $("minutes").value = n; keep(); }
}

/* Read a source as it stands: no notes, no model. */
async function useScript(source) {
  try {
    if (!await flush()) return;
    const had = !!ep.script;
    const data = await api("/api/episodes/" + ep.id + "/script/import", "POST", { source_id: source.id });
    adopt(data, "script");
    history.replaceState({}, "", urlOf(ep.id, tab));
    scrollTo(0, 0);
    toast(data.message + (had ? " The script it replaced is under Earlier scripts." : ""));
  } catch (err) { fail(err); }
}

async function includeSource(source, box) {
  try {
    ep = await api("/api/episodes/" + ep.id + "/sources", "PUT", { source_id: source.id, included: box.checked });
    const y = scrollY;
    drawEpisode();
    scrollTo(0, y);
  } catch (err) { box.checked = !box.checked; fail(err); }
}

async function write() {
  try {
    if (!await flush()) return;
    const data = await api("/api/episodes/" + ep.id + "/script", "POST", {
      model: form.model, job: form.job, minutes: form.minutes, focus: form.focus, record: form.straight ? voiceSettings() : undefined,
    });
    started(data);
  } catch (err) { fail(err); }
}

async function record() {
  try {
    if (!await flush()) return;
    started(await api("/api/episodes/" + ep.id + "/render", "POST", voiceSettings()));
  } catch (err) { fail(err); }
}

function started(data) {
  heardVersion = ep.audio_version;
  ep = data;
  clock = null;
  drawEpisode();
  scrollTo(0, 0);
  poll();
}

/* ---------- script ---------- */

function drawScript(root) {
  const locked = busy(ep);
  const duo = scriptDuo();
  const page = h("div", { class: "page" });
  const outline = h("nav", { class: "contents", "aria-label": "Sections" });
  const fit = h("div", { class: "fit" });
  const saved = h("p", { class: "saved", id: "saved", role: "status" });
  const voices = h("div", {});
  const putVoices = () => voices.replaceChildren(voiceFields(duo, () => { putVoices(); put(); }, draft.names));
  putVoices();
  const versions = h("div", { class: "in" });
  const title = h("textarea", { class: "title-edit", rows: 1, "aria-label": "Episode title", value: draft.title, readOnly: locked, oninput: () => { draft.title = title.value.replace(/\n/g, " "); touched(); } });
  const dek = h("textarea", { class: "dek-edit", rows: 1, "aria-label": "Description", placeholder: "Describe the episode in a sentence", value: draft.dek, readOnly: locked, oninput: () => { draft.dek = dek.value; touched(); } });
  const lines = h("div", {});
  page.append(title, dek, lines);
  grow(title); grow(dek);

  root.append(h("div", { class: "desk" }, outline, page,
    h("aside", { class: "panel" }, fit,
      voices,
      h("details", { class: "more" }, h("summary", {}, "Pace and music"), h("div", { class: "in" }, soundFields())),
      h("div", { style: "display:grid;gap:8px" },
        h("button", { class: "btn rec wide", type: "button", disabled: locked, onclick: record }, ep.audio ? "Record again" : "Record"),
        saved),
      h("details", { class: "more", ontoggle: (event) => { if (event.target.open) listVersions(versions); } }, h("summary", {}, "Earlier scripts"), versions),
      h("details", { class: "more" }, h("summary", {}, "Show notes"), h("div", { class: "in" },
        h("textarea", { "aria-label": "Show notes", rows: 8, value: draft.show_notes_md, readOnly: locked, oninput: (event) => { draft.show_notes_md = event.target.value; touched(); } }))))));

  const measure = () => {
    const n = draft.turns.reduce((sum, t) => sum + words(t.text), 0);
    const aim = ep.minutes || 14;
    const own = draft.imported;
    const floor = own ? 0 : ep.job === "brief" ? Math.max(60, aim * 30) : Math.max(200, aim * 50);
    fit.replaceChildren(h("b", { class: "num" }, "About " + minutesText(n / WPM / form.speed * 60)),
      h("span", { class: "small " + (n < floor ? "short" : "soft") }, count(n, "word") + (own ? ", your own script" : ", you asked for " + aim + " min") + (n < floor ? ". This is very short." : "")),
      ep.stale ? h("span", { class: "small" }, "Changed since the last recording.") : "");
  };

  const put = (focusOn, caret) => {
    lines.replaceChildren();
    outline.replaceChildren(h("h2", {}, "Sections"));
    const list = h("div", { class: "list" });
    outline.append(list);
    let last = null;
    draft.turns.forEach((turn, i) => {
      if (turn.section !== last) {
        last = turn.section;
        const from = i;
        const was = turn.section;
        const tag = h("span", {}, named(was));
        const head = h("div", { class: "sec-head" },
          h("input", { type: "text", "aria-label": "Section name", value: named(was), maxLength: 80, readOnly: locked, onchange: (event) => {
            const name = event.target.value.trim();
            if (!name || name === named(was)) { event.target.value = named(was); return; }
            for (let j = from; j < draft.turns.length && draft.turns[j].section === was; j += 1) draft.turns[j].section = name;
            touched(); put();
          } }),
          ep.cards.length ? h("button", { class: "quiet", type: "button", disabled: locked, onclick: () => rewrite(was) }, "Rewrite section") : null);
        lines.append(head);
        let seconds = 0;
        for (let j = from; j < draft.turns.length && draft.turns[j].section === was; j += 1) seconds += words(draft.turns[j].text) / WPM * 60;
        list.append(h("button", { type: "button", onclick: () => head.scrollIntoView({ behavior: "smooth", block: "start" }) }, tag, h("span", { class: "num" }, time(seconds))));
      }
      lines.append(lineOf(turn, i));
    });
    measure();
    if (focusOn !== undefined) {
      const area = lines.querySelectorAll(".line textarea")[focusOn];
      if (area) { area.focus({ preventScroll: false }); area.setSelectionRange(caret || 0, caret || 0); }
    }
  };

  const lineOf = (turn, i) => {
    const guest = turn.speaker === "guest";
    const len = h("span", { class: "len num" }, time(words(turn.text) / WPM * 60));
    const area = h("textarea", { rows: 1, value: turn.text, readOnly: locked, "aria-label": (guest ? "Second host" : "Host") + ", line " + (i + 1), placeholder: "What do they say?", oninput: () => {
      turn.text = area.value; len.textContent = time(words(turn.text) / WPM * 60); measure(); touched();
    } });
    grow(area);
    const tool = (label, says, run, cls) => h("button", { class: "quiet " + (cls || ""), type: "button", title: says, "aria-label": says, onmousedown: (event) => event.preventDefault(), onclick: run }, label);
    const turns = draft.turns;
    const change = (focusOn, caret) => { touched(); put(focusOn, caret); };
    const tools = locked ? null : h("span", { class: "tools" },
      duo ? tool("Switch", "Give this line to the other host", () => { turn.speaker = guest ? "host" : "guest"; change(i, area.selectionStart); }) : null,
      tool("Up", "Move this line up", () => {
        if (!i) return;
        if (turns[i - 1].section !== turn.section) { turn.section = turns[i - 1].section; change(i); } else { turns.splice(i - 1, 0, turns.splice(i, 1)[0]); change(i - 1); }
      }, "rare"),
      tool("Down", "Move this line down", () => {
        if (i + 1 >= turns.length) return;
        if (turns[i + 1].section !== turn.section) { turn.section = turns[i + 1].section; change(i); } else { turns.splice(i + 1, 0, turns.splice(i, 1)[0]); change(i + 1); }
      }, "rare"),
      tool("Split", "Split this line at the cursor", () => {
        const at = area.selectionStart;
        const rest = turn.text.slice(at).trim();
        if (!at || !rest) { toast("Put the cursor where the line should split."); return; }
        turn.text = turn.text.slice(0, at).trim();
        turns.splice(i + 1, 0, { ...turn, text: rest });
        change(i + 1);
      }),
      tool("Section", "Start a new section at this line", () => {
        const was = turn.section;
        let name = "New section";
        for (let n = 2; turns.some((t) => t.section === name); n += 1) name = "New section " + n;
        for (let j = i; j < turns.length && turns[j].section === was; j += 1) turns[j].section = name;
        change();
        const input = [...lines.querySelectorAll(".sec-head input")].find((el) => el.value === name);
        if (input) { input.focus(); input.select(); }
      }, "rare"),
      tool("Add", "Add a line below this one", () => { turns.splice(i + 1, 0, { speaker: duo && !guest ? "guest" : "host", section: turn.section, text: "" }); change(i + 1); }),
      tool("Delete", "Delete this line", () => {
        if (turns.length <= 2) { toast("A script needs at least two lines."); return; }
        const before = structuredClone(turns);
        const owner = ep.id;
        turns.splice(i, 1);
        change();
        toast("Line deleted.", "Undo", () => { if (ep && ep.id === owner && draft && tab === "script") { draft.turns = before; touched(); put(i); } });
      }, "danger"));
    return h("div", { class: "line" + (guest ? " g" : "") }, h("div", { class: "meta" }, h("span", { class: "who" }, nameOf(draft, guest, form.host, form.guest)), len, tools), area);
  };
  put();
}

function say(text, bad) { const el = $("saved"); if (el) { el.textContent = text; el.className = "saved" + (bad ? " bad" : ""); } }

function touched() {
  say("");
  dirty = true;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { saveTimer = null; saving = save(); }, 800);
}

/* A half-typed script is kept on the page, never sent: the server refuses empty lines. */
async function save() {
  if (!ep || !draft) return true;
  if (!draft.title.trim()) { say("Not saved: the episode needs a title.", true); return false; }
  if (draft.turns.some((t) => !t.text.trim())) { say("Not saved: one line is empty.", true); return false; }
  const id = ep.id;
  dirty = false;
  say("Saving…");
  try {
    const data = await api("/api/episodes/" + id + "/script", "PUT", draft);
    if (ep && ep.id === id) { ep = data; if (!saveTimer) say(ep.stale ? "Saved. Record again to hear the changes." : "Saved."); }
    return true;
  } catch (err) { dirty = true; say("Not saved: " + err.message, true); return false; }
}
async function flush() {
  if (saving) await saving;
  if (!dirty || !draft) return true;
  clearTimeout(saveTimer);
  saveTimer = null;
  saving = save();
  const ok = await saving;
  saving = null;
  if (!ok) toast(($("saved") && $("saved").textContent) || "The script was not saved.");
  return ok;
}
window.addEventListener("beforeunload", (event) => { if (dirty) event.preventDefault(); });

async function rewrite(section) {
  try {
    if (!await flush()) return;
    started(await api("/api/episodes/" + ep.id + "/script/section", "POST", { section }));
  } catch (err) { fail(err); }
}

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

/* ---------- listen ---------- */

function drawListen(root) {
  const e = ep;
  const script = e.recorded || e.script || { turns: [] };
  const turns = timeline(e);
  const total = e.duration || (turns.length ? turns[turns.length - 1].end : 0);
  const chapters = chaptersOf(turns);
  const duo = turns.some((t) => t.speaker === "guest");
  const jump = (t) => { follow = true; playAt(e, t); };
  const grand = scrubber(e, turns, "grand seek");

  const hero = h("div", {},
    h("div", { class: "hero" }, h("img", { src: coverOf(e), alt: "", width: 232, height: 232 }),
      h("div", { class: "text" }, h("h1", {}, e.title), script.dek ? h("p", { class: "dek" }, script.dek) : null,
        h("div", { class: "transport" }, playButton(e, "big"),
          h("span", { class: "clock num" }, time(positionOf(e)) + " / " + time(total)),
          h("button", { class: "quiet", type: "button", "aria-label": "Back 15 seconds", onclick: () => seek(e, positionOf(e) - 15) }, "−15 sec"),
          h("button", { class: "quiet", type: "button", "aria-label": "Forward 15 seconds", onclick: () => seek(e, positionOf(e) + 15) }, "+15 sec"),
          rateButton(),
          h("button", { class: "quiet", type: "button", onclick: () => {
            follow = true;
            if (!now || now.ep.id !== e.id || audio.paused) playAt(e, positionOf(e));
            readAlong(true);
            bringUp((read.words[read.index] || read.words[0]).el);
          } }, "Read along"),
          h("a", { class: "quiet", href: "/api/episodes/" + e.id + "/audio", download: e.title + ".mp3" }, "Download")))),
    h("div", { class: "hero-strip" }, grand,
      h("div", { class: "marks" }, chapters.map((c) => h("button", {
        type: "button", title: c.title, tabIndex: -1, "data-chapter": c.section, onclick: () => jump(c.start),
        style: "left:" + (100 * c.start / total) + "%;max-width:" + (100 * (c.end - c.start) / total) + "%",
      }, (c.end - c.start) / total > 0.05 ? c.title : "")))));

  const mark = h("div", { class: "mark-word", hidden: true, "aria-hidden": "true" });
  const text = h("article", { class: "words", onclick: (event) => {
    const el = event.target.closest(".w");
    if (el && !String(getSelection())) jump(el.word.start);
  } }, mark);
  const read = { root: text, mark, words: [], turns: [], index: -1, y: -1, exact: false };
  setMarks(read);
  let section = -1;
  for (const turn of turns) {
    if (turn.section !== section) { section = turn.section; text.append(h("h2", {}, named(turn.name))); }
    const guest = turn.speaker === "guest";
    const box = h("div", { class: "said" + (guest ? " g" : "") }, duo ? h("div", { class: "who" }, nameOf(script, guest, e.host_voice, e.guest_voice)) : null);
    // Must split exactly as spoken_tokens() does on the server, which times these words.
    const list = turn.text.replace(/\[[^\]]*\]/g, " ").trim().split(/\s+/).filter(Boolean);
    const size = list.reduce((n, word) => n + word.length, 0) || 1;
    const mine = [];
    let at = turn.start;
    let para = null;
    let sentence = null;
    let filled = 0;
    for (const word of list) {
      if (!sentence && (!para || filled > 420)) { para = h("p", {}); box.append(para); filled = 0; }
      if (!sentence) { sentence = h("span", { class: "s" }); para.append(sentence, " "); }
      const el = h("span", { class: "w" }, word);
      if (sentence.childNodes.length) sentence.append(" ");
      sentence.append(el);
      const length = (turn.end - turn.start) * word.length / size;
      el.word = { el, sentence, guest, start: at, end: at + length };
      mine.push(el.word);
      at += length;
      filled += word.length + 1;
      if (/[.!?]["'”’)]*$/.test(word)) sentence = null;
    }
    read.turns.push(mine);
    read.words.push(...mine);
    text.append(box);
  }
  const notes = String(script.show_notes_md || "").split("\n").map((l) => l.trim()).filter(Boolean);
  if (notes.length) text.append(h("section", { class: "notes-out" }, h("h2", {}, "Show notes"), h("ul", {}, notes.map((n) => h("li", {}, n.replace(/^[-*#]+\s*/, ""))))));

  const backTo = h("button", { class: "btn back-to", type: "button", hidden: true, onclick: () => {
    follow = true; backTo.hidden = true;
    if (read.words[read.index]) bringUp(read.words[read.index].el);
  } }, "Back to what is playing");
  reader = read;
  follow = false;
  view.backTo = backTo;

  root.append(
    ...(e.stale && !busy(e) ? [h("div", { class: "notice" }, h("span", {}, "The script has changed since this was recorded."), h("button", { class: "btn rec", type: "button", onclick: record }, "Record again"))] : []),
    hero,
    h("div", { class: "reading" },
      h("nav", { class: "contents", "aria-label": "Chapters" }, h("h2", {}, "Chapters"), h("div", { class: "list" }, chapters.map((c) =>
        h("button", { type: "button", "data-chapter": c.section, onclick: () => jump(c.start) }, h("span", {}, c.title), h("span", { class: "num" }, time(c.start)))))),
      h("div", {}, markPicker(), text)),
    backTo);

  heroSeen = true;
  heroWatch = new IntersectionObserver(([entry]) => {
    heroSeen = entry.isIntersecting;
    if (heroSeen) backTo.hidden = true;
    showBar();
  });
  heroWatch.observe(grand);
  paint();
  timeWords(read, e.id);
}

/* ---------- keys, theme, start ---------- */

window.addEventListener("keydown", (event) => {
  if (event.metaKey || event.ctrlKey || event.altKey || $("voices").open) return;
  if (event.target.closest("input, textarea, select, button, a, summary")) return;
  const e = now ? now.ep : ep && ep.audio ? ep : null;
  if (!e) return;
  if (event.key === " ") { event.preventDefault(); toggle(e); }
  else if (event.key === "ArrowLeft") { event.preventDefault(); seek(e, positionOf(e) - 15); }
  else if (event.key === "ArrowRight") { event.preventDefault(); seek(e, positionOf(e) + 15); }
});

function nameTheme() {
  const mode = document.documentElement.dataset.theme;
  $("theme").textContent = mode === "dark" ? "Dark" : mode === "light" ? "Light" : "Auto";
  $("theme").setAttribute("aria-label", "Colour theme: " + $("theme").textContent);
}
$("theme").addEventListener("click", () => {
  const next = { undefined: "dark", dark: "light", light: "auto" }[document.documentElement.dataset.theme];
  if (next === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = next;
  store.set("theme", next);
  nameTheme();
});
nameTheme();
$("home").addEventListener("click", link);
window.addEventListener("popstate", async () => { await flush(); route(); });

api("/api/options").then((data) => { options = data; return route(); }).catch(broken);
