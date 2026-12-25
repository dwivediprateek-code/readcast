"use strict";
/* Readcast shared helpers: loaded before app.js and account.js. */

const $ = (id) => document.getElementById(id);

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

/* The first n letters. slice() alone can cut an emoji in half, and half an emoji can't be put in an address or saved. */
const clip = (text, n) => [...text].slice(0, n).join("");

/* Browser storage on a shared device: what belongs to one person (playback positions, a held draft) is kept under that
   account's own key, so signing in as someone else shows none of it. The theme and the form's last choices stay shared. */
const ACCOUNT = document.querySelector('meta[name="readcast-account"]');
const ACCOUNT_KEY = (ACCOUNT && ACCOUNT.content) || "";
const IS_OWNER = Boolean(ACCOUNT) && ACCOUNT.dataset.role === "owner";
const OWN_KEYS = ["positions"];
const keyed = (key) => "readcast-" + (OWN_KEYS.includes(key) && ACCOUNT_KEY ? ACCOUNT_KEY + "-" : "") + key;
const store = {
  get(key) {
    try { return localStorage.getItem(keyed(key)) ?? (OWN_KEYS.includes(key) ? null : localStorage.getItem("readout-" + key)); } catch (err) { return null; }
  },
  set(key, value) { try { localStorage.setItem(keyed(key), value); } catch (err) { /* private window */ } },
  remove(key) { try { localStorage.removeItem(keyed(key)); } catch (err) { /* private window */ } },
};
/* The owner's positions from before accounts moved into the owner's own key, once. Nobody else ever reads the old keys. */
if (IS_OWNER && ACCOUNT_KEY) {
  try {
    const old = localStorage.getItem("readcast-positions") ?? localStorage.getItem("readout-positions");
    if (old !== null && localStorage.getItem(keyed("positions")) === null) localStorage.setItem(keyed("positions"), old);
    localStorage.removeItem("readcast-positions");
    localStorage.removeItem("readout-positions");
  } catch (err) { /* private window */ }
}

/* fetch, but a 401 means the session ended: account.js signs the page out and the caller gets a plain message. */
async function request(path, init) {
  let response;
  try {
    response = await fetch(path, init);
  } catch (err) {
    throw new Error("Readcast is not answering. Check that it is still running.");
  }
  if (response.status === 401) {
    if (typeof signedOut === "function") signedOut();
    throw new Error("You were signed out. Sign in again to keep working.");
  }
  if (response.status === 404 && typeof dropHeldFor === "function") dropHeldFor(path);
  return response;
}

async function api(path, method, body, type) {
  const init = { method: method || "GET" };
  if (body !== undefined) {
    init.body = type ? body : JSON.stringify(body);
    init.headers = { "Content-Type": type || "application/json" };
  }
  const response = await request(path, init);
  const data = await response.json().catch(() => null);
  if (!response.ok) throw Object.assign(new Error((data && data.error) || "That did not work (" + response.status + ")."), { status: response.status, conflict: !!(data && data.conflict) });
  if (data === null && response.status !== 204) throw new Error("Readcast sent an answer it couldn't read. Reload the page to try again.");   // not {}: that fails later, far from the cause
  return data;
}
