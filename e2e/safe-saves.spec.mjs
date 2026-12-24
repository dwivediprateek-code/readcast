// Safe script saves across devices (007): the page sends one save at a time, each naming the version it started from.
// "Another device" is a second request or page on the same episode. The model is never called: job answers are faked.
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
const CLASH = "Not saved: this script was changed on another device.";
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test.beforeEach(async ({ page }, testInfo) => {
  if (testInfo.project.name === "phone") await page.setViewportSize({ width: 375, height: 667 });
});

const press = (locator, testInfo) => (testInfo.project.name === "phone" ? locator.tap() : locator.click());
const line = (page, n = 1) => page.locator(".line textarea").nth(n - 1);
const saved = (page) => page.locator("#saved");
const scriptUrl = (id) => `**/api/episodes/${id}/script`;
const origin = (page) => ({ Origin: new URL(page.url()).origin });
const view = async (page, id) => (await page.request.get(`/api/episodes/${id}`)).json();
const texts = async (page, id) => (await view(page, id)).script.turns.map((t) => t.text);

/** Another device saves: line `n` becomes `text`. */
async function elsewhere(page, id, n, text) {
  const { script } = await view(page, id);
  const turns = script.turns.map((t, i) => (i === n - 1 ? { ...t, text } : t));
  expect((await page.request.put(`/api/episodes/${id}/script`, { data: { ...script, turns }, headers: origin(page) })).ok()).toBe(true);
}

async function addSource(page, id, title, text) {
  expect((await page.request.post(`/api/episodes/${id}/sources`, { data: { title, text }, headers: origin(page) })).ok()).toBe(true);
}

async function open(page, title, tab = "script") {
  const id = files.server.seedEpisode(title);
  await signIn(page);
  await page.goto(`/?episode=${id}&tab=${tab}`);
  return id;
}

async function editAndSave(page, id, text) {
  await line(page).fill(text);
  await expect(saved(page)).toHaveText(/^Saved\./);
  expect((await texts(page, id))[0]).toBe(text);
}

const comeBack = (page) => page.evaluate(() => {
  Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
  document.dispatchEvent(new Event("visibilitychange"));
});

test("saves go out one at a time, each from the version the last one was given", async ({ page }) => {
  const id = await open(page, "One at a time");
  let version = (await view(page, id)).script_version;
  let going = 0;
  let most = 0;
  const sent = [];
  await page.route(scriptUrl(id), async (route) => {
    most = Math.max(most, (going += 1));
    const base = route.request().postDataJSON().base_version;
    sent.push({ base, expected: version });
    const response = await route.fetch();
    version = (await response.json()).script_version;
    await wait(1500);
    going -= 1;
    await route.fulfill({ response });
  });
  let text = "Typed";
  for (let i = 0; i < 4; i += 1) {
    text += ` word${i}`;
    await line(page).fill(text);
    await wait(900);   // past the autosave pause, while the save before it is still on its way
  }
  await expect(saved(page)).toHaveText(/^Saved\./, { timeout: 15_000 });
  expect(most).toBe(1);
  expect(sent.length).toBeGreaterThan(1);
  for (const { base, expected } of sent) expect(base).toBe(expected);
  expect((await texts(page, id))[0]).toBe(text);
});

test("an answer lost after the server saved is not a conflict, even with a busy answer in between", async ({ page }) => {
  const id = await open(page, "Lost answer");
  const bodies = [];
  await page.route(scriptUrl(id), async (route) => {
    bodies.push(route.request().postData());
    if (bodies.length === 1) {
      await route.fetch();   // the server saves it
      return route.abort();  // and the phone never hears
    }
    if (bodies.length === 2) return route.fulfill({ status: 409, json: { error: "This episode is working. Edit the script when it finishes." } });
    return route.fallback();
  });
  await line(page).fill("First, and lost.");
  await expect(saved(page)).toContainText("Not saved:");
  await line(page).fill("Second, during a job.");
  await expect(saved(page)).toContainText("This episode is working.");
  await line(page).fill("Third, and saved.");
  await expect(saved(page)).toHaveText(/^Saved\./);
  expect(bodies.length).toBe(4);
  expect(bodies[1]).toBe(bodies[0]);
  expect(bodies[2]).toBe(bodies[0]);
  expect((await texts(page, id))[0]).toBe("Third, and saved.");
});

test("nothing this page does on its own makes the next edit a conflict", async ({ page }, testInfo) => {
  test.setTimeout(60_000);
  const id = await open(page, "All by myself", "sources");
  await addSource(page, id, "Notes", "Prices rose in June. They may rise again.");
  await addSource(page, id, "Talk", "Ana: Prices rose in June.\n\nBen: They may rise again.\n\nAna: So plan for it.");
  // Rewrite section only shows when there are notes.
  await page.route(`**/api/episodes/${id}`, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), cards: [{ source_id: "s1", title: "Notes", claims: [] }] } });
  });
  await page.reload();
  const tab = (name) => press(page.getByRole("tab", { name }), testInfo);

  await tab("Script");
  await page.getByRole("textbox", { name: "Episode title" }).fill("A new title");
  await expect(saved(page)).toHaveText(/^Saved\./);
  await editAndSave(page, id, "After the title.");

  await press(page.locator("summary", { hasText: "Pace and music" }), testInfo);
  await press(page.getByRole("checkbox", { name: /Music cues/ }), testInfo);
  await editAndSave(page, id, "After the music.");

  await tab("Sources");
  await press(page.getByRole("checkbox", { name: "Use Notes" }), testInfo);
  await expect(page.getByRole("checkbox", { name: "Use Notes" })).not.toBeChecked();
  await tab("Script");
  await editAndSave(page, id, "After the tick.");

  await tab("Sources");
  await press(page.getByRole("button", { name: /^(Use as the script|Read word for word)$/ }).last(), testInfo);
  await expect(line(page)).toHaveValue(/Prices rose in June\./);
  await editAndSave(page, id, "After the import.");

  await press(page.locator("summary", { hasText: "Earlier scripts" }), testInfo);
  await press(page.getByRole("button", { name: "Restore" }).first(), testInfo);
  await expect(line(page)).toHaveValue("After the tick.");
  await editAndSave(page, id, "After the restore.");

  // A job that changes the script and ends while the page is open: the POST is faked, the change is real.
  const job = async (url, changed) => {
    await page.route(url, async (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      const before = await view(page, id);
      await elsewhere(page, id, 1, changed);
      await route.fulfill({ status: 202, json: { ...before, status: "scripting", message: "Writing.", cards: [{ source_id: "s1", title: "Notes", claims: [] }] } });
    });
  };
  await job(`**/api/episodes/${id}/script/section`, "Rewritten by the job.");
  await page.reload();   // the answers since have carried no notes, and the button needs them
  await press(page.getByRole("button", { name: "Rewrite section" }), testInfo);
  await expect(line(page)).toHaveValue("Rewritten by the job.");
  await editAndSave(page, id, "After the rewrite.");

  await job(scriptUrl(id), "Written anew.");
  await tab("Sources");
  await press(page.getByRole("button", { name: "Write a new script" }), testInfo);
  await expect(line(page)).toHaveValue("Written anew.", { timeout: 10_000 });
  await page.unroute(scriptUrl(id));
  await editAndSave(page, id, "After the new script.");
  await expect(page.getByText(CLASH)).toHaveCount(0);
});

test("a save queued behind a refused one sends nothing", async ({ page }) => {
  const id = await open(page, "Queued");
  let puts = 0;
  await page.route(scriptUrl(id), async (route) => {
    puts += 1;
    await wait(1500);
    await route.fallback();
  });
  await elsewhere(page, id, 2, "Theirs.");
  await line(page).fill("Mine.");
  await wait(900);
  await line(page).fill("Mine, and more.");
  await expect(saved(page)).toHaveText(CLASH);
  await wait(2000);
  expect(puts).toBe(1);
  await expect(line(page)).toHaveValue("Mine, and more.");
  expect(await texts(page, id)).toEqual(["One two three.", "Theirs."]);
});

for (const [name, changes] of [["is saved when the job changed nothing", false], ["shows the conflict when the job changed the script", true]]) {
  test(`text typed just as a job starts stays, and ${name}`, async ({ page }, testInfo) => {
    const id = files.server.seedEpisode("Typed late " + changes);
    await signIn(page);
    let running = false;
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    await page.route(`**/api/episodes/${id}`, async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      running = false;
      const response = await route.fetch();
      await route.fulfill({ response, json: { ...(await response.json()), cards: [{ source_id: "s1", title: "Notes", claims: [] }] } });
    });
    await page.route(`**/api/episodes/${id}/script/section`, async (route) => {
      const before = await view(page, id);
      await held;
      if (changes) await elsewhere(page, id, 2, "Rewritten by the job.");
      running = true;
      await route.fulfill({ status: 202, json: { ...before, status: "scripting", message: "Writing.", cards: [{ source_id: "s1", title: "Notes", claims: [] }] } });
    });
    await page.route(scriptUrl(id), (route) => (running ? route.fulfill({ status: 409, json: { error: "This episode is working. Edit the script when it finishes." } }) : route.fallback()));
    await page.goto(`/?episode=${id}&tab=script`);
    const asked = page.waitForRequest((r) => r.url().endsWith("/script/section"));
    await press(page.getByRole("button", { name: "Rewrite section" }), testInfo);
    await asked;
    await line(page).fill("Typed while it started.");
    release();
    if (changes) await expect(saved(page)).toHaveText(CLASH);
    else await expect(saved(page)).toHaveText(/^Saved\./);
    await expect(line(page)).toHaveValue("Typed while it started.");
    await wait(1500);
    await expect(line(page)).toHaveValue("Typed while it started.");
    expect((await texts(page, id))[0]).toBe(changes ? "One two three." : "Typed while it started.");
  });
}

test("after an autosave, coming back to the tab still picks up the other device's edit", async ({ page }) => {
  const id = await open(page, "Came back");
  await editAndSave(page, id, "Mine first.");
  await elsewhere(page, id, 2, "Theirs after.");
  await comeBack(page);
  await expect(line(page, 2)).toHaveValue("Theirs after.");
});

test("ticking a source after another device's edit keeps both edits", async ({ page }, testInfo) => {
  const id = await open(page, "Tick and keep", "sources");
  await addSource(page, id, "Notes", "Prices rose in June.");
  await addSource(page, id, "Memo", "A new key size is required.");
  await page.reload();
  await elsewhere(page, id, 1, "Theirs.");
  await press(page.getByRole("checkbox", { name: "Use Memo" }), testInfo);
  await expect(page.getByRole("checkbox", { name: "Use Memo" })).not.toBeChecked();
  await press(page.getByRole("tab", { name: "Script" }), testInfo);
  await expect(line(page)).toHaveValue("Theirs.");
  await line(page, 2).fill("Mine.");
  await expect(saved(page)).toHaveText(/^Saved\./);
  expect(await texts(page, id)).toEqual(["Theirs.", "Mine."]);
});
