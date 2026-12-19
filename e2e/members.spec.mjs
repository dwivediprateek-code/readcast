// AC-002.5 a member sees their usage in the Account menu and a plain sentence at a limit; the owner sees neither.
import { PASSWORD, expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
let people = 0;

async function newMember(page, path = "/") {
  const name = `lim${(people += 1)}-${Date.now() % 100000}`;
  files.server.addAccount(name, PASSWORD);
  await signIn(page, path, PASSWORD, name);
  return name;
}
async function openMenu(page) {
  await page.getByRole("button", { name: "Account" }).click();
  await expect(page.getByRole("menu", { name: "Account" })).toBeVisible();
}
const press = (page, testInfo, locator) => (testInfo.project.name === "phone" ? locator.tap() : locator.click());

test.describe("AC-002.5 usage and limits", () => {
  test("a member sees what is left today in the Account menu, and it fits the screen", async ({ page }) => {
    await newMember(page);
    await openMenu(page);
    await expect(page.locator("#who-usage")).toHaveText("5 of 5 AI scripts · 20 of 20 rewrites left today · 0 of 2 GB used");
    const [menu, usage] = [await page.getByRole("menu", { name: "Account" }).boundingBox(), await page.locator("#who-usage").boundingBox()];
    expect(usage.x + usage.width).toBeLessThanOrEqual(page.viewportSize().width);
    expect(menu.x).toBeGreaterThanOrEqual(0);
  });

  test("a member's healthy episode shows no error banner", async ({ page }) => {
    const name = await newMember(page);
    const id = files.server.seedEpisode("Fine", { as: name, audio: true });
    await page.goto(`/?episode=${id}&tab=sources`);
    await expect(page.getByRole("heading", { name: "Fine" })).toBeVisible();
    await expect(page.getByText("That did not finish")).toHaveCount(0);
    await expect(page.getByText("Something went wrong")).toHaveCount(0);
  });

  test("the owner sees no usage line", async ({ page }) => {
    await signIn(page);
    await openMenu(page);
    await expect(page.locator("#who-usage")).toBeHidden();
  });

  test("at the limit, starting a script says so in one sentence and nothing is lost", async ({ page }, testInfo) => {
    const name = await newMember(page);
    const id = files.server.seedEpisode("My episode", { as: name });
    files.server.setLimits(name, { scripts: 0 });
    await page.goto(`/?episode=${id}&tab=sources`);
    await press(page, testInfo, page.getByRole("button", { name: "Write a new script" }));
    await expect(page.getByText("You've used today's 0 AI scripts. More at midnight.")).toBeVisible();
    await page.getByRole("tab", { name: "Script" }).click();
    await expect(page.getByLabel("Host, line 1")).toHaveValue("One two three.");
    await openMenu(page);
    await expect(page.locator("#who-usage")).toContainText("0 of 0 AI scripts");
  });
});

const accountKey = (page) => page.evaluate(() => document.querySelector('meta[name="readcast-account"]').content);
const signOutOf = async (page) => {
  await openMenu(page);
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page.locator("form[action='/signin']")).toBeVisible();
};
const signInAs = async (page, name, password = PASSWORD) => {
  await page.getByLabel("Username").fill(name);
  await page.getByLabel("Password").fill(password);
  await page.locator("#password").press("Enter");
  await expect(page.locator("#view")).toBeAttached();
  await expect(page.locator("#view .loading")).toHaveCount(0);
};

test.describe("shared devices: browser storage is kept per account", () => {
  test("the next person to sign in sees none of the last person's places or draft, and the theme stays", async ({ page }) => {
    const first = await newMember(page);
    files.server.addAccount("second-" + first, PASSWORD);
    const keyA = await accountKey(page);
    expect(keyA).toMatch(/^[0-9a-f]{12}$/);
    await page.evaluate(() => { store.set("positions", JSON.stringify({ abc: 42 })); localStorage.setItem("readcast-theme", "dark"); sessionStorage.setItem("readcast-held", "{}"); });
    await signOutOf(page);
    expect(await page.evaluate((key) => localStorage.getItem(`readcast-${key}-positions`), keyA)).toBeNull();
    expect(await page.evaluate(() => localStorage.getItem("readcast-theme"))).toBe("dark");
    await signInAs(page, "second-" + first);
    expect(await accountKey(page)).not.toBe(keyA);
    expect(await page.evaluate(() => store.get("positions"))).toBeNull();
    expect(await page.evaluate(() => Object.keys(sessionStorage).filter((k) => /-held$|^readcast-held$/.test(k)))).toEqual([]);
  });

  test("a draft held for one person is not carried to the next person who signs in", async ({ page }) => {
    const first = await newMember(page);
    files.server.addAccount("other-" + first, PASSWORD);
    const keyA = await accountKey(page);
    await page.evaluate((key) => sessionStorage.setItem(`readcast-${key}-held`, JSON.stringify({ episode: "0".repeat(32), draft: { turns: [] } })), keyA);
    files.server.endSessions();
    await page.reload();
    await signInAs(page, "other-" + first);
    expect(await page.evaluate(() => Object.keys(sessionStorage).filter((k) => /-held$/.test(k)))).toEqual([]);
  });

  test("the owner's old playback places move to the owner's own key once and do not come back after sign-out", async ({ page }) => {
    await page.goto("/");
    await page.evaluate(() => { localStorage.setItem("readcast-positions", JSON.stringify({ abc: 42 })); localStorage.setItem("readout-positions", JSON.stringify({ old: 1 })); });
    await signInAs(page, "owner");
    const key = await accountKey(page);
    expect(await page.evaluate((k) => localStorage.getItem(`readcast-${k}-positions`), key)).toBe(JSON.stringify({ abc: 42 }));
    expect(await page.evaluate(() => [localStorage.getItem("readcast-positions"), localStorage.getItem("readout-positions")])).toEqual([null, null]);
    await page.reload();
    expect(await page.evaluate((k) => localStorage.getItem(`readcast-${k}-positions`), key)).toBe(JSON.stringify({ abc: 42 }));
    await signOutOf(page);
    expect(await page.evaluate(() => Object.keys(localStorage).filter((k) => /positions/.test(k)))).toEqual([]);
    await signInAs(page, "owner");
    expect(await page.evaluate(() => store.get("positions"))).toBeNull();
  });

  test("a member never reads the old shared places", async ({ page }) => {
    await page.goto("/");
    await page.evaluate(() => localStorage.setItem("readcast-positions", JSON.stringify({ abc: 42 })));
    await newMember(page);
    expect(await page.evaluate(() => store.get("positions"))).toBeNull();
  });
});
