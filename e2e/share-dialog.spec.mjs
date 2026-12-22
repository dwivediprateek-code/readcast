// AC-003.1, AC-003.3 and AC-003.5 in the app: the Share button and dialog, the Shared labels, stopping.
import AxeBuilder from "@axe-core/playwright";
import { PASSWORD, expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
const dialog = (page) => page.getByRole("dialog", { name: "Share" });
const shareButton = (page) => page.getByRole("button", { name: "Share", exact: true });
let n = 0;

async function press(locator, testInfo) {
  if (testInfo.project.name === "phone") await locator.tap();
  else await locator.click();
}
/** A fresh recorded episode for a fresh person, signed in on this page and looking at it. */
async function setup(page, { tab = "listen", as = "pat" } = {}) {
  const name = `${as}${(n += 1)}-${Date.now() % 100000}`;
  files.server.addAccount(name);
  const id = files.server.seedRecorded({ as: name, title: "Tea Time", seconds: 20 });
  await signIn(page, "/", PASSWORD, name);
  await page.goto(`/?episode=${id}&tab=${tab}`);
  await expect(page.locator("#view h1, #view .ep-top").first()).toBeVisible();
  return { id, name };
}
const withShareSheet = (page, on) => page.addInitScript((has) => {
  Object.defineProperty(navigator, "share", { configurable: true, value: has ? () => Promise.resolve() : undefined });
}, on);

test("Share is missing until there is a recording, then sits beside Delete on every tab", async ({ page }) => {
  const name = `pat${(n += 1)}-${Date.now() % 100000}`;
  files.server.addAccount(name);
  const blank = files.server.seedEpisode("Not recorded", { as: name });
  const recorded = files.server.seedRecorded({ as: name, title: "Recorded" });
  await signIn(page, "/", PASSWORD, name);
  await page.goto(`/?episode=${blank}`);
  await expect(page.getByRole("button", { name: "Delete", exact: true })).toBeVisible();
  await expect(shareButton(page)).toHaveCount(0);
  for (const tab of ["sources", "script", "listen"]) {
    await page.goto(`/?episode=${recorded}&tab=${tab}`);
    await expect(shareButton(page)).toBeVisible();
    await expect(shareButton(page)).toBeEnabled();
  }
});

test("Create link makes one link, reopening shows it again, closing first shares nothing", async ({ page }, testInfo) => {
  const { id } = await setup(page);
  await press(shareButton(page), testInfo);
  await expect(dialog(page)).toBeVisible();
  await expect(dialog(page)).toContainText("Anyone with this link can listen and read along. They can't see your other episodes.");
  await dialog(page).getByRole("button", { name: "Close" }).click();
  expect((await (await page.request.get(`/api/episodes/${id}/share`)).json()).shared).toBe(false);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  const link = page.getByLabel("Share link");
  await expect(link).toHaveValue(/\/s\/[A-Za-z0-9_-]{32}$/);
  const first = await link.inputValue();
  await expect(page.getByText("This link only works on your own network.")).toBeVisible(); // http on 127.0.0.1
  await expect(page.locator("#view .shared-tag").first()).toBeVisible();
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await press(shareButton(page), testInfo);
  await expect(page.getByLabel("Share link")).toHaveValue(first);
  await expect(page.getByRole("button", { name: "Stop sharing" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Create link" })).toBeHidden();
});

test("a phone with a share sheet gets Share… and Copy; everyone else gets Copy only", async ({ page }, testInfo) => {
  const touch = testInfo.project.name === "phone";
  await withShareSheet(page, true);
  await setup(page);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await expect(page.getByRole("button", { name: "Copy" })).toBeVisible();
  if (touch) await expect(page.getByRole("button", { name: "Share…" })).toBeVisible();
  else await expect(page.getByRole("button", { name: "Share…" })).toBeHidden();
});

test("without a share sheet, Copy is the only way, and a refused clipboard falls back to selecting the link", async ({ page }, testInfo) => {
  await withShareSheet(page, false);
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: () => Promise.reject(new Error("refused")) } }));
  await setup(page);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await expect(page.getByRole("button", { name: "Share…" })).toBeHidden();
  await press(page.getByRole("button", { name: "Copy" }), testInfo);
  await expect(page.locator("#share-status")).toContainText("Link selected.");
  expect(await page.evaluate(() => document.getElementById("share-link").selectionEnd - document.getElementById("share-link").selectionStart)).toBeGreaterThan(20);
});

test("Share keeps working while a job runs on the episode", async ({ page }, testInfo) => {
  const { id, name } = await setup(page);
  files.server.setStatus(id, "rendering", { as: name });
  await page.reload();
  await expect(page.getByRole("button", { name: "Delete", exact: true })).toBeDisabled();
  await expect(shareButton(page)).toBeEnabled();
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await expect(page.getByLabel("Share link")).toHaveValue(/\/s\//);
});

test("Stop sharing, after a confirm, clears the label on the episode and the shelf, and the link dies", async ({ page }, testInfo) => {
  const { id } = await setup(page);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await expect(page.getByLabel("Share link")).toHaveValue(/\/s\//);
  const url = await page.getByLabel("Share link").inputValue();
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await page.goto("/");
  await expect(page.locator(".ep .shared-tag")).toHaveText("Shared");
  await page.goto(`/?episode=${id}&tab=listen`);
  await expect(page.locator(".ep-tools .shared-tag")).toBeVisible();
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Stop sharing" }), testInfo);
  await expect(page.getByText(/link stops working for everyone/)).toBeVisible();
  await press(page.getByRole("button", { name: "Keep sharing" }), testInfo);
  await expect(page.getByLabel("Share link")).toHaveValue(url);
  await press(page.getByRole("button", { name: "Stop sharing" }), testInfo);
  await press(page.locator("#share-sure"), testInfo);
  await expect(page.getByRole("button", { name: "Create link" })).toBeVisible();
  await expect(page.locator(".ep-tools .shared-tag")).toBeHidden();
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await page.goto("/");
  await expect(page.locator(".ep .shared-tag")).toHaveCount(0);
  expect((await page.request.get(new URL(url).pathname)).status()).toBe(404);
});

test("closing in the middle of Stop sharing and reopening brings Copy and Stop sharing back", async ({ page }, testInfo) => {
  await setup(page);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await press(dialog(page).getByRole("button", { name: "Stop sharing" }), testInfo);
  await expect(page.locator("#share-sure")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await press(shareButton(page), testInfo);
  await expect(dialog(page).getByRole("button", { name: "Copy" })).toBeVisible();
  await expect(dialog(page).getByRole("button", { name: "Stop sharing" })).toBeVisible();
  await expect(page.locator("#share-ask")).toBeHidden();
});

test("on a phone the shared episode's top row fits at 390 and 320 wide, with every button inside", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "phone", "phone layout");
  await setup(page);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await expect(page.locator(".ep-tools .shared-tag")).toBeVisible();
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 800 });
    const fit = await page.evaluate(() => {
      const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, right: r.right, height: r.height }; };
      const root = document.documentElement;
      return {
        over: root.scrollWidth - root.clientWidth, width: root.clientWidth,
        parts: [...document.querySelectorAll(".ep-top button, .ep-tools .shared-tag")].map((el) => ({ name: el.textContent.trim(), ...box(el) })),
      };
    });
    expect(fit.over, `overflow at ${width}`).toBeLessThanOrEqual(0);
    expect(fit.parts.map((p) => p.name)).toEqual(expect.arrayContaining(["Shared", "Share", "Delete"]));
    for (const part of fit.parts) {
      expect(part.left, `${part.name} left at ${width}`).toBeGreaterThanOrEqual(0);
      expect(part.right, `${part.name} right at ${width}`).toBeLessThanOrEqual(fit.width);
      if (part.name === "Share" || part.name === "Delete") expect(part.height, `${part.name} height`).toBeGreaterThanOrEqual(40);
    }
  }
});

test("another person never sees a label for someone else's shared episode", async ({ page, browser }, testInfo) => {
  const { id } = await setup(page);
  await press(shareButton(page), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  const second = await browser.newContext();
  const page2 = await second.newPage();
  const name = `lee${(n += 1)}-${Date.now() % 100000}`;
  files.server.addAccount(name);
  files.server.seedRecorded({ as: name, title: "Tea Time" });
  await signIn(page2, "/", PASSWORD, name);
  await expect(page2.locator(".ep").first()).toBeVisible();
  await expect(page2.locator(".shared-tag")).toHaveCount(0);
  expect((await page2.request.get(`/api/episodes/${id}/share`)).status()).toBe(404);
  await second.close();
});

test("the dialog is reachable by keyboard and Escape returns to the Share button", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "phone", "keyboard");
  await setup(page);
  await shareButton(page).focus();
  await page.keyboard.press("Enter");
  await expect(dialog(page)).toBeVisible();
  await expect(page.getByRole("button", { name: "Create link" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Copy" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog(page).getByRole("button", { name: "Stop sharing" })).toBeFocused();
  for (let i = 0; i < 3; i += 1) await page.keyboard.press("Shift+Tab"); // Copy, the link, Close
  await expect(dialog(page).getByRole("button", { name: "Close" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await expect(shareButton(page)).toBeFocused();
});

for (const scheme of ["light", "dark"]) {
  test(`axe passes on the open dialog (${scheme})`, async ({ page }, testInfo) => {
    await page.emulateMedia({ colorScheme: scheme });
    await setup(page);
    await press(shareButton(page), testInfo);
    await expect(dialog(page)).toBeVisible();
    const before = await new AxeBuilder({ page }).include("#share").analyze();
    expect(before.violations.map((v) => v.id)).toEqual([]);
    await press(page.getByRole("button", { name: "Create link" }), testInfo);
    await expect(page.getByLabel("Share link")).toHaveValue(/\/s\//);
    const after = await new AxeBuilder({ page }).include("#share").analyze();
    expect(after.violations.map((v) => v.id)).toEqual([]);
  });
}

// ---------- 006: how the link has been listened to ----------

test.use({ timezoneId: "Europe/London" });
const NOW = "2026-12-22T10:00:00Z";
const at = (iso) => Date.parse(iso) / 1000;
const NOTE = "A play is a visit that listened for 10 seconds or more (or to all of a shorter episode). No names or devices are recorded.";
const PLAYS = [[20, 20, at("2026-12-19T09:00:00Z")], [15, 10, at("2026-12-20T18:30:00Z")], [45, 12, at("2026-12-21T14:05:00Z")]];
const stats = (page) => page.locator("#share-stats");
/** A shared episode with seeded listens, its Share dialog open. */
async function shared(page, testInfo, { plays = PLAYS, damage = false } = {}) {
  await page.clock.setFixedTime(new Date(NOW));
  const { id, name } = await setup(page);
  files.server.share(id, { as: name });
  if (plays.length || damage) files.server.seedListens(id, plays, { as: name, damage });
  await press(shareButton(page), testInfo);
  await expect(dialog(page)).toBeVisible();
  return { id, name };
}
const figures = (page) => page.locator("#share-stats .stats > div").evaluateAll((rows) => rows.map((r) => [r.querySelector("dt").textContent, r.querySelector("dd").textContent]));

test("a shared episode shows its four figures and the quiet note, each label with its figure", async ({ page }, testInfo) => {
  await shared(page, testInfo);
  await expect(page.locator("#share-stats dt")).toHaveCount(4);
  expect(await figures(page)).toEqual([["Plays", "3"], ["Listened", "1 min"], ["Finished", "1 of 3 plays"], ["Last played", "21 Dec, 14:05"]]);
  await expect(stats(page)).toContainText(NOTE);
  await expect(page.getByRole("term")).toHaveCount(4);
  await expect(page.getByRole("definition")).toHaveCount(4);
  await expect(stats(page)).toHaveAttribute("aria-live", "polite");
  for (const name of ["Copy", "Stop sharing"]) await expect(dialog(page).getByRole("button", { name })).toBeVisible();
});

test("finished reads '1 of 1 play' for one play", async ({ page }, testInfo) => {
  await shared(page, testInfo, { plays: [[20, 20, at("2026-12-21T14:05:00Z")]] });
  expect(await figures(page)).toEqual([["Plays", "1"], ["Listened", "under 1 min"], ["Finished", "1 of 1 play"], ["Last played", "21 Dec, 14:05"]]);
});

test("finished reads '2 of 3 plays' for three", async ({ page }, testInfo) => {
  await shared(page, testInfo, { plays: [[20, 20, at("2026-12-19T09:00:00Z")], [20, 20, at("2026-12-20T09:00:00Z")], [15, 5, at("2026-12-21T09:00:00Z")]] });
  expect((await figures(page))[2]).toEqual(["Finished", "2 of 3 plays"]);
});

test("a link nobody has played says so", async ({ page }, testInfo) => {
  const asked = [];
  page.on("request", (r) => { if (r.url().includes("/share/stats")) asked.push(r.url()); });
  await shared(page, testInfo, { plays: [] });
  await expect(stats(page)).toHaveText("No plays yet.");
  await expect(page.locator("#share-stats .stats")).toHaveCount(0);
  expect(asked).toHaveLength(1);
});

test("an episode that isn't shared shows no stats, and Create link says 'No plays yet.' with no request", async ({ page }, testInfo) => {
  const asked = [];
  page.on("request", (r) => { if (r.url().includes("/share/stats")) asked.push(r.url()); });
  await setup(page);
  await press(shareButton(page), testInfo);
  await expect(page.getByRole("button", { name: "Create link" })).toBeVisible();
  await expect(stats(page)).toBeEmpty();
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await expect(stats(page)).toHaveText("No plays yet.");
  await page.waitForTimeout(300);
  expect(asked).toHaveLength(0);
});

test("the figures load each time the dialog opens and don't move while it stays open", async ({ page }, testInfo) => {
  const { id, name } = await shared(page, testInfo, { plays: [[20, 20, at("2026-12-19T09:00:00Z")]] });
  expect((await figures(page))[0]).toEqual(["Plays", "1"]);
  files.server.seedListens(id, [[30, 30, at("2026-12-21T14:05:00Z")]], { as: name });
  await page.waitForTimeout(1200);
  expect((await figures(page))[0]).toEqual(["Plays", "1"]);
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await press(shareButton(page), testInfo);
  await expect.poll(async () => (await figures(page))[0]).toEqual(["Plays", "2"]);
});

test("a stats error shows one line and Try again (touch or Tab then Enter); the link, Copy and Stop sharing still work", async ({ page }, testInfo) => {
  let fail = true;
  await page.route("**/share/stats", (route) => (fail ? route.fulfill({ status: 500, contentType: "application/json", body: '{"error":"Couldn\'t load listening stats."}' }) : route.continue()));
  await shared(page, testInfo);
  await expect(stats(page)).toContainText("Couldn't load listening stats.");
  const retry = page.getByRole("button", { name: "Try again" });
  await expect(retry).toBeVisible();
  expect((await retry.boundingBox()).height).toBeGreaterThanOrEqual(44);
  await expect(page.getByLabel("Share link")).toHaveValue(/\/s\//);
  await press(dialog(page).getByRole("button", { name: "Copy" }), testInfo);
  await expect(page.locator("#share-status")).not.toBeEmpty();
  await press(retry, testInfo); // still failing: it asks once more and shows the line again
  await expect(retry).toBeEnabled(); // the answer failed again
  await expect(stats(page)).toContainText("Couldn't load listening stats.");
  fail = false;
  if (testInfo.project.name === "phone") await press(page.getByRole("button", { name: "Try again" }), testInfo);
  else {
    await dialog(page).getByRole("button", { name: "Copy" }).focus();
    await page.keyboard.press("Shift+Tab");
    await expect(page.getByRole("button", { name: "Try again" })).toBeFocused();
    await page.keyboard.press("Enter");
  }
  await expect(page.locator("#share-stats .stats")).toBeVisible();
  expect((await figures(page))[0]).toEqual(["Plays", "3"]);
  await expect(retry).toHaveCount(0);
});

test("with stats failing, Stop sharing still stops the link", async ({ page }, testInfo) => {
  await page.route("**/share/stats", (route) => route.abort());
  await shared(page, testInfo);
  await expect(stats(page)).toContainText("Couldn't load listening stats.");
  await press(dialog(page).getByRole("button", { name: "Stop sharing" }), testInfo);
  await press(page.locator("#share-sure"), testInfo);
  await expect(page.getByRole("button", { name: "Create link" })).toBeVisible();
  await expect(stats(page)).toBeEmpty();
});

test("a damaged stats file shows the error, and Stop sharing then Create link starts clean", async ({ page }, testInfo) => {
  await shared(page, testInfo, { plays: [], damage: true });
  await expect(stats(page)).toContainText("Couldn't load listening stats.");
  await expect(page.getByLabel("Share link")).toHaveValue(/\/s\//);
  await press(dialog(page).getByRole("button", { name: "Stop sharing" }), testInfo);
  await press(page.locator("#share-sure"), testInfo);
  await press(page.getByRole("button", { name: "Create link" }), testInfo);
  await expect(stats(page)).toHaveText("No plays yet.");
});

test("a slow answer that arrives after Stop sharing is never drawn", async ({ page }, testInfo) => {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  await page.route("**/share/stats", async (route) => {
    const real = await route.fetch(); // the true figures, got now and delivered late
    await held;
    await route.fulfill({ response: real });
  });
  await shared(page, testInfo);
  await press(dialog(page).getByRole("button", { name: "Stop sharing" }), testInfo);
  await press(page.locator("#share-sure"), testInfo);
  await expect(page.getByRole("button", { name: "Create link" })).toBeVisible();
  release();
  await page.waitForTimeout(500);
  await expect(stats(page)).toBeEmpty();
  await expect(page.locator("#share-stats .stats")).toHaveCount(0);
});

test("at 360 pixels the figures wrap into two rows with nothing sideways", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await shared(page, testInfo);
  await expect(page.locator("#share-stats .stats")).toBeVisible();
  const tops = await page.locator("#share-stats .stats > div").evaluateAll((rows) => rows.map((r) => Math.round(r.getBoundingClientRect().top)));
  expect(new Set(tops).size).toBe(2);
  expect(tops[0]).toBe(tops[1]);
  expect(tops[2]).toBe(tops[3]);
  const over = await page.evaluate(() => ({ page: document.documentElement.scrollWidth - document.documentElement.clientWidth, dialog: document.getElementById("share").scrollWidth - document.getElementById("share").clientWidth }));
  expect(over.page).toBeLessThanOrEqual(0);
  expect(over.dialog).toBeLessThanOrEqual(0);
});

test("on a wide screen the four figures share one row", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "phone", "wide screens");
  await shared(page, testInfo);
  const tops = await page.locator("#share-stats .stats > div").evaluateAll((rows) => rows.map((r) => Math.round(r.getBoundingClientRect().top)));
  expect(new Set(tops).size).toBe(1);
});

test("durations and dates read exactly as written, in the device's time zone", async ({ page, browser }) => {
  await page.clock.setFixedTime(new Date(NOW));
  await setup(page);
  const listened = await page.evaluate(() => [0, 59.9, 60, 119, 3599, 3600, 4320, 7200, 7260].map(listenedText));
  expect(listened).toEqual(["under 1 min", "under 1 min", "1 min", "1 min", "59 min", "1 h", "1 h 12 min", "2 h", "2 h 1 min"]);
  const dates = await page.evaluate(() => {
    const now = new Date();
    return ["2026-12-21T14:05:00+00:00", "2025-12-21T14:05:00+00:00", "2026-01-05T00:05:00+00:00", "2026-01-05T23:59:00+00:00", "2026-12-31T23:30:00+00:00"].map((iso) => lastPlayedText(iso, now));
  });
  expect(dates).toEqual(["21 Dec, 14:05", "21 Dec 2025, 14:05", "5 Jan, 00:05", "5 Jan, 23:59", "31 Dec, 23:30"]);
  // The same instant, read in Tokyo's own time zone by the same code.
  const inTokyo = await browser.newContext({ timezoneId: "Asia/Tokyo" });
  const tokyoPage = await inTokyo.newPage();
  await tokyoPage.clock.setFixedTime(new Date(NOW));
  await signIn(tokyoPage);
  expect(await tokyoPage.evaluate(() => lastPlayedText("2026-12-21T14:05:00+00:00", new Date()))).toBe("21 Dec, 23:05");
  await inTokyo.close();
});

// New pictures for the owner to look at (desktop Chrome only): the dialog with stats, with no plays and with the error, at 360 px and wide, light and dark.
for (const scheme of ["light", "dark"]) {
  for (const [label, size] of [["360", { width: 360, height: 800 }], ["wide", { width: 1100, height: 800 }]]) {
    test(`the Share dialog pictures: ${label}, ${scheme}`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== "desktop", "one set of pictures");
      await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
      await page.setViewportSize(size);
      const shot = (state) => expect(dialog(page)).toHaveScreenshot(`share-stats-${state}-${label}-${scheme}.png`, { mask: [page.locator("#share-link")], animations: "disabled", maxDiffPixelRatio: 0.03 });   // the dialog is centred, so its text can sit half a pixel apart
      let fail = false;
      await page.route("**/share/stats", (route) => (fail ? route.abort() : route.continue()));
      const { id, name } = await shared(page, testInfo);
      await expect(page.locator("#share-stats .stats")).toBeVisible();
      await shot("stats");
      await dialog(page).getByRole("button", { name: "Close" }).click();
      fail = true;
      await press(shareButton(page), testInfo);
      await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
      await shot("error");
      await dialog(page).getByRole("button", { name: "Close" }).click();
      fail = false;
      files.server.stopSharing({ as: name });
      files.server.share(id, { as: name });
      await page.reload();
      await press(shareButton(page), testInfo);
      await expect(stats(page)).toHaveText("No plays yet.");
      await shot("no-plays");
    });
  }
}
