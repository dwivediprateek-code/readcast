"use strict";
/* The listener's page for a share link: the Listen view without the app around it.
   It talks only to its own address (/s/<token>/...) and keeps the listener's place, speed and highlight in storage of its own. */

const BASE = document.querySelector('meta[name="share-base"]').content;
const PLACE = document.querySelector('meta[name="share-place"]').content;
const view = $("view");
const bar = $("bar");
const audio = h("audio", { id: "player", preload: "metadata" });
document.body.append(audio);
shareReport.watch(audio, BASE);

const mem = {
  key: (name) => "readcast-listen-" + (name === "place" ? PLACE : name),
  get(name) { try { return localStorage.getItem(this.key(name)); } catch (err) { return null; } },
  set(name, value) { try { localStorage.setItem(this.key(name), value); } catch (err) { /* private window */ } },
  remove(name) { try { localStorage.removeItem(this.key(name)); } catch (err) { /* private window */ } },
};

let data = null;          // the transcript as the server sent it
let total = 0;
let at = 0;               // where we are before the audio has loaded
let heroSeen = true;
let heroWatch = null;
let trouble = false;      // asking the server what went wrong, so one error asks once
const rate = () => (RATES.includes(Number(mem.get("rate"))) ? Number(mem.get("rate")) : 1);
const position = () => (audio.readyState ? audio.currentTime : at);
const along = reading(audio, {
  active: () => !!data,
  at: () => at,
  covered: () => (bar.hidden ? 0 : bar.offsetHeight),
  offer: (near) => { const back = $("back-to"); if (back) back.hidden = near || heroSeen || audio.paused; },
  marks: { get: () => mem.get("mark"), set: (value) => mem.set("mark", value) },
});

/* ---------- playing ---------- */

function seek(t) {
  at = Math.min(Math.max(0, t), (total || 1e9) - 0.5);
  if (audio.readyState) audio.currentTime = at;
  paint();
}
const begin = () => audio.play().catch((err) => { if (err.name !== "AbortError") recover(); });
const playAt = (t) => { seek(t); begin(); };
const toggle = () => (audio.paused ? begin() : audio.pause());

function remember() {
  const t = position();
  if (!data) return;
  if (t < 3 || (total && t > total - 5)) mem.remove("place");
  else mem.set("place", String(Math.round(t)));
}

function faceOf(button) {
  const playing = !audio.paused;
  if (button.dataset.face === String(playing)) return;
  button.dataset.face = String(playing);
  button.innerHTML = playing ? ICON.pause : ICON.play;
  button.setAttribute("aria-label", (playing ? "Pause " : "Play ") + data.title);
}
const playButton = (cls) => { const b = h("button", { class: "play " + (cls || ""), type: "button", "data-play": "1", onclick: toggle }); faceOf(b); return b; };

function rateButton() {
  const name = () => rate() + "× playback speed";   // the name has to hold the words on the button
  const button = h("button", { class: "quiet rate num", type: "button", "aria-label": name(), title: "Playback speed", onclick: () => {
    mem.set("rate", String(RATES[(RATES.indexOf(rate()) + 1) % RATES.length]));
    audio.playbackRate = audio.defaultPlaybackRate = rate();
    document.querySelectorAll(".rate").forEach((b) => { b.textContent = rate() + "×"; b.setAttribute("aria-label", name()); });
  } }, rate() + "×");
  return button;
}

function paint() {
  if (!data) return;
  document.querySelectorAll("[data-play]").forEach(faceOf);
  const t = position();
  document.querySelectorAll(".strip.seek").forEach((el) => { if (!el.dragging) el.paint(t); });
  document.querySelectorAll(".clock").forEach((el) => { el.textContent = time(t) + " / " + time(total); });
  const chapter = data.chapterList.findLast((c) => t >= c.start - 0.05) || data.chapterList[0];
  document.querySelectorAll("[data-chapter]").forEach((b) => b.classList.toggle("on", !!chapter && Number(b.dataset.chapter) === chapter.section));
  const label = document.querySelector("#bar .chapter");
  if (label && chapter) label.textContent = chapter.title;
  along.run(false);
}

/* ---------- what went wrong ---------- */

function message(text, retry) {
  document.querySelectorAll(".notice").forEach((el) => el.remove());
  const el = h("div", { class: "notice", role: "alert" }, h("span", {}, text), retry ? h("button", { class: "btn", type: "button", onclick: () => { el.remove(); retry(); } }, "Try again") : null);
  view.prepend(el);
}

function gone() {
  audio.pause();
  audio.removeAttribute("src");
  data = null;
  if (heroWatch) { heroWatch.disconnect(); heroWatch = null; }   // else removing the page makes it "scrolled away" and brings the bar back
  bar.hidden = true;
  document.body.classList.remove("has-bar");
  document.body.classList.add("gone");   // the same look as the page the server sends for a dead link
  document.title = "Link not working";
  view.replaceChildren(h("h1", {}, "Link not working"), h("p", {}, "This link doesn't work any more. Ask the person who sent it for a new one."));
}

/* An audio error: ask the server once. The link may have been stopped, or a new recording may have replaced this one. */
async function recover() {
  if (trouble || !data) return;
  trouble = true;
  try {
    const response = await fetch(BASE + "/transcript", { cache: "no-store" });
    if (response.status === 404) return gone();
    const fresh = await response.json();
    if (fresh.take !== data.take) show(fresh, position(), !audio.paused);
    else message("The recording would not play. Try again.", () => { audio.load(); });
  } catch (err) {
    message("The recording would not play. Try again.", () => { audio.load(); });
  } finally {
    trouble = false;
  }
}
audio.addEventListener("error", recover);

/* ---------- the page ---------- */

function show(next, resume, playing) {
  data = next;
  document.body.classList.remove("gone");
  document.title = data.title;
  const e = { audio: true, title: data.title, duration: data.duration, cues: data.cues, chapters: data.chapters, recorded: { turns: data.turns } };
  const turns = timeline(e);
  data.chapterList = chaptersOf(turns);
  total = data.duration || (turns.length ? turns[turns.length - 1].end : 0);
  at = Math.min(Math.max(0, resume || 0), Math.max(0, total - 0.5));
  const on = { at: position, seek, play: (t) => { if (!heroSeen) along.follow = true; playAt(t); }, cancel: paint };
  const jump = (t) => { along.follow = true; playAt(t); };
  const grand = scrubber(e, turns, "grand seek", on);

  const hero = h("div", {},
    h("div", { class: "hero" }, h("img", { src: BASE + "/cover", alt: "", width: 232, height: 232 }),
      h("div", { class: "text" }, h("h1", {}, data.title), data.dek ? h("p", { class: "dek" }, data.dek) : null,
        h("div", { class: "transport" }, playButton("big"),
          h("span", { class: "clock num" }),
          h("span", { class: "break", "aria-hidden": "true" }),
          h("button", { class: "quiet", type: "button", "aria-label": "−15 sec, back 15 seconds", onclick: () => seek(position() - 15) }, "−15 sec"),
          h("button", { class: "quiet", type: "button", "aria-label": "+15 sec, forward 15 seconds", onclick: () => seek(position() + 15) }, "+15 sec"),
          rateButton()))),
    h("div", { class: "hero-strip" }, grand,
      h("div", { class: "marks" }, data.chapterList.map((c) => h("button", {
        type: "button", title: c.title, tabIndex: -1, "data-chapter": c.section, onclick: () => jump(c.start),
        style: "left:" + (100 * c.start / total) + "%;max-width:" + (100 * (c.end - c.start) / total) + "%",
      }, (c.end - c.start) / total > 0.05 ? c.title : "")))));

  const read = along.build({ turns, jump, name: (guest) => data.names[guest ? "guest" : "host"] });
  const back = h("button", { class: "btn back-to", id: "back-to", type: "button", hidden: true, onclick: () => {
    along.follow = true; back.hidden = true;
    if (read.words[read.index]) along.bringUp(read.words[read.index].el);
  } }, "Back to what is playing");
  along.reader = read;
  along.follow = false;

  view.replaceChildren(hero,
    h("div", { class: "reading" },
      h("nav", { class: "contents", "aria-label": "Chapters" }, h("h2", {}, "Chapters"), h("div", { class: "list" }, data.chapterList.map((c) =>
        h("button", { type: "button", "data-chapter": c.section, onclick: () => jump(c.start) }, h("span", {}, c.title), h("span", { class: "num" }, time(c.start)))))),
      h("div", {}, along.picker(), read.root)),
    back,
    h("p", { class: "made" }, "Made with Readcast"));

  bar.replaceChildren(h("div", { class: "in" },
    playButton(),
    h("div", { class: "name" }, h("span", { class: "title" }, data.title), h("span", { class: "chapter" })),
    scrubber(e, turns, "seek", on),
    h("div", { class: "end" },
      h("span", { class: "clock num small soft" }),
      h("button", { class: "quiet skip", type: "button", "aria-label": "−15, back 15 seconds", onclick: () => seek(position() - 15) }, "−15"),
      h("button", { class: "quiet skip", type: "button", "aria-label": "+15, forward 15 seconds", onclick: () => seek(position() + 15) }, "+15"),
      rateButton())));

  if (heroWatch) heroWatch.disconnect();
  heroSeen = true;
  bar.hidden = true;
  heroWatch = new IntersectionObserver(([entry]) => {
    heroSeen = entry.isIntersecting;
    if (heroSeen) back.hidden = true;
    bar.hidden = heroSeen;
    document.body.classList.toggle("has-bar", !bar.hidden);
  });
  heroWatch.observe(grand);

  shareReport.take(data.take, total);   // before the audio changes: that clears what the last recording played
  audio.src = BASE + "/audio?take=" + encodeURIComponent(data.take);
  audio.playbackRate = audio.defaultPlaybackRate = rate();
  audio.addEventListener("loadedmetadata", () => { if (at) audio.currentTime = at; }, { once: true });
  if (data.words && data.words.turns && data.words.turns.length) along.fit(read, data.words.turns);
  paint();
  if (playing) begin();
}

for (const name of ["timeupdate", "play", "pause", "loadedmetadata", "seeked"]) audio.addEventListener(name, paint);
audio.addEventListener("pause", remember);
audio.addEventListener("ended", remember);
setInterval(() => { if (!audio.paused) remember(); }, 5000);

window.addEventListener("keydown", (event) => {
  if (!data || event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.target.closest("input, textarea, select, button, a, summary")) return;
  if (event.key === " ") { event.preventDefault(); toggle(); }
  else if (event.key === "ArrowLeft") { event.preventDefault(); seek(position() - 15); }
  else if (event.key === "ArrowRight") { event.preventDefault(); seek(position() + 15); }
});

async function start() {
  try {
    const response = await fetch(BASE + "/transcript", { cache: "no-store" });
    if (response.status === 404) return gone();
    if (!response.ok) throw new Error("not ok");
    show(await response.json(), Number(mem.get("place")) || 0, false);
  } catch (err) {
    view.replaceChildren();
    message("This page could not load. Try again.", start);
  }
}
start();
