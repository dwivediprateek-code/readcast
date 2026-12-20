// The Listen view as it is today: a safety net for moving its player and read-along code into listen.js (003 task 1).
// It checks what a person sees and does, not how the code is arranged, and never relies on the browser decoding the MP3.
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
let id = "";

test.beforeAll(() => {
  id = files.server.seedRecorded({ title: "Tea Time", seconds: 60 });
});

/** A tap on the phone, a click elsewhere. */
async function press(locator, testInfo) {
  if (testInfo.project.name === "phone") await locator.tap();
  else await locator.click();
}

async function open(page) {
  // Remember every call to play() and pause(), so the keys can be checked even where the fixture's MP3 will not play.
  await page.addInitScript(() => {
    window.__calls = [];
    for (const name of ["play", "pause"]) {
      const real = HTMLMediaElement.prototype[name];
      HTMLMediaElement.prototype[name] = function (...args) {
        window.__calls.push(name);
        return real.apply(this, args);
      };
    }
  });
  await signIn(page);
  await page.goto(`/?episode=${id}&tab=listen`);
  await expect(page.locator("#view .words .w").first()).toBeVisible();
  await expect(page.locator("#view .words[data-mark='both']")).toBeAttached(); // word times have arrived
}

const position = async (page) => Number(await page.locator("#view .strip.grand").getAttribute("aria-valuenow"));
const calls = (page) => page.evaluate(() => window.__calls.slice());
const holdStill = (page) => page.evaluate(() => document.getElementById("player").pause());

test("the transcript shows both speakers by name and the chapters", async ({ page }) => {
  await open(page);
  await expect(page.locator("#view .said .who").filter({ hasText: "Ada" }).first()).toBeVisible();
  await expect(page.locator("#view .said .who").filter({ hasText: "Ben" }).first()).toBeVisible();
  await expect(page.locator("#view .contents .list button")).toHaveText([/Open/, /Close/]);
  await expect(page.locator("#view h1")).toHaveText("Tea Time");
});

test("clicking or tapping a word moves the position and the highlight", async ({ page }, testInfo) => {
  await open(page);
  await press(page.locator("#view .words .w", { hasText: /^Let$/ }), testInfo); // first word of the third turn, at 30 s
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(30);
  await expect(page.locator("#view .words .s.now")).toContainText("Let us wrap up with one last thought.");
  await expect(page.locator("#view .mark-word")).toBeVisible();
  await holdStill(page);
  await press(page.locator("#view .words .w", { hasText: /^Thanks$/ }), testInfo); // second turn, at 15 s
  await expect.poll(async () => (await position(page)) < 30).toBe(true);
  await expect(page.locator("#view .words .s.now")).toContainText("Thanks for having me");
});

test("a chapter button jumps to its chapter", async ({ page }, testInfo) => {
  await open(page);
  await press(page.locator("#view .contents .list button").nth(1), testInfo);
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(30);
  await expect(page.locator("#view .contents .list button").nth(1)).toHaveClass(/on/);
});

test("Space plays and pauses, the arrows move 15 seconds", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "phone", "keys are for the desktop");
  await open(page);
  const play = page.locator("#view .play.big");
  await expect(play).toHaveAttribute("aria-label", "Play Tea Time");
  await page.keyboard.press("Space");
  expect(await calls(page)).toContain("play");
  const playing = await page.evaluate(() => !document.getElementById("player").paused);
  if (playing) {
    await expect(play).toHaveAttribute("aria-label", "Pause Tea Time");
    await page.keyboard.press("Space");
    expect(await calls(page)).toContain("pause");
    await expect(play).toHaveAttribute("aria-label", "Play Tea Time");
  }
  await holdStill(page);
  await page.locator("#view .words .w", { hasText: /^Let$/ }).click();
  await holdStill(page);
  const before = await position(page);
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => position(page)).toBeLessThanOrEqual(before - 14);
  const back = await position(page);
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => position(page)).toBeGreaterThanOrEqual(back + 14);
});

test("the skip buttons move 15 seconds", async ({ page }, testInfo) => {
  await open(page);
  await press(page.locator("#view .words .w", { hasText: /^Let$/ }), testInfo);
  await holdStill(page);
  const before = await position(page);
  await press(page.getByRole("button", { name: "Back 15 seconds" }).first(), testInfo);
  await expect.poll(() => position(page)).toBeLessThanOrEqual(before - 14);
});

test("the speed button cycles through the speeds and back", async ({ page }, testInfo) => {
  await open(page);
  const rate = page.locator("#view .rate");
  await expect(rate).toHaveText("1×");
  for (const next of ["1.25×", "1.5×", "1.75×", "2×", "1×"]) {
    await press(rate, testInfo);
    await expect(rate).toHaveText(next);
  }
});

test("the highlight picker switches how the place is marked", async ({ page }) => {
  await open(page);
  const words = page.locator("#view .words");
  await page.getByLabel("Highlight").selectOption("sentence");
  await expect(words).toHaveAttribute("data-mark", "sentence");
  await page.getByLabel("Highlight").selectOption("word");
  await expect(words).toHaveAttribute("data-mark", "word");
  await page.getByLabel("Highlight").selectOption("both");
  await expect(words).toHaveAttribute("data-mark", "both");
});
