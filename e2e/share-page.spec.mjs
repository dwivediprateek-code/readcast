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

// ---------- AC-006.2: the page reports what is heard, invisibly ----------

/** Catch the listening reports (answered 204, or by `answer`). Returns the list of parsed bodies, and the raw requests. */
async function catchReports(page, answer = { status: 204, body: "" }) {
  const reports = [];
  const requests = [];
  await page.route("**/listen", (route) => {
    requests.push(route.request());
    reports.push(JSON.parse(route.request().postData() || "null"));
    return answer === "abort" ? route.abort() : route.fulfill(answer);
  });
  return { reports, requests };
}
const play = (page, testInfo) => press(page.locator("#view .play.big"), testInfo);
const takeOf = async (page, where = path) => (await (await page.request.get(where + "/transcript")).json()).take;

test("a play is reported once it passes 10 seconds, on pause, and not again when nothing is new", async ({ page, context }, testInfo) => {
  const { reports, requests } = await catchReports(page);
  await open(page);
  const take = await takeOf(page);
  await play(page, testInfo);
  await page.waitForTimeout(4000);
  expect(reports).toHaveLength(0); // under the threshold: nothing is sent
  await expect.poll(() => reports.length, { timeout: 15_000 }).toBe(1);
  const first = reports[0];
  expect(Object.keys(first).sort()).toEqual(["heard", "listened", "play", "take"]);
  expect(first.take).toBe(take);
  expect(first.play).toMatch(/^[A-Za-z0-9_-]{22}$/);
  expect(first.listened).toBeGreaterThanOrEqual(10);
  expect(first.listened).toBeLessThan(14);
  expect(first.heard).toBeGreaterThanOrEqual(9);
  await play(page, testInfo); // pause
  await expect.poll(() => reports.length).toBe(2);
  expect(reports[1].play).toBe(first.play);
  expect(reports[1].listened).toBeGreaterThanOrEqual(first.listened);
  await page.evaluate(() => document.getElementById("player").dispatchEvent(new Event("pause"))); // a second pause with nothing new
  await page.waitForTimeout(600);
  expect(reports).toHaveLength(2);
  // Nothing was stored, sent or drawn for it.
  expect(await context.cookies()).toEqual([]);
  expect(requests.every((r) => !("cookie" in r.headers()))).toBe(true);
  const keys = await page.evaluate(() => Object.keys(localStorage).sort());
  expect(keys.every((k) => /^readcast-listen-(rate|mark|[a-f0-9]{12})$/.test(k))).toBe(true); // the page's own place, speed and highlight, nothing new
  expect(await page.evaluate(() => document.cookie)).toBe("");
  expect(await page.locator(".notice").count()).toBe(0);
});

test("failing reports change nothing for the listener: playback, seeking and the transcript carry on", async ({ page }, testInfo) => {
  const { reports } = await catchReports(page, "abort");
  await open(page);
  await play(page, testInfo);
  await expect.poll(() => reports.length, { timeout: 15_000 }).toBe(1);
  const before = await position(page);
  await page.waitForTimeout(1500);
  expect(await position(page)).toBeGreaterThan(before); // still playing
  await press(page.locator("#view .words .w", { hasText: /^Let$/ }), testInfo);
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(30);
  await expect(page.locator("#view .words .s.now")).toContainText("Let us wrap up");
  await holdStill(page);
  await expect(page.locator(".notice")).toHaveCount(0);
  await expect(page.locator("body.gone")).toHaveCount(0);
  expect(reports.length).toBeGreaterThanOrEqual(1);
});

test("a recording shorter than 10 seconds counts when it ends, and a stopped link's 404 is dropped quietly", async ({ page }, testInfo) => {
  const short = files.server.seedRecorded({ title: "Short One", seconds: 4 });
  const where = files.server.share(short);
  const { reports } = await catchReports(page, { status: 404, contentType: "text/html", body: "gone" });
  await open(page, where);
  await play(page, testInfo);
  await expect.poll(() => reports.length, { timeout: 15_000 }).toBeGreaterThanOrEqual(1);
  const last = reports[reports.length - 1];
  expect(last.take).toBe(await takeOf(page, where));
  expect(last.listened).toBeGreaterThanOrEqual(3);
  expect(last.heard).toBeGreaterThanOrEqual(3.5);
  await page.waitForTimeout(500);
  await expect(page.locator("h1")).toHaveText("Short One"); // the 404 did not turn the page into the gone view
  await expect(page.locator("body.gone")).toHaveCount(0);
});

test("a new recording is a new play with a new id", async ({ page }, testInfo) => {
  const mine = files.server.seedRecorded({ title: "First Take", seconds: 4 });
  const where = files.server.share(mine);
  const { reports } = await catchReports(page);
  await open(page, where);
  await play(page, testInfo);
  await expect.poll(() => reports.length, { timeout: 15_000 }).toBeGreaterThanOrEqual(1);
  const one = reports[reports.length - 1];
  files.server.reRecord(mine, { title: "Second Take", seconds: 4 });
  await askAgain(page);
  await expect(page.locator("h1")).toHaveText("Second Take");
  const seen = reports.length;
  await play(page, testInfo);
  await expect.poll(() => reports.length, { timeout: 15_000 }).toBeGreaterThan(seen);
  const two = reports[reports.length - 1];
  expect(two.take).not.toBe(one.take);
  expect(two.play).not.toBe(one.play);
  expect(two.take).toBe(await takeOf(page, where));
});
