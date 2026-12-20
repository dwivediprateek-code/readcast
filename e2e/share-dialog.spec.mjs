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
