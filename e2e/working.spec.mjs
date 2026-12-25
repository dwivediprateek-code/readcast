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
  return async () => { release(); await done; await page.waitForTimeout(250); };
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

test("a double click starts each kind of work once (BUG-023)", async ({ page }) => {
  await signIn(page);
  const id = files.server.seedTopics({ title: "Double Tap" });
  const headers = { Origin: new URL(page.url()).origin };
  const versions = async () => (await (await page.request.get(`/api/episodes/${id}/scripts`)).json()).versions.length;
  const twice = async (path, button, answer) => {
    let posts = 0;
    await page.route(`**/api/episodes/${id}${path}`, async (route) => {
      posts += 1;
      await new Promise((r) => setTimeout(r, 400)); // a slow start, as on a phone
      await (answer ? route.fulfill(answer) : route.continue());
    });
    await button.dblclick();
    await expect(page.locator("#toast")).toBeVisible();
    await page.waitForTimeout(300);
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
