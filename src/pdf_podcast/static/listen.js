"use strict";
/* Readcast listening: the timeline, the strip, the scrubber and the read-along transcript.
   The app (app.js) and the listener page (share.js) both use it. It never touches storage, the network or any part of the
   page it was not handed: whatever depends on the caller (the position, the player bar, where a setting is kept) is passed in. */

const RATES = [1, 1.25, 1.5, 1.75, 2];
const WPM = 150;

const ICON = {
  play: '<svg viewBox="0 0 20 20"><path d="M5 2.5v15l12.5-7.5z"/></svg>',
  pause: '<svg viewBox="0 0 20 20"><path d="M4 3h4v14H4zM12 3h4v14h-4z"/></svg>',
};

function time(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const hours = Math.floor(s / 3600);
  const mins = Math.floor(s / 60) % 60;
  return (hours ? hours + ":" + String(mins).padStart(2, "0") : mins) + ":" + String(s % 60).padStart(2, "0");
}
const words = (text) => String(text || "").split(/\s+/).filter(Boolean).length;
const named = (text) => { const t = String(text || "Section"); return t === "body" ? "Main part" : t[0].toUpperCase() + t.slice(1); };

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

/* A strip you can drag or drive with the arrow keys. `on` says what the caller does: at() is the position now,
   seek(t) moves there, play(t) moves there and plays, cancel() redraws after an abandoned drag. */
function scrubber(e, turns, cls, on) {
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
  el.addEventListener("pointerup", (event) => { el.dragging = false; on.play(at(event)); });
  el.addEventListener("pointercancel", () => { el.dragging = false; on.cancel(); });
  el.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 }[event.key];
    if (!step) return;
    event.preventDefault();
    event.stopPropagation();
    on.seek(on.at() + step);
  });
  el.paint(on.at());
  return el;
}

/* ---------- reading along ---------- */

function wordAt(list, t) {
  let low = 0;
  let high = list.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (list[mid].start <= t) low = mid + 1; else high = mid;
  }
  return low - 1;
}

/* How the place is marked. Words need exact times; without them every choice falls back to the sentence. */
const MARKS = [["both", "Sentence and word"], ["sentence", "Sentence only"], ["word", "Word only"]];

/* The transcript on screen: every word with its time, and the marker that sits behind the one being said.
   host says what the page around it does: active() is whether the transcript is the thing being listened to,
   at() the position before the audio has loaded, covered() the height of anything fixed at the bottom,
   offer(near) shows or hides "Back to what is playing", and marks is {get, set} for the highlight mode. */
function reading(audio, host) {
  const along = { reader: null, follow: true };
  const seen = { t: 0, at: 0 };
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let touchedAt = 0;      // when the reader last scrolled by hand
  let frame = 0;
  const floorOf = () => innerHeight - host.covered();
  const choice = () => (MARKS.some(([id]) => id === host.marks.get()) ? host.marks.get() : "both");
  const setMarks = (r) => { r.root.dataset.mark = r.exact ? choice() : "sentence"; };

  /* Some browsers move currentTime only a few times a second. Fill in between so the marker stays with the voice. */
  function voiceTime() {
    const t = audio.currentTime;
    const at = performance.now();
    if (t !== seen.t) { seen.t = t; seen.at = at; }
    return audio.paused || audio.seeking || audio.readyState < 3 ? t : t + Math.min(0.25, (at - seen.at) / 1000) * audio.playbackRate;
  }

  function bringUp(el) {
    scrollTo({ top: scrollY + el.getBoundingClientRect().top - floorOf() * 0.3, behavior: calm.matches ? "auto" : "smooth" });
  }

  function run(force) {
    const r = along.reader;
    if (!r || !host.active()) return;
    const playing = !audio.paused;
    r.root.classList.toggle("live", playing);
    const t = audio.readyState ? voiceTime() : host.at();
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
    if (!along.follow && visible && performance.now() - touchedAt > 2500) along.follow = true;
    if (along.follow && !audio.paused && (box.top < floor * 0.08 || box.bottom > floor * 0.62)) bringUp(el);
    host.offer(visible || along.follow);
  }

  function tick() {
    run(false);
    frame = audio.paused ? 0 : requestAnimationFrame(tick);
  }
  audio.addEventListener("play", () => { if (!frame) frame = requestAnimationFrame(tick); });
  audio.addEventListener("seeked", () => run(true));
  window.addEventListener("resize", () => run(true));
  if (document.fonts) document.fonts.addEventListener("loadingdone", () => run(true));
  window.addEventListener("scroll", () => {
    const r = along.reader;
    const word = r && r.words[r.index];
    if (!word || along.follow || !host.active()) return;
    const box = word.el.getBoundingClientRect();
    host.offer(box.bottom > 0 && box.top < floorOf());
  }, { passive: true });
  for (const name of ["wheel", "touchmove"]) window.addEventListener(name, () => { along.follow = false; touchedAt = performance.now(); }, { passive: true });

  /* The highlight picker. */
  along.picker = () => h("label", { class: "marking" }, "Highlight", h("select", { onchange: (event) => {
    host.marks.set(event.target.value);
    if (along.reader) { setMarks(along.reader); run(true); }
  } }, MARKS.map(([id, label]) => h("option", { value: id, selected: id === choice() }, label))));

  /* The transcript: sections, speaker names (name(guest), only when two people speak) and a clickable, timed word each. */
  along.build = ({ turns, name, jump }) => {
    const duo = turns.some((t) => t.speaker === "guest");
    const mark = h("div", { class: "mark-word", hidden: true, "aria-hidden": "true" });
    const article = h("article", { class: "words", onclick: (event) => {
      const el = event.target.closest(".w");
      if (el && !String(getSelection())) jump(el.word.start);
    } }, mark);
    const read = { root: article, mark, words: [], turns: [], index: -1, y: -1, exact: false };
    setMarks(read);
    let section = -1;
    for (const turn of turns) {
      if (turn.section !== section) { section = turn.section; article.append(h("h2", {}, named(turn.name))); }
      const guest = turn.speaker === "guest";
      const box = h("div", { class: "said" + (guest ? " g" : "") }, duo ? h("div", { class: "who" }, name(guest)) : null);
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
      article.append(box);
    }
    return read;
  };

  /* Exact times, as the server measured them (one [start, end] list per turn). Until they fit, only the sentence is marked. */
  along.fit = (r, rows) => {
    if (!rows.length || rows.length !== r.turns.length || !rows.every((row, i) => row.words.length === r.turns[i].length)) return false;
    rows.forEach((row, i) => row.words.forEach(([start, end], j) => Object.assign(r.turns[i][j], { start, end })));
    r.exact = true;
    setMarks(r);
    if (r === along.reader) run(true);
    return true;
  };

  along.run = run;
  along.bringUp = bringUp;
  return along;
}
