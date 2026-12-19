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

const store = {
  get(key) { try { return localStorage.getItem("readcast-" + key) ?? localStorage.getItem("readout-" + key); } catch (err) { return null; } },
  set(key, value) { try { localStorage.setItem("readcast-" + key, value); } catch (err) { /* private window */ } },
};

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
  return response;
}

async function api(path, method, body, type) {
  const init = { method: method || "GET" };
  if (body !== undefined) {
    init.body = type ? body : JSON.stringify(body);
    init.headers = { "Content-Type": type || "application/json" };
  }
  const response = await request(path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "That did not work (" + response.status + ").");
  return data;
}
