"use strict";
/* Listening reports for a share link (spec 006). It measures what is heard and tells the server, and knows nothing about how
   the page looks. A play starts with each recording (take) that is shown. Nothing is stored on this device and nothing is drawn:
   a report that fails is dropped, never retried, and never shown. */

const shareReport = (() => {
  const THRESHOLD = 10;          // seconds of playing before a visit counts as a play
  const EVERY = 30000;           // milliseconds between reports while playing
  const WINDOW = 6 * 3600000;    // milliseconds: the server stops counting a play this long after it began, so the page stops asking
  const MAX_STEP = 1.5;          // seconds one tick may add: a stalled or throttled page undercounts rather than overcounts

  let audio = null;
  let base = "";
  let takeId = "";
  let length = 0;
  let play = "";                 // this play's id: made here, kept in this variable only
  let began = 0;                // Date.now() when the threshold was met, as the server starts the play then
  let listened = 0;              // seconds of real time the audio was playing
  let last = 0;                  // performance.now() of the last tick while playing, else 0
  let reached = false;           // the play's threshold has been met
  let sent = { listened: -1, heard: -1 };
  let timer = null;

  function newId() {
    const bytes = new Uint8Array(16);
    if (!(window.crypto && crypto.getRandomValues)) return "";   // no way to make an id: report nothing
    crypto.getRandomValues(bytes);
    return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function heard() {
    let sum = 0;
    for (let i = 0; i < audio.played.length; i += 1) sum += audio.played.end(i) - audio.played.start(i);
    return Math.min(sum, length);
  }

  const playing = () => !audio.paused && !audio.seeking && !audio.ended && audio.readyState >= 3;
  const step = () => Math.min(Math.max(0, performance.now() - last) / 1000, MAX_STEP);

  function tick() {              // add the time since the last tick, if it was playing then and still is
    if (playing()) {
      if (last) listened += step();
      last = performance.now();
    } else settle();
  }
  function settle() {            // add the tail since the last tick, and stop the clock
    if (last) listened += step();
    last = 0;
  }

  function send() {
    if (!reached || !play || !takeId || !length || Date.now() - began > WINDOW) return;
    const body = { take: takeId, play, listened: Math.round(listened * 1000) / 1000, heard: Math.round(heard() * 1000) / 1000 };
    if (body.listened === sent.listened && body.heard === sent.heard) return;
    sent = { listened: body.listened, heard: body.heard };
    try {
      fetch(base + "/listen", { method: "POST", keepalive: true, credentials: "omit", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => {});
    } catch (err) { /* a report is never worth a message */ }
  }

  function halt() { if (timer) { clearInterval(timer); timer = null; } }
  function reach(short) {        // the play begins once its threshold is met, which may happen in a tail added on pause or close
    if (reached || !(listened >= THRESHOLD || short)) return;
    reached = true;
    began = Date.now();
  }
  function every() { tick(); reach(false); send(); }
  function leave() {             // hidden or closing: add what has played since the last tick, and report what is known
    if (last) { listened += step(); last = playing() ? performance.now() : 0; }
    reach(false);
    send();
  }

  return {
    /** Start listening to this audio element. Reports go to base + "/listen". */
    watch(element, address) {
      audio = element;
      base = address;
      audio.addEventListener("playing", () => { last = performance.now(); if (!timer) timer = setInterval(every, EVERY); });
      audio.addEventListener("timeupdate", () => { tick(); if (!reached) { reach(false); if (reached) send(); } });
      for (const name of ["waiting", "seeking"]) audio.addEventListener(name, settle);
      for (const name of ["pause", "ended"]) {
        audio.addEventListener(name, () => {
          settle();
          halt();
          reach(name === "ended" && length > 0 && length < THRESHOLD);   // a recording shorter than the threshold counts when it ends
          send();
        });
      }
      document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") leave(); });
      window.addEventListener("pagehide", leave);
    },
    /** A recording is about to be shown (call before its audio is set): the play of the one before it ends here, and a new play begins. */
    take(id, duration) {
      if (audio && play) { settle(); reach(false); send(); }
      halt();
      takeId = id;
      length = Number(duration) > 0 ? Number(duration) : 0;
      play = newId();
      began = 0;
      listened = 0;
      last = 0;
      reached = false;
      sent = { listened: -1, heard: -1 };
    },
  };
})();
