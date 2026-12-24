// An answer the page can't read is reported as that, not as a crash somewhere later (BUG-005).
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
let id = "";

test.beforeAll(() => {
  id = files.server.seedEpisode("Tea Time");
});

test("an unreadable episode answer says so and offers the way back", async ({ page }) => {
  await signIn(page);
  await page.route(`**/api/episodes/${id}`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: '{"speed": NaN}' }));
  await page.goto(`/?episode=${id}`);
  await expect(page.locator("#view")).toContainText("Readcast sent an answer it couldn't read.");
  await expect(page.getByRole("link", { name: "Back to your episodes" })).toBeVisible();
  await expect(page.locator("#view")).not.toContainText("Cannot read properties");
});

test("a double click on Record starts one recording and shows no error", async ({ page }) => {
  const recorded = files.server.seedRecorded({ title: "Double Tap", seconds: 30 });
  await signIn(page);
  let posts = 0;
  await page.route(`**/api/episodes/${recorded}/render`, async (route) => {
    posts += 1;
    await new Promise((r) => setTimeout(r, 400)); // a slow start, as on a phone
    await route.fulfill({ status: 409, contentType: "application/json", body: '{"error": "stub"}' });
  });
  await page.goto(`/?episode=${recorded}&tab=script`);
  await page.getByRole("button", { name: "Record again" }).dblclick();
  await expect(page.locator("#toast")).toContainText("stub");
  expect(posts).toBe(1);
});

test("coming back to a tab picks up script edits made on another device", async ({ page }) => {
  const shared = files.server.seedEpisode("Two Devices");
  await signIn(page);
  await page.goto(`/?episode=${shared}&tab=script`);
  const first = page.getByRole("textbox", { name: "Host, line 1" });
  await expect(first).toHaveValue("One two three.");
  // The phone changes line 1 while this tab is in the background.
  const view = await (await page.request.get(`/api/episodes/${shared}`)).json();
  const edited = { ...view.script, turns: view.script.turns.map((t, i) => (i === 0 ? { ...t, text: "Changed on the phone." } : t)) };
  expect((await page.request.put(`/api/episodes/${shared}/script`, { data: edited, headers: { Origin: new URL(page.url()).origin } })).ok()).toBe(true);
  await page.evaluate(() => { Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await expect(first).toHaveValue("Changed on the phone.");
  // An edit typed here now keeps the phone's line.
  const second = page.getByRole("textbox", { name: "Host, line 2" });
  await second.fill("Four five six seven.");
  await expect(page.locator("#saved")).toContainText("Saved");
  const after = await (await page.request.get(`/api/episodes/${shared}`)).json();
  expect(after.script.turns.map((t) => t.text)).toEqual(["Changed on the phone.", "Four five six seven."]);
});

test("Space does not start the episode behind the Change password dialog", async ({ page }) => {
  const heard = files.server.seedRecorded({ title: "Behind Glass", seconds: 30 });
  await page.addInitScript(() => { window.__plays = 0; const real = HTMLMediaElement.prototype.play; HTMLMediaElement.prototype.play = function (...a) { window.__plays += 1; return real.apply(this, a); }; });
  await signIn(page);
  await page.goto(`/?episode=${heard}&tab=listen`);
  await expect(page.locator("#view .play.big")).toBeVisible();
  await page.getByRole("button", { name: "Account" }).click();
  await page.getByRole("menuitem", { name: "Change password" }).click();
  await page.locator("#password-title").click();
  await page.keyboard.press(" ");
  await page.waitForTimeout(200);
  expect(await page.evaluate(() => window.__plays)).toBe(0);
});

test("a link to an episode that is gone says so in words", async ({ page }) => {
  await signIn(page);
  await page.goto("/?episode=00000000000000000000000000000000");
  await expect(page.locator("#view")).toContainText("This episode isn't here. It may have been deleted, or the link is wrong.");
  await expect(page.getByRole("link", { name: "Back to your episodes" })).toBeVisible();
});
