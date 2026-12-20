// AC-001.4 sign out and expired sessions, AC-001.5 the private feed, and the in-page part of AC-001.6.
import AxeBuilder from "@axe-core/playwright";
import { PASSWORD, expect, serverForFile, signIn, test } from "./fixtures.mjs";

const NEW = "a brand new password";
const WRONG = "wrong horse battery";
let people = 0;

const files = serverForFile();
const SIGN_IN = "form[action='/signin']";
const NOTICE = "You were signed out. Sign in again to keep working.";

async function openMenu(page) {
  await page.getByRole("button", { name: "Account" }).click();
  await expect(page.getByRole("menu", { name: "Account" })).toBeVisible();
}
async function openFeed(page) {
  await openMenu(page);
  await page.getByRole("menuitem", { name: "Podcast feed" }).click();
  await expect(page.getByRole("dialog", { name: "Podcast feed" })).toBeVisible();
}
async function openPassword(page) {
  await openMenu(page);
  await page.getByRole("menuitem", { name: "Change password" }).click();
  await expect(page.getByRole("dialog", { name: "Change password" })).toBeVisible();
}
const dialog = (page) => page.getByRole("dialog", { name: "Change password" });
async function fillPasswords(page, current, next, again = next) {
  await dialog(page).getByLabel("Current password").fill(current);
  await dialog(page).getByLabel("New password", { exact: true }).fill(next);
  await dialog(page).getByLabel("New password again").fill(again);
}
/** Submit the way this device does: a tap on the phone, Enter on the desktop. */
async function submitPassword(page, testInfo) {
  if (testInfo.project.name === "phone") await page.locator("#password-go").tap();
  else await dialog(page).getByLabel("New password again").press("Enter");
}
/** A member nobody else uses, signed in on this page. */
async function newMember(page, path = "/") {
  const name = `pat${(people += 1)}-${Date.now() % 100000}`;
  files.server.addAccount(name, PASSWORD);
  await signIn(page, path, PASSWORD, name);
  return name;
}
const turn = (page) => page.getByLabel("Host, line 1");

test.describe("the account menu", () => {
  test("one menu button holds Podcast feed, Change password and Sign out, and the old RSS link is gone", async ({ page }) => {
    await signIn(page);
    await expect(page.getByRole("link", { name: "RSS feed" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Account" })).toHaveCount(1);
    await openMenu(page);
    await expect(page.getByRole("menuitem")).toHaveText(["Podcast feed", "Change password", "Sign out"]);
    expect((await page.getByRole("menuitem").first().boundingBox()).height).toBeGreaterThanOrEqual(44);
    const [list, row] = [await page.getByRole("menu", { name: "Account" }).boundingBox(), await page.getByRole("menuitem").first().boundingBox()];
    expect(row.width).toBeGreaterThanOrEqual(list.width - 2);   // the whole row is a tap target, not just its label
    expect(list.x).toBeGreaterThanOrEqual(0);
    await page.keyboard.press("Escape");
    for (const name of ["Account", "Auto"]) expect((await page.getByRole("button", { name: new RegExp(name) }).boundingBox()).height).toBeGreaterThanOrEqual(44);
    const [a, b] = [await page.locator("#account").boundingBox(), await page.locator("#theme").boundingBox()];
    expect(b.x - (a.x + a.width)).toBeGreaterThanOrEqual(8);
    await openMenu(page);
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Change password" })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Sign out" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toBeHidden();
    await expect(page.getByRole("button", { name: "Account" })).toBeFocused();
  });

  test("a browser that does not focus a pressed button (Safari, iPhone) still gets Sign out and Change password", async ({ page }) => {
    await signIn(page);
    // Safari lets go of focus when a button is pressed instead of moving it to the button. Do the same here.
    await page.evaluate(() => document.addEventListener("mousedown", () => document.activeElement && document.activeElement.blur(), true));
    await openMenu(page);
    await page.getByRole("menuitem", { name: "Change password" }).click();
    await expect(page.locator("#password")).toBeVisible();
    await page.keyboard.press("Escape");
    await openMenu(page);
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page.locator(SIGN_IN)).toBeVisible();
  });
});

test.describe("who is signed in", () => {
  test("the menu names the owner and shows no privacy note", async ({ page }) => {
    await signIn(page);
    await openMenu(page);
    await expect(page.locator("#who-name")).toHaveText("owner");
    await expect(page.locator("#who-note")).toBeHidden();
  });

  test("the menu names a member, shows the privacy note, and fits the screen", async ({ page }) => {
    const name = await newMember(page);
    await openMenu(page);
    await expect(page.locator("#who-name")).toHaveText(name);
    await expect(page.locator("#who-note")).toBeVisible();
    const box = await page.getByRole("menu", { name: "Account" }).boundingBox();
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize().width);
  });

  test("a member sees only their own shelf", async ({ page }) => {
    files.server.seedEpisode("Owners private");
    await newMember(page);
    await expect(page.getByText("Owners private")).toHaveCount(0);
  });
});

test.describe("changing your own password", () => {
  test("success: a message, this device stays in, the person's other device is signed out, someone else's is not", async ({ page, browser }, testInfo) => {
    const name = await newMember(page);
    const other = await browser.newContext();
    await other.setExtraHTTPHeaders({ "CF-Connecting-IP": "198.51.100.250" });
    const there = await other.newPage();
    await signIn(there, "/", PASSWORD, name);
    const owner = await browser.newContext();
    await owner.setExtraHTTPHeaders({ "CF-Connecting-IP": "198.51.100.251" });
    const owners = await owner.newPage();
    await signIn(owners);
    await openPassword(page);
    await fillPasswords(page, PASSWORD, NEW);
    await submitPassword(page, testInfo);
    await expect(page.getByRole("status").filter({ hasText: "Password changed. Your other devices are signed out." })).toBeVisible();
    await page.keyboard.press("Escape");
    await page.reload();
    await expect(page.locator("#view")).toBeAttached();
    await there.reload();
    await expect(there.locator(SIGN_IN)).toBeVisible();
    await owners.reload();
    await expect(owners.locator("#view")).toBeAttached();
    await there.getByLabel("Username").fill(name);
    await there.getByLabel("Password").fill(NEW);
    await there.locator("#password").press("Enter");
    await expect(there.locator("#view")).toBeAttached();
    await other.close();
    await owner.close();
  });

  test("a keyboard does it all, and Escape gives focus back to the Account button", async ({ page }) => {
    await newMember(page);
    await openMenu(page);
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(dialog(page)).toBeVisible();
    await expect(dialog(page).getByLabel("Current password")).toBeFocused();
    await page.keyboard.type(PASSWORD);
    await page.keyboard.press("Tab");
    await page.keyboard.type(NEW);
    await page.keyboard.press("Tab");
    await page.keyboard.type(NEW);
    await page.keyboard.press("Enter");
    await expect(page.getByText("Password changed.")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog(page)).toBeHidden();
    await expect(page.getByRole("button", { name: "Account" })).toBeFocused();
  });

  test("a mismatch, a bad new password and an empty current password are caught before anything is sent", async ({ page }, testInfo) => {
    const sent = [];
    page.on("request", (r) => r.url().includes("/api/account/password") && sent.push(r.url()));
    await newMember(page);
    await openPassword(page);
    await submitPassword(page, testInfo);
    await expect(page.getByText("Enter your current password.")).toBeVisible();
    await expect(dialog(page).getByLabel("Current password")).toBeFocused();
    await fillPasswords(page, PASSWORD, NEW, NEW + "x");
    await submitPassword(page, testInfo);
    await expect(page.getByText("The two new passwords don't match.")).toBeVisible();
    await expect(dialog(page).getByLabel("New password again")).toBeFocused();
    const LENGTH = "The new password must be 8 to 1,024 characters.";
    const SPACES = "The password can't be only spaces.";
    const newField = dialog(page).getByLabel("New password", { exact: true });
    for (const [bad, message] of [["", LENGTH], ["a".repeat(7), LENGTH], ["   ", LENGTH], ["a".repeat(1025), LENGTH], [" ".repeat(8), SPACES]]) {
      await dialog(page).getByLabel("New password again").focus();
      await fillPasswords(page, PASSWORD, bad);
      await submitPassword(page, testInfo);
      await expect(page.locator("#password-status")).toHaveText(message);
      await expect(newField).toBeFocused();
    }
    expect(sent).toEqual([]);
  });

  test("the hint says 8 to 1,024 and an 8-character password changes, signs out and signs in again", async ({ page }, testInfo) => {
    const name = await newMember(page);
    await openPassword(page);
    await expect(dialog(page).getByText("8 to 1,024 characters. Your other devices will be signed out.")).toBeVisible();
    await fillPasswords(page, PASSWORD, "abcd1234");
    await submitPassword(page, testInfo);
    await expect(page.getByRole("status").filter({ hasText: "Password changed. Your other devices are signed out." })).toBeVisible();
    await page.keyboard.press("Escape");
    await openMenu(page);
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page.locator(SIGN_IN)).toBeVisible();
    await page.getByLabel("Username").fill(name);
    await page.getByLabel("Password").fill("abcd1234");
    await page.locator("#password").press("Enter");
    await expect(page.locator("#view")).toBeAttached();
  });

  test("the hidden username a password manager needs survives opening the dialog", async ({ page }) => {
    const name = await newMember(page);
    await openPassword(page);
    await expect(page.locator("#password-user")).toHaveValue(name);
  });

  test("Show passwords reveals all three fields, and closing hides them again", async ({ page }) => {
    await newMember(page);
    await openPassword(page);
    await fillPasswords(page, PASSWORD, NEW);
    await dialog(page).getByRole("button", { name: "Show passwords" }).click();
    for (const label of ["Current password", "New password again"]) await expect(dialog(page).getByLabel(label)).toHaveAttribute("type", "text");
    await page.keyboard.press("Escape");
    await openPassword(page);
    await expect(dialog(page).getByLabel("Current password")).toHaveAttribute("type", "password");
    await expect(dialog(page).getByLabel("Current password")).toHaveValue("");
  });

  test("a wrong current password says so, keeps the new ones, and stays signed in", async ({ page }, testInfo) => {
    await newMember(page);
    await openPassword(page);
    await fillPasswords(page, WRONG, NEW);
    await submitPassword(page, testInfo);
    await expect(page.getByText("Your current password isn't right.")).toBeVisible();
    await expect(dialog(page).getByLabel("Current password")).toBeFocused();
    await expect(dialog(page).getByLabel("New password", { exact: true })).toHaveValue(NEW);
    await page.keyboard.press("Escape");
    await page.reload();
    await expect(page.locator("#view")).toBeAttached();
  });

  test("a blocked address is told how long to wait, and stays signed in", async ({ page }, testInfo) => {
    await newMember(page);
    await openPassword(page);
    for (let i = 0; i < 5; i++) {
      await fillPasswords(page, WRONG, NEW);
      await submitPassword(page, testInfo);
      await expect(page.getByText("Your current password isn't right.")).toBeVisible();
      await dialog(page).getByLabel("Current password").fill("");
      await page.evaluate(() => { document.getElementById("password-status").textContent = ""; });
    }
    await fillPasswords(page, PASSWORD, NEW);
    await submitPassword(page, testInfo);
    await expect(page.getByText("Too many tries. Try again in 15 minutes.")).toBeVisible();
    await page.keyboard.press("Escape");
    await page.reload();
    await expect(page.locator("#view")).toBeAttached();
  });
});

test.describe("AC-001.5 the private feed", () => {
  test("the dialog shows the full link, and Copy works by tap and by click", async ({ page, context }, testInfo) => {
    await context.addInitScript(() => {
      Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async (text) => { window.__copied = text; } } });
    });
    await signIn(page);
    await openFeed(page);
    const link = page.getByLabel("Private feed link");
    const origin = new URL(page.url()).origin;
    await expect(link).toHaveValue(new RegExp(`^${origin}/feed/[A-Za-z0-9_-]{40,}/podcast\\.xml$`));
    await expect(page.getByText("Anyone with this link can listen.")).toBeVisible();
    for (const box of [page.locator("#feed-close"), page.locator("#feed-reset"), page.locator("#feed-copy"), link]) expect((await box.boundingBox()).height).toBeGreaterThanOrEqual(44);
    if (testInfo.project.name === "phone") await page.getByRole("button", { name: "Copy" }).tap();
    else await page.getByRole("button", { name: "Copy" }).click();
    await expect(page.getByText("Copied.")).toBeVisible();
    expect(await page.evaluate(() => window.__copied)).toBe(await link.inputValue());
    // the link itself works without signing in
    const anonymous = await page.context().browser().newContext();
    expect((await anonymous.request.get(await link.inputValue())).status()).toBe(200);
    await anonymous.close();
  });

  test("when copying is not allowed, the link is selected instead, with a hint for this device", async ({ page, context }, testInfo) => {
    await context.addInitScript(() => Object.defineProperty(navigator, "clipboard", { configurable: true, value: undefined }));
    await signIn(page);
    await openFeed(page);
    await page.getByRole("button", { name: "Copy" }).click();
    const picked = await page.getByLabel("Private feed link").evaluate((el) => el.value.slice(el.selectionStart, el.selectionEnd) === el.value && el.value.length > 40);
    expect(picked).toBe(true);
    const hint = testInfo.project.name === "phone" ? /Tap Copy in the menu that appears/ : /Press Ctrl\+C/;
    await expect(page.getByRole("status").filter({ hasText: "Link selected." })).toContainText(hint);
  });

  test("Reset link asks first, then the old link and its episode links stop working", async ({ page }, testInfo) => {
    files.server.seedEpisode("Heard", { audio: true });
    await signIn(page);
    await openFeed(page);
    const link = page.getByLabel("Private feed link");
    const old = await link.inputValue();
    const oldAudio = (await (await page.request.get(old)).text()).match(/url="([^"]+\/audio)"/)[1];
    expect((await page.request.get(oldAudio)).status()).toBe(200);
    const press = (name) => (testInfo.project.name === "phone" ? page.getByRole("button", { name, exact: true }).tap() : page.getByRole("button", { name, exact: true }).click());
    await press("Reset link");
    await expect(page.getByText("Reset the link?")).toBeVisible();
    await press("Keep link");
    await expect(link).toHaveValue(old);
    await press("Reset link");
    await page.locator("#feed-sure").click();
    await expect(page.getByText("New link ready.")).toBeVisible();
    const fresh = await link.inputValue();
    expect(fresh).not.toBe(old);
    expect((await page.request.get(old)).status()).toBe(404);
    expect((await page.request.get(oldAudio)).status()).toBe(404);
    expect((await page.request.get(fresh)).status()).toBe(200);
  });
});

test.describe("AC-001.4 signing out", () => {
  test("Sign out with an unsaved edit: no prompt, playback stops, lock screen cleared, sign-in appears", async ({ page }) => {
    const id = files.server.seedEpisode("Heard", { audio: true });
    const prompts = [];
    page.on("dialog", async (dialog) => { prompts.push(dialog.type()); await dialog.dismiss(); });
    await signIn(page, `/?episode=${id}&tab=listen`);
    await page.getByRole("button", { name: /^Play Heard/ }).first().click();
    expect(await page.evaluate(() => navigator.mediaSession.metadata?.title)).toBe("Heard");
    await page.getByRole("tab", { name: "Script" }).click();
    await page.route(/\/script$/, (route) => (route.request().method() === "PUT" ? route.abort() : route.continue()));
    await turn(page).fill("An edit that was never saved.");
    let seen;
    await page.route("**/signout", async (route) => {
      seen = await page.evaluate(() => ({ meta: navigator.mediaSession.metadata, title: document.title, src: document.getElementById("player").getAttribute("src"), paused: document.getElementById("player").paused }));
      await route.continue();
    });
    await openMenu(page);
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page.locator(SIGN_IN)).toBeVisible();
    expect(seen).toEqual({ meta: null, title: "Readcast", src: null, paused: true });
    expect(prompts).toEqual([]);
    await expect(page.getByText(NOTICE)).toHaveCount(0);
    await expect(page).toHaveURL(/\/$/);
    // nothing of the edit comes back after signing in again
    await signIn(page, `/?episode=${id}&tab=script`);
    await expect(turn(page)).toHaveValue("One two three.");
  });

  test("another tab of that session shows sign-in on its next action", async ({ context, page }) => {
    const id = files.server.seedEpisode("Two tabs");
    await signIn(page, `/?episode=${id}&tab=script`);
    const other = await context.newPage();
    await other.goto(`/?episode=${id}&tab=script`);
    await expect(turn(other)).toBeVisible();
    await openMenu(page);
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page.locator(SIGN_IN)).toBeVisible();
    await turn(other).fill("Typed after the session ended.");   // the autosave is the next action
    await expect(other.locator(SIGN_IN)).toBeVisible();
  });

  test("a background check and a voice preview also find the signed-out state", async ({ context, page }) => {
    await signIn(page);
    const checks = await context.newPage();
    const previews = await context.newPage();
    await checks.goto("/");
    await previews.goto("/");
    await expect(checks.locator("#view")).toBeAttached();
    files.server.endSessions();
    await checks.evaluate(() => api("/api/episodes").catch(() => {}));
    await expect(checks.locator(SIGN_IN)).toBeVisible();
    await previews.evaluate(() => request("/api/preview-voice", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => {}));
    await expect(previews.locator(SIGN_IN)).toBeVisible();
  });

  test("expiry mid-edit keeps the edit, says so, and saves it after signing back in", async ({ page }) => {
    const prompts = [];
    page.on("dialog", async (dialog) => { prompts.push(dialog.type()); await dialog.dismiss(); });
    const id = files.server.seedEpisode("Mid edit");
    await signIn(page, `/?episode=${id}&tab=script`);
    files.server.endSessions();
    await turn(page).fill("Kept through the sign-in.");
    await expect(page.locator(SIGN_IN)).toBeVisible();
    expect(prompts).toEqual([]);   // a reload because of sign-out must never ask "leave site?"
    await expect(page.getByText(NOTICE)).toBeVisible();
    await page.getByLabel("Username").fill("owner");
    await page.getByLabel("Password").fill(PASSWORD);
    await page.locator("#password").press("Enter");
    await expect(page).toHaveURL(new RegExp(`episode=${id}`));
    await expect(turn(page)).toHaveValue("Kept through the sign-in.");
    await expect.poll(async () => (await (await page.request.get(`/api/episodes/${id}`)).json()).script.turns[0].text).toBe("Kept through the sign-in.");
  });

  test("Play and Download on a signed-out Listen tab show sign-in, not a failure", async ({ context, page }) => {
    const id = files.server.seedEpisode("Listen out", { audio: true });
    await signIn(page, `/?episode=${id}&tab=listen`);
    const second = await context.newPage();
    await second.goto(`/?episode=${id}&tab=listen`);
    await expect(second.getByRole("link", { name: "Download" })).toBeVisible();
    files.server.endSessions();
    await page.getByRole("button", { name: /^Play Listen out/ }).first().click();
    await expect(page.locator(SIGN_IN)).toBeVisible();
    await second.getByRole("link", { name: "Download" }).click();
    await expect(second.locator(SIGN_IN)).toBeVisible();
  });
});

test.describe("AC-001.6 a password change, seen from an open page", () => {
  test("the next action in the page shows sign-in", async ({ page }) => {
    const id = files.server.seedEpisode("Changed");
    await signIn(page, `/?episode=${id}&tab=script`);
    files.server.setPassword("a brand new password");
    await turn(page).fill("Typed after the password changed.");
    await expect(page.locator(SIGN_IN)).toBeVisible();
    files.server.setPassword(PASSWORD);
  });
});

test.describe("accessibility of the menu and the feed dialog", () => {
  for (const scheme of ["light", "dark"]) {
    test(`no axe violations, ${scheme}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await signIn(page);
      await openMenu(page);
      expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
      await page.getByRole("menuitem", { name: "Podcast feed" }).click();
      await expect(page.getByRole("dialog", { name: "Podcast feed" })).toBeVisible();
      expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Account" })).toBeFocused();
      await openPassword(page);
      expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Account" })).toBeFocused();
    });
  }
});
