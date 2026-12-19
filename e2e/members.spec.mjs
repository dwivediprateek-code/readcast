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
