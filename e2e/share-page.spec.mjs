// AC-003.2 to AC-003.4 in the browser: what a friend sees, hears and keeps when they open a share link.
import AxeBuilder from "@axe-core/playwright";
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
const GONE = "This link doesn't work any more. Ask the person who sent it for a new one.";

let id = "";
let path = "";
test.beforeAll(() => {
  id = files.server.seedRecorded({ title: "Tea Time", seconds: 60 });
  path = files.server.share(id);
  files.server.addAccount("sam"); // the tests that stop or replace a link use sam's, so the owner's stays
});

async function press(locator, testInfo) {
  if (testInfo.project.name === "phone") await locator.tap();
  else await locator.click();
}
async function open(page, where = path) {
  await page.goto(where);
  await expect(page.locator("#view .words .w").first()).toBeVisible();
  await expect(page.locator("#view .words[data-mark='both']")).toBeAttached(); // word times arrived
}
const position = async (page) => Number(await page.locator("#view .strip.grand").getAttribute("aria-valuenow"));
/** The player's next request for audio (the browser keeps what it already fetched, so ask again under a new address). */
const askAgain = (page) => page.evaluate(() => { const a = document.getElementById("player"); a.src = a.src + "&again=" + Date.now(); });
const holdStill = (page) => page.evaluate(() => document.getElementById("player").pause());

test("a link opens with no session, showing the episode and its transcript with names", async ({ page }) => {
  await open(page);
  await expect(page).toHaveTitle("Tea Time");
  await expect(page.locator("h1")).toHaveText("Tea Time");
  await expect(page.locator(".dek")).toHaveText("A short chat about tea.");
  await expect(page.locator(".hero img")).toBeVisible();
  expect((await page.locator(".hero").boundingBox()).y).toBeGreaterThanOrEqual(20); // not flush with the top edge
  await expect(page.locator(".clock").first()).toContainText("1:00");
  await expect(page.locator("#view .said .who").filter({ hasText: "Ada" }).first()).toBeVisible();
  await expect(page.locator("#view .said .who").filter({ hasText: "Ben" }).first()).toBeVisible();
  await expect(page.getByText("Made with Readcast")).toBeVisible();
});

test("it shows none of the app around the episode", async ({ page }) => {
  await open(page);
  for (const gone of [".top", "#account", "#theme", "#home", ".shelf", ".notes-out"]) await expect(page.locator(gone)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Account" })).toHaveCount(0);
  await expect(page.getByText(/download/i)).toHaveCount(0);
  await expect(page.locator("a[download]")).toHaveCount(0);
  await expect(page.getByText(/sources|show notes/i)).toHaveCount(0);
  await expect(page.locator(".made a")).toHaveCount(0);
  await expect(page.locator("main a")).toHaveCount(0);
  const body = await page.content();
  expect(body).not.toContain(id);
  expect(body).not.toContain("/feed/");
});

test("tapping a word or a chapter moves the position, and the keys work on a desktop", async ({ page }, testInfo) => {
  await open(page);
  await press(page.locator("#view .words .w", { hasText: /^Let$/ }), testInfo); // the third turn, at 30 s
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(30);
  await expect(page.locator("#view .words .s.now")).toContainText("Let us wrap up");
  await press(page.locator("#view .contents .list button").first(), testInfo);
  await expect.poll(async () => (await position(page)) < 30).toBe(true);
  if (testInfo.project.name === "phone") return;
  await page.locator("#view .words .w", { hasText: /^Let$/ }).click();
  await holdStill(page);
  const before = await position(page);
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => position(page)).toBeLessThanOrEqual(before - 14);
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(before - 1);
  await page.keyboard.press("Space");
  await page.evaluate(() => document.getElementById("player").pause());
});

test("the place, the speed and the highlight survive a reload and stay out of the app's storage", async ({ page }, testInfo) => {
  await open(page);
  await press(page.locator("#view .words .w", { hasText: /^Let$/ }), testInfo);
  await holdStill(page);
  const rate = page.locator("#view .rate");
  await press(rate, testInfo);
  await expect(rate).toHaveText("1.25×");
  await page.getByLabel("Highlight").selectOption("word");
  await page.reload();
  await expect(page.locator("#view .words[data-mark='word']")).toBeAttached();
  await expect(page.locator("#view .rate")).toHaveText("1.25×");
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(29);
  const keys = await page.evaluate(() => Object.keys(localStorage).sort());
  expect(keys.every((k) => k.startsWith("readcast-listen-"))).toBe(true);
  expect(keys).toEqual(expect.arrayContaining(["readcast-listen-rate", "readcast-listen-mark"]));
});

test("a signed-in visitor's own storage and place are untouched by a visit", async ({ page }, testInfo) => {
  await signIn(page);
  await page.evaluate(() => { localStorage.setItem("readcast-rate", "1.5"); localStorage.setItem("readcast-mark", "word"); });
  const before = await page.evaluate(() => JSON.stringify(Object.entries(localStorage).sort()));
  await open(page);
  await press(page.locator("#view .rate"), testInfo);
  await press(page.locator("#view .words .w", { hasText: /^Let$/ }), testInfo);
  await holdStill(page);
  await page.getByLabel("Highlight").selectOption("sentence");
  const after = await page.evaluate(() => Object.entries(localStorage).filter(([k]) => !k.startsWith("readcast-listen-")).sort());
  expect(JSON.stringify(after)).toBe(before);
  await page.goto("/");
  await expect(page.locator("#view .loading")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Account" })).toBeVisible(); // still signed in, as before
});

test("on a phone, upright and sideways, nothing scrolls sideways and the controls are reachable", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "phone", "phone only");
  for (const size of [{ width: 390, height: 664 }, { width: 664, height: 390 }]) {
    await page.setViewportSize(size);
    await open(page);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(wide).toBeLessThanOrEqual(0);
    for (const control of [page.locator("#view .play.big"), page.locator("#view .rate"), page.getByRole("button", { name: "Back 15 seconds" }).first(), page.locator("#view .strip.grand")]) {
      await control.scrollIntoViewIfNeeded();
      const box = await control.boundingBox();
      expect(box.width).toBeGreaterThan(30);
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(size.width + 1);
    }
  }
});

test("without word times only sentences are marked", async ({ page }) => {
  const plain = files.server.seedRecorded({ title: "No Words", seconds: 20 });
  files.server.dropWords(plain);
  await page.goto(files.server.share(plain));
  await expect(page.locator("#view .words .w").first()).toBeVisible();
  await expect(page.locator("#view .words")).toHaveAttribute("data-mark", "sentence");
  await page.getByLabel("Highlight").selectOption("word");
  await expect(page.locator("#view .words")).toHaveAttribute("data-mark", "sentence");
});

test("after stop-sharing a reload shows the plain page, and a playing page notices at its next audio request", async ({ page }) => {
  const mine = files.server.seedRecorded({ title: "Short Lived", seconds: 30, as: "sam" });
  const where = files.server.share(mine, { as: "sam" });
  await open(page, where);
  files.server.stopSharing({ as: "sam" });
  await askAgain(page);
  await expect(page.getByText(GONE)).toBeVisible();
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))); // let the page's observers fire
  await expect(page.locator("#bar")).toBeHidden();
  expect(await page.evaluate(() => document.body.classList.contains("gone"))).toBe(true);
  await page.reload();
  await expect(page.getByText(GONE)).toBeVisible();
});

test("a new recording reached mid-play switches without a reload, and an error with the same take offers Try again once", async ({ page }) => {
  const mine = files.server.seedRecorded({ title: "First Take", seconds: 30, as: "sam" });
  const where = files.server.share(mine, { as: "sam" });
  await open(page, where);
  await page.evaluate(() => { window.__same = 1; });
  files.server.reRecord(mine, { as: "sam", title: "Second Take", seconds: 40 });
  await askAgain(page);
  await expect(page.locator("h1")).toHaveText("Second Take");
  expect(await page.evaluate(() => window.__same)).toBe(1);
  // Same take, audio failing: one message, no loop.
  let requests = 0;
  await page.route("**/audio?take=*", (route) => { requests += 1; return route.fulfill({ status: 500, body: "no" }); });
  await askAgain(page);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByText("The recording would not play. Try again.")).toBeVisible();
  const seen = requests;
  await page.waitForTimeout(1500);
  expect(requests).toBe(seen);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect.poll(() => requests).toBeGreaterThan(seen);
});

for (const scheme of ["light", "dark"]) {
  test(`axe passes on the page and on the plain page (${scheme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await open(page);
    const page1 = await new AxeBuilder({ page }).analyze();
    expect(page1.violations.map((v) => v.id + ": " + v.nodes.map((n) => n.target).join(" "))).toEqual([]);
    await page.goto("/s/" + "x".repeat(32));
    await expect(page.getByText(GONE)).toBeVisible();
    const page2 = await new AxeBuilder({ page }).analyze();
    expect(page2.violations.map((v) => v.id + ": " + v.nodes.map((n) => n.target).join(" "))).toEqual([]);
  });
}
