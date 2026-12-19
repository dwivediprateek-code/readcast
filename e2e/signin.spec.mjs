// AC-001.1, AC-001.2, AC-001.3 and the live part of AC-001.6, on a phone (touch) and a desktop (keyboard and mouse).
import AxeBuilder from "@axe-core/playwright";
import { PASSWORD, expect, serverForFile, startServer, submitLikeThisDevice, test } from "./fixtures.mjs";

/** Fill both fields, the way a person (or a password manager) does. */
async function fillIn(page, password = PASSWORD, username = "owner") {
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
}

const files = serverForFile();
const WRONG = "wrong horse battery";

test.describe("AC-001.1 nothing without signing in", () => {
  test("an anonymous visit shows only the sign-in form", async ({ page }) => {
    await page.goto("/?episode=x");
    await expect(page.getByRole("heading")).toHaveCount(1);
    await expect(page.locator("header, #view, #bar, #toast, .ep, audio")).toHaveCount(0);
    await expect(page.getByLabel("Username")).toBeVisible();
    await expect(page.getByLabel("Password")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
    const words = (await page.locator("body").innerText()).split(/\s+/).filter(Boolean).join(" ");
    expect(words).toBe("Readcast Username Password Show Sign in");
  });

  test("with no password set, it says how to set one and offers no form", async ({ page }) => {
    const bare = await startServer({ password: null });
    try {
      await page.goto(bare.url + "/");
      await expect(page.getByText("No password set. Run readcast set-password on the Readcast machine.")).toBeVisible();
      await expect(page.locator("form")).toBeHidden();
      await expect(page.getByRole("button", { name: "Sign in" })).toBeHidden();
    } finally {
      bare.stop();
    }
  });
});

test.describe("AC-001.2 signing in", () => {
  test("lands on the episode that was asked for and stays signed in", async ({ page }, testInfo) => {
    const id = files.server.seedEpisode("Prep Room");
    await page.goto(`/?episode=${id}&tab=script`);
    await fillIn(page);
    await submitLikeThisDevice(page, testInfo);
    await expect(page).toHaveURL(new RegExp(`episode=${id}.*tab=script|tab=script.*episode=${id}`));
    await expect(page.locator("#view")).toBeAttached();
    await expect(page.locator("form[action='/signin']")).toHaveCount(0);
    await page.reload();
    await expect(page.locator("#view")).toBeAttached();
    expect((await page.context().cookies()).find((c) => c.name === "readcast_session")?.httpOnly).toBe(true);
  });

  test("the library is the landing page when / was opened", async ({ page }, testInfo) => {
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto("/");
    await fillIn(page);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.locator("#view")).toBeAttached();
    await expect(page).toHaveURL(/\/$/);
    await page.waitForLoadState("networkidle");
    expect(errors).toEqual([]);
  });

  test("a password manager can fill it, and the field does not zoom a phone", async ({ page }) => {
    await page.goto("/");
    const field = page.getByLabel("Password");
    await expect(field).toHaveAttribute("autocomplete", "current-password");
    const user = page.getByLabel("Username");
    for (const [name, value] of [["autocomplete", "username"], ["autocapitalize", "none"], ["autocorrect", "off"], ["spellcheck", "false"]]) await expect(user).toHaveAttribute(name, value);
    expect(await user.evaluate((el) => parseFloat(getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(16);
    expect((await user.boundingBox()).height).toBeGreaterThanOrEqual(44);
    await expect(page.locator("form")).toHaveAttribute("method", "post");
    expect(await field.evaluate((el) => parseFloat(getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(16);
  });

  test("show and hide works by touch or click, and by Tab and Enter", async ({ page }, testInfo) => {
    await page.goto("/");
    const field = page.getByLabel("Password");
    const toggle = page.locator("#reveal");
    await field.fill(PASSWORD);
    await expect(field).toHaveAttribute("type", "password");
    if (testInfo.project.name === "phone") await toggle.tap();
    else await toggle.click();
    await expect(field).toHaveAttribute("type", "text");
    await expect(toggle).toHaveAttribute("aria-pressed", "true");
    await field.focus();
    await page.keyboard.press("Tab");
    await expect(toggle).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(field).toHaveAttribute("type", "password");
    const [t, f] = [await toggle.boundingBox(), await field.boundingBox()];
    expect(t.height).toBeGreaterThanOrEqual(44);
    expect(t.x - (f.x + f.width)).toBeGreaterThanOrEqual(8);
  });
});

test.describe("AC-001.3 wrong password and guessing", () => {
  test("a wrong password says so under the field and clears and focuses it", async ({ page }, testInfo) => {
    await page.goto("/?episode=abc");
    await fillIn(page, WRONG);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("That username or password isn't right.")).toBeVisible();
    await expect(page.getByLabel("Password")).toHaveValue("");
    await expect(page.getByLabel("Password")).toBeFocused();
    await expect(page).toHaveURL(/\/\?episode=abc$/);
    await fillIn(page);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.locator("#view")).toBeAttached();
  });

  test("an empty username, empty password or spaces-only password is not sent", async ({ page }, testInfo) => {
    const sent = [];
    page.on("request", (r) => r.method() === "POST" && sent.push(r.url()));
    await page.goto("/");
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("Enter your username.")).toBeVisible();
    await expect(page.getByLabel("Username")).toBeFocused();
    await page.getByLabel("Username").fill("owner");
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("Enter your password.")).toBeVisible();
    await expect(page.getByLabel("Password")).toBeFocused();
    await page.getByLabel("Password").fill("            ");
    await submitLikeThisDevice(page, testInfo);
    await page.waitForTimeout(300);
    expect(sent).toEqual([]);
    await expect(page.getByLabel("Password")).toBeFocused();
  });

  test("a wrong password or an unknown username keeps the username and focuses the password", async ({ page }, testInfo) => {
    await page.goto("/");
    await fillIn(page, WRONG, "nobody");
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("That username or password isn't right.")).toBeVisible();
    await expect(page.getByLabel("Username")).toHaveValue("nobody");
    await expect(page.getByLabel("Password")).toHaveValue("");
    await expect(page.getByLabel("Password")).toBeFocused();
  });

  test("an account added while the server runs signs in, in any case, with no restart", async ({ page }, testInfo) => {
    files.server.addAccount("kim", "kims long password");
    await page.goto("/");
    await fillIn(page, "kims long password", "  KIM ");
    await submitLikeThisDevice(page, testInfo);
    await expect(page.locator("#view")).toBeAttached();
    await expect(page.locator("form[action='/signin']")).toHaveCount(0);
  });

  test("a double tap or double Enter sends one attempt", async ({ page }) => {
    const sent = [];
    page.on("request", (r) => r.method() === "POST" && sent.push(r.url()));
    await page.goto("/");
    await fillIn(page);
    await page.locator("#go").dblclick();
    await expect(page.locator("#view")).toBeAttached();
    expect(sent.length).toBe(1);
  });

  test("the locked message counts minutes, with 1 minute in the singular", async ({ page }, testInfo) => {
    await page.goto("/");
    for (let i = 0; i < 5; i++) {
      await fillIn(page, WRONG);
      await submitLikeThisDevice(page, testInfo);
      await expect(page.getByText("That username or password isn't right.")).toBeVisible();
    }
    await fillIn(page);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("Too many tries. Try again in 15 minutes.")).toBeVisible();
    // Shape of the same page with one minute left, served with the state changed.
    const html = (await (await page.request.get("/")).text()).replace('data-state="ready"', 'data-state="locked:1"');
    await page.route("**/", (route) => route.fulfill({ status: 429, contentType: "text/html", body: html }));
    await page.goto("/");
    await expect(page.getByText("Too many tries. Try again in 1 minute.")).toBeVisible();
  });
});

test.describe("AC-001.6 a password change takes effect at once", () => {
  test("an open page is signed out by the next request, and only the new password works", async ({ page }, testInfo) => {
    await page.goto("/");
    await fillIn(page);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.locator("#view")).toBeAttached();
    files.server.setPassword("a brand new password");
    await page.reload();
    await expect(page.locator("form[action='/signin']")).toBeVisible();
    await fillIn(page);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("That username or password isn't right.")).toBeVisible();
    await fillIn(page, "a brand new password");
    await submitLikeThisDevice(page, testInfo);
    await expect(page.locator("#view")).toBeAttached();
    files.server.setPassword(PASSWORD);
  });
});

test.describe("accessibility of the sign-in page", () => {
  for (const scheme of ["light", "dark"]) {
    test(`no axe violations, ${scheme}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("/");
      const result = await new AxeBuilder({ page }).analyze();
      expect(result.violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
    });
  }
  test("no horizontal scroll, and the wrong-password state is not colour alone", async ({ page }, testInfo) => {
    await page.goto("/");
    await fillIn(page, WRONG);
    await submitLikeThisDevice(page, testInfo);
    await expect(page.getByText("That username or password isn't right.")).toBeVisible();
    const fits = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
    expect(fits).toBe(true);
    const result = await new AxeBuilder({ page }).analyze();
    expect(result.violations.map((v) => v.id)).toEqual([]);
  });
});
