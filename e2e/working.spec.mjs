// Starting and stopping work: the answer never lands on a screen the person has moved to (BUG-022).
// The model is never called: the server's answers to a start or a stop are held back and stubbed here.
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();

/** Answers one request late, with the episode as it is plus `change`. Returns a function that lets the answer go. */
async function held(page, path, method, id, change = {}) {
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  let answered;
  const done = new Promise((resolve) => { answered = resolve; });
  const now = await (await page.request.get(`/api/episodes/${id}`)).json();
  await page.route(`**/api/episodes/${id}${path}`, async (route) => {
    if (route.request().method() !== method) return route.fallback();
    await gate;
    await route.fulfill({ json: { ...now, ...change } });
    answered();
  });
  return async () => { release(); await done; await page.waitForTimeout(250); }; // wait-ok: proves the late answer draws nothing
}

const shelfIsWhole = async (page) => {
  await expect(page.locator("#rows")).toBeVisible();
  await expect(page.locator(".tabs")).toHaveCount(0);
  await expect(page.locator("#toast")).toBeHidden();
};

test("leaving while the answer is on its way keeps the shelf on screen", async ({ page }) => {
  await signIn(page);
  const id = files.server.seedTopics({ title: "Slow Start" });
  const working = { status: "scripting", message: "Reading each source." };
  for (const [path, method, change, press] of [
    ["/script", "POST", working, () => page.getByRole("button", { name: "Write the script" }).click()],
    ["/topics", "POST", { ...working, work: "topics" }, () => page.getByRole("button", { name: "Suggest again" }).click()],
    ["/sources", "PUT", {}, () => page.getByRole("checkbox", { name: "Use Memo" }).click()],
    ["/script/import", "POST", {}, () => page.getByRole("button", { name: "Read word for word" }).first().click()],
  ]) {
    await page.goto(`/?episode=${id}&tab=sources`);
    const answer = await held(page, path, method, id, change);
    await press();
    await page.locator("#home").click();
    await expect(page.locator("#rows")).toBeVisible();
    await answer();
    await shelfIsWhole(page);
    await page.unrouteAll();
  }
});

test("a late Stop, Restore or Rewrite answer does not replace the episode opened since", async ({ page }) => {
  await signIn(page);
  const id = files.server.seedRecorded({ title: "First One" });
  const other = files.server.seedEpisode("Second One");
  const script = (await (await page.request.get(`/api/episodes/${id}`)).json()).script;
  const headers = { Origin: new URL(page.url()).origin };
  await page.request.put(`/api/episodes/${id}/script`, { data: { ...script, dek: "Changed.", keep_mine: true }, headers });

  const elsewhere = async (answer) => {
    await page.evaluate((to) => go("/?episode=" + to + "&tab=script"), other);
    await expect(page.getByLabel("Episode title")).toHaveValue("Second One");
    await answer();
    await expect(page.getByLabel("Episode title")).toHaveValue("Second One");
    await expect(page).toHaveTitle("Second One | Readcast");
    await expect(page.locator("#toast")).toBeHidden();
  };

  await page.goto(`/?episode=${id}&tab=script`);
  await page.getByText("Earlier scripts").click();
  let answer = await held(page, "/scripts/1/restore", "POST", id);
  await page.getByRole("button", { name: "Restore" }).first().click();
  await elsewhere(answer);

  files.server.setStatus(id, "rendering");
  await page.goto(`/?episode=${id}&tab=script`);
  answer = await held(page, "/cancel", "POST", id, { message: "Stopping after the current step." });
  await page.getByRole("button", { name: "Stop" }).click();
  await elsewhere(answer);
});

test("a Stop that lands as the job ends unlocks the episode", async ({ page }) => {
  await signIn(page);
  const id = files.server.seedRecorded({ title: "Just Done" });
  files.server.setStatus(id, "rendering");
  await page.goto(`/?episode=${id}&tab=script`);
  await expect(page.getByLabel("Episode title")).not.toBeEditable();
  // The recording finishes while the Stop is on its way, so the answer is the finished episode.
  const answer = await held(page, "/cancel", "POST", id, { status: "done", message: "" });
  await page.getByRole("button", { name: "Stop" }).click();
  files.server.setStatus(id, "done");
  await answer();
  // As when any recording ends: the Listen tab opens on the new recording, and the script unlocks.
  await expect(page.getByRole("button", { name: "Stop" })).toHaveCount(0);
  await expect(page.getByRole("tab", { name: "Listen" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("button", { name: "Play Just Done" })).toBeVisible();
  await page.getByRole("tab", { name: "Script" }).click();
  await expect(page.getByLabel("Episode title")).toBeEditable();
});

test("a double click starts each kind of work once (BUG-023)", async ({ page }) => {
  await signIn(page);
  const id = files.server.seedTopics({ title: "Double Tap" });
  const headers = { Origin: new URL(page.url()).origin };
  const versions = async () => (await (await page.request.get(`/api/episodes/${id}/scripts`)).json()).versions.length;
  const twice = async (path, button, answer) => {
    let posts = 0;
    await page.route(`**/api/episodes/${id}${path}`, async (route) => {
      posts += 1;
      await new Promise((r) => setTimeout(r, 400)); // wait-ok: a slow start, as on a phone
      await (answer ? route.fulfill(answer) : route.continue());
    });
    await button.dblclick();
    await expect(page.locator("#toast")).toBeVisible();
    await page.waitForTimeout(300); // wait-ok: proves no second start is sent
    expect(posts).toBe(1);
    await page.unrouteAll();
  };
  await page.goto(`/?episode=${id}&tab=sources`);
  await twice("/topics", page.getByRole("button", { name: "Suggest again" }), { status: 409, json: { error: "stub" } });
  await page.goto(`/?episode=${id}&tab=sources`);
  await twice("/script/import", page.getByRole("button", { name: "Read word for word" }).first());
  await expect(page.getByLabel("Episode title")).toBeVisible();

  const { script } = await (await page.request.get(`/api/episodes/${id}`)).json();
  await page.request.put(`/api/episodes/${id}/script`, { data: { ...script, dek: "Changed.", keep_mine: true }, headers });
  const before = await versions();
  await page.goto(`/?episode=${id}&tab=script`);
  await page.getByText("Earlier scripts").click();
  await twice("/scripts/*/restore", page.getByRole("button", { name: "Restore" }).first());
  expect(await versions()).toBe(before + 1);
});

test("keyboard focus stays put while the page follows a job (BUG-025)", async ({ page }) => {
  const calm = files.server.seedEpisode("Calm One");
  const id = files.server.seedRecorded({ title: "Busy One" });
  files.server.setStatus(id, "rendering");
  await signIn(page);
  let polls = 0;
  await page.route(/\/api\/episodes(\/[0-9a-f]{32})?$/, async (route) => {
    const reply = await route.fetch();
    const data = await reply.json();
    polls += 1;
    const row = data.episodes ? data.episodes.find((r) => r.id === id) : data;
    row.progress = { done: Math.min(polls, 90), total: 100 };
    await route.fulfill({ response: reply, json: data });
  });
  const stays = async (link) => {
    await link.focus();
    const seen = polls;
    await expect.poll(() => polls, { timeout: 8000 }).toBeGreaterThan(seen + 2);
    await expect(link).toBeFocused();
  };
  await page.goto("/");
  const progress = page.locator(".ep", { hasText: "Busy One" }).locator(".state");
  const before = await progress.textContent();
  await stays(page.getByRole("link", { name: "Calm One" }));
  await stays(page.getByRole("link", { name: "Busy One" }));
  expect(await progress.textContent()).not.toBe(before);
  // A new episode and one that is gone still redraw the list in the right order.
  files.server.seedEpisode("Newest");
  await expect(page.locator(".ep h3 a").filter({ hasText: "Newest" })).toBeVisible();
  await page.request.delete(`/api/episodes/${calm}`, { headers: { Origin: new URL(page.url()).origin } });
  await expect(page.getByRole("link", { name: "Calm One" })).toHaveCount(0);
  const rows = (await (await page.request.get("/api/episodes")).json()).episodes.map((r) => r.title);
  await expect(page.locator(".ep h3 a")).toHaveText(rows);

  await page.goto(`/?episode=${id}&tab=listen`);
  const line = await page.locator("#banner .num").textContent();
  await stays(page.getByRole("button", { name: "Stop" }));
  expect(await page.locator("#banner .num").textContent()).not.toBe(line);
  files.server.setStatus(id, "done");
  await expect(page.locator("#banner .banner")).toHaveCount(0);
});

test("only the last voice sample asked for is heard, and none after the list closes (BUG-030)", async ({ page }) => {
  const id = files.server.seedTopics({ title: "Voices" });
  await page.addInitScript(() => {
    window.__samples = [];
    const Real = window.Audio;
    window.Audio = function (...a) { const el = new Real(...a); el.play = () => { el.on = true; return Promise.resolve(); }; el.pause = () => { el.on = false; }; window.__samples.push(el); return el; };
  });
  const playing = () => page.evaluate(() => window.__samples.filter((el) => el.on).length);
  let calls = 0;
  await page.route("**/api/preview-voice", async (route) => {
    calls += 1;
    await new Promise((r) => setTimeout(r, calls === 1 ? 700 : 200)); // wait-ok: the first answer comes last
    await route.fulfill({ contentType: "audio/wav", body: "RIFF" });
  });
  await signIn(page);
  await page.goto(`/?episode=${id}&tab=sources`);
  await page.getByRole("button", { name: /^Change the voice/ }).first().click();
  const hear = page.locator("#voices .hear");
  await hear.nth(0).click();
  await hear.nth(1).click();
  await page.waitForTimeout(1100); // wait-ok: proves the late first sample never plays
  expect(await playing()).toBe(1);
  expect(await page.evaluate(() => window.__samples.length)).toBe(1);
  await expect(hear.nth(0)).toBeEnabled();
  await hear.nth(2).click();
  await page.keyboard.press("Escape");
  await page.waitForTimeout(600); // wait-ok: proves no sample plays after the list closes
  expect(await playing()).toBe(0);
});
