// Safe script saves across devices (007): the page sends one save at a time, each naming the version it started from.
// "Another device" is a second request or page on the same episode. The model is never called: job answers are faked.
import AxeBuilder from "@axe-core/playwright";
import { PASSWORD, expect, serverForFile, signIn, test } from "./fixtures.mjs";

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

// ---------- the conflict notice (AC-007.1, .2, .3, .5): two pages open on one episode ----------

const NOTICE_NAME = "Load the latest (drops your unsaved edits here)";
const loadButton = (page) => page.getByRole("button", { name: NOTICE_NAME });
test("restoring a script with another number of voices shows that cast, and the next edit keeps it", async ({ page }, testInfo) => {
  const id = await open(page, "Cast", "sources");
  await addSource(page, id, "Talk", "Ana: Prices rose sharply again in June.\n\nBen: They may well rise again before winter.\n\nAna: So we should plan for it now.\n\nBen: Agreed, and we should start this week.");
  const { sources } = await view(page, id);
  expect((await page.request.post(`/api/episodes/${id}/script/import`, { data: { source_id: sources.at(-1).id }, headers: origin(page) })).ok()).toBe(true);
  await page.goto(`/?episode=${id}&tab=script`);
  const voices = page.getByRole("button", { name: /^Change the voice for/ });
  const switches = page.locator(".line [title^='Switch']");
  await expect(voices).toHaveCount(2);

  const restoreNewest = async () => {
    await press(page.locator("summary", { hasText: "Earlier scripts" }), testInfo);
    await press(page.getByRole("button", { name: "Restore" }).first(), testInfo);
    await expect(page.locator("#toast")).toHaveText("Restored. The script it replaced is kept too.");
  };
  const editAndSave = async (words) => {
    await line(page).fill(words);
    await expect(saved(page)).toHaveText("Saved.");
    const data = await view(page, id);
    expect(data.script.turns[0].text).toBe(words);
    return [data.mode, ...new Set(data.script.turns.map((t) => t.speaker))];
  };

  await restoreNewest();   // the one-voice script from before the import
  await expect(line(page)).toHaveValue("One two three.");
  await expect(voices).toHaveCount(1);
  await expect(switches).toHaveCount(0);
  await page.screenshot({ path: `${process.env.SHOTS}/${testInfo.project.name}-one.png` });
  expect(await editAndSave("One voice again.")).toEqual(["solo", "host"]);

  await restoreNewest();   // the two-voice script that restore replaced
  await expect(line(page)).toHaveValue("Prices rose sharply again in June.");
  await expect(voices).toHaveCount(2);
  await expect(switches).not.toHaveCount(0);
  await page.screenshot({ path: `${process.env.SHOTS}/${testInfo.project.name}-two.png` });
  expect(await editAndSave("Two voices again.")).toEqual(["duo", "host", "guest"]);
});

const keepButton = (page) => page.getByRole("button", { name: "Keep mine" });
const choices = (page) => page.locator("#clash");

/** A tap on the phone. On a desktop, Tab from the status line to the button, then Enter. */
async function choose(page, testInfo, button) {
  if (testInfo.project.name === "phone") return button.tap();
  await saved(page).focus();
  for (let i = 0; i < 4 && !(await button.evaluate((el) => el === document.activeElement)); i += 1) await page.keyboard.press("Tab");
  await expect(button).toBeFocused();
  await page.keyboard.press("Enter");
}

const putsOf = (page, id) => {
  const seen = [];
  page.on("request", (r) => { if (r.method() === "PUT" && r.url().endsWith(`/api/episodes/${id}/script`)) seen.push(r.postDataJSON()); });
  return seen;
};

/** Page A (another window) saves line 2, then page B, still on the old copy, edits line 1. */
async function conflict(context, page, title, mine = "Mine, line one.") {
  const id = await open(page, title);
  const other = await context.newPage();
  await other.goto(`/?episode=${id}&tab=script`);
  await line(other, 2).fill("Theirs, line two.");
  await expect(saved(other)).toHaveText(/^Saved\./);
  await line(page).fill(mine);
  await expect(saved(page)).toHaveText(CLASH);
  return { id, other };
}

test("the conflict: the sentence, the text kept, nothing more sent, and the page stays put", async ({ page, context }, testInfo) => {
  const id = files.server.seedEpisode("Stays put");
  await signIn(page);
  await press(page.getByRole("link", { name: "Stays put" }), testInfo);   // inside the app, so Back stays inside it
  await expect(line(page)).toHaveValue("One two three.");
  const other = await context.newPage();
  await other.goto(`/?episode=${id}&tab=script`);
  await line(other, 2).fill("Theirs, line two.");
  await expect(saved(other)).toHaveText(/^Saved\./);
  const puts = putsOf(page, id);
  await line(page).fill("Mine, line one.");
  await expect(saved(page)).toHaveText(CLASH);
  await expect(loadButton(page)).toBeVisible();
  await expect(keepButton(page)).toBeVisible();
  const theirs = ["One two three.", "Theirs, line two."];
  expect(await texts(page, id)).toEqual(theirs);
  expect(await line(page).evaluate((el) => { el.select(); return el.value.slice(el.selectionStart, el.selectionEnd); })).toBe("Mine, line one.");

  await line(page).fill("Mine, line one, and more.");
  await wait(1500);
  expect(puts.length).toBe(1);
  await expect(saved(page)).toHaveText(CLASH);
  expect(await page.evaluate(() => { const e = new Event("beforeunload", { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; })).toBe(true);

  // At the top of a phone screen the notice lies over the tabs and the header, so those two are clicked from code there.
  const click = (locator) => (testInfo.project.name === "phone" ? locator.evaluate((el) => el.click()) : locator.click());
  for (const leave of [() => click(page.getByRole("tab", { name: "Sources" })), () => click(page.locator("#home")), () => page.goBack()]) {
    await leave();
    await expect(page.locator("#toast")).toHaveText(CLASH);
    await expect(page).toHaveURL(new RegExp(`episode=${id}`));
    await expect(page.getByRole("tab", { name: "Script" })).toHaveAttribute("aria-selected", "true");
    await expect(line(page)).toHaveValue("Mine, line one, and more.");
    await page.evaluate(() => { document.getElementById("toast").hidden = true; });
  }
  await expect(page).toHaveURL(new RegExp(`episode=${id}&tab=script`));   // Back had moved the address: it is the script's again
  await comeBack(page);
  await wait(500);
  await expect(line(page)).toHaveValue("Mine, line one, and more.");
  expect(puts.length).toBe(1);
});

test("Load the latest takes the other copy, and the next edit saves", async ({ page, context }, testInfo) => {
  const { id } = await conflict(context, page, "Load it");
  await choose(page, testInfo, loadButton(page));
  await expect(line(page, 2)).toHaveValue("Theirs, line two.");
  await expect(line(page)).toHaveValue("One two three.");
  await expect(saved(page)).toHaveText("Loaded the latest.");
  await expect(saved(page)).toBeFocused();
  await expect(choices(page)).toBeHidden();
  await line(page).fill("After loading.");
  await expect(saved(page)).toHaveText(/^Saved\./);
  expect(await texts(page, id)).toEqual(["After loading.", "Theirs, line two."]);
});

test("Keep mine saves this copy, keeps theirs, and the other page is told next", async ({ page, context }, testInfo) => {
  const { id, other } = await conflict(context, page, "Keep it");
  await press(page.locator("summary", { hasText: "Earlier scripts" }), testInfo);
  await expect(page.getByText("None yet.")).toBeVisible();
  await press(page.locator("summary", { hasText: "Show notes" }), testInfo);
  await page.getByRole("textbox", { name: "Show notes" }).fill("- my note");
  await page.getByRole("textbox", { name: "Episode title" }).fill("My title");
  await page.route(scriptUrl(id), async (route) => { await wait(1500); await route.fallback(); });
  const asked = page.waitForRequest((r) => r.method() === "PUT" && r.url().endsWith("/script"));
  await choose(page, testInfo, keepButton(page));
  await asked;
  await expect(keepButton(page)).toHaveAttribute("aria-disabled", "true");
  await line(page, 2).fill("Typed while it was on its way.");
  await expect(page.locator("#toast")).toHaveText("Saved yours. The other version is in Earlier scripts.");
  await expect(choices(page)).toBeHidden();
  await expect(saved(page)).toHaveText(/^Saved\./, { timeout: 10_000 });
  await expect.poll(() => texts(page, id), { timeout: 10_000 }).toEqual(["Mine, line one.", "Typed while it was on its way."]);
  const mine = (await view(page, id)).script;
  expect([mine.title, mine.show_notes_md]).toEqual(["My title", "- my note"]);
  await expect(page.getByRole("button", { name: "Restore" })).toHaveCount(1);
  const { versions } = await (await page.request.get(`/api/episodes/${id}/scripts`)).json();
  expect(versions.length).toBe(1);

  await line(other, 2).fill("Theirs again.");
  await expect(saved(other)).toHaveText(CLASH);
  const kept = await (await page.request.post(`/api/episodes/${id}/scripts/1/restore`, { headers: origin(page) })).json();
  expect(kept.script.turns.map((t) => t.text)).toEqual(["One two three.", "Theirs, line two."]);
});

test("Keep mine that cannot save says why and keeps the choices", async ({ page, context }, testInfo) => {
  const { id } = await conflict(context, page, "Cannot keep");
  await line(page).fill("");
  await choose(page, testInfo, keepButton(page));
  await expect(page.locator("#toast")).toHaveText("Not saved: one line is empty.");
  await expect(saved(page)).toHaveText(CLASH);
  await expect(keepButton(page)).toHaveAttribute("aria-disabled", "false");
  await line(page).fill("Mine again.");
  await page.route(scriptUrl(id), (route) => route.fulfill({ status: 409, json: { error: "This episode is working. Edit the script when it finishes." } }));
  await choose(page, testInfo, keepButton(page));
  await expect(page.locator("#toast")).toHaveText("This episode is working. Edit the script when it finishes.");
  await expect(saved(page)).toHaveText(CLASH);
  await expect(choices(page)).toBeVisible();
  expect(await texts(page, id)).toEqual(["One two three.", "Theirs, line two."]);
});

for (const [name, strip] of [["a held draft", false], ["a held draft that names no version", true]]) {
  test(`signed out mid-edit, ${name} shows the conflict after signing back in`, async ({ page }) => {
    const id = await open(page, "Held " + strip);
    await elsewhere(page, id, 2, "Theirs, while away.");
    files.server.endSessions();
    await line(page).fill("Held through the sign-in.");
    await expect(page.locator("form[action='/signin']")).toBeVisible();
    if (strip) {
      await page.evaluate(() => {
        const key = Object.keys(sessionStorage).find((k) => k.endsWith("-held"));
        const { base, ...held } = JSON.parse(sessionStorage.getItem(key));
        sessionStorage.setItem(key, JSON.stringify(held));
      });
    }
    await page.getByLabel("Username").fill("owner");
    await page.getByLabel("Password").fill(PASSWORD);
    await page.locator("#password").press("Enter");
    await expect(saved(page)).toHaveText(CLASH);
    await expect(line(page)).toHaveValue("Held through the sign-in.");
    await expect(choices(page)).toBeVisible();
    expect(await texts(page, id)).toEqual(["One two three.", "Theirs, while away."]);
  });
}

test("the notice is on screen at line 30, fits, and is read out once", async ({ page }) => {
  const id = files.server.seedEpisode("Thirty lines");
  await signIn(page);
  const { script } = await view(page, id);
  const turns = Array.from({ length: 30 }, (_, i) => ({ speaker: "host", section: "Open", text: `This is line number ${i + 1}.` }));
  expect((await page.request.put(`/api/episodes/${id}/script`, { data: { ...script, turns }, headers: origin(page) })).ok()).toBe(true);
  await page.goto(`/?episode=${id}&tab=script`);
  await expect(line(page, 30)).toHaveValue("This is line number 30.");
  await elsewhere(page, id, 1, "Theirs.");
  await page.evaluate(() => {
    const el = document.getElementById("saved");
    window.__said = [];
    new MutationObserver(() => window.__said.push(el.textContent)).observe(el, { childList: true, characterData: true, subtree: true });
  });
  await line(page, 30).scrollIntoViewIfNeeded();
  await line(page, 30).fill("Mine, at the end.");
  await expect(saved(page)).toHaveText(CLASH);
  await line(page, 30).fill("Mine, at the very end.");
  await wait(1500);
  await expect(line(page, 30)).toBeFocused();
  expect(await page.evaluate((sentence) => window.__said.filter((text) => text === sentence).length, CLASH)).toBe(1);
  const { width, height } = page.viewportSize();
  for (const part of [saved(page), loadButton(page), keepButton(page)]) {
    await expect(part).toBeInViewport({ ratio: 1 });
    const box = await part.boundingBox();
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    expect(box.y + box.height).toBeLessThanOrEqual(height);
  }
  const [first, second] = [await loadButton(page).boundingBox(), await keepButton(page).boundingBox()];
  expect(first.height).toBeGreaterThanOrEqual(44);
  expect(second.height).toBeGreaterThanOrEqual(44);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

for (const scheme of ["light", "dark"]) {
  test(`the notice looks right and axe finds nothing new (${scheme})`, async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "desktop", "one browser holds the pictures and the scan");
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    const id = await open(page, "Looks " + scheme);
    const scan = async () => (await new AxeBuilder({ page }).analyze()).violations.map((v) => v.id);
    const before = await scan();
    await elsewhere(page, id, 2, "Theirs.");
    await line(page).fill("Mine.");
    await expect(saved(page)).toHaveText(CLASH);
    expect((await scan()).filter((v) => !before.includes(v))).toEqual([]);
    for (const [label, size] of [["375", { width: 375, height: 667 }], ["wide", { width: 1280, height: 720 }]]) {
      await page.setViewportSize(size);
      await page.evaluate(() => document.activeElement.blur());
      await expect(page.locator(".save-in")).toHaveScreenshot(`clash-${label}-${scheme}.png`, { animations: "disabled", maxDiffPixelRatio: 0.03 });
    }
  });
}
