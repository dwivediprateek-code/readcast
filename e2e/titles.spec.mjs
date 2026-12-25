// Titles with emoji: nothing on the page may cut one in half (BUG-045).
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();

test("an emoji on the edge of the cover's title does not break the shelf or the episode", async ({ page }) => {
  const title = "a".repeat(39) + "🎧 and more";
  const id = files.server.seedRecorded({ title });
  files.server.seedEpisode("Plain One");
  await signIn(page);
  await expect(page.locator(".ep h3 a")).toHaveText(["Plain One", title]);
  await page.goto(`/?episode=${id}&tab=listen`);
  await expect(page.locator(".hero h1")).toHaveText(title);
});

test("text whose first line has an emoji at the 80th letter can be added", async ({ page }) => {
  await signIn(page);
  await page.locator(".composer textarea").fill("b".repeat(79) + "🎧 is where the first line goes on\n" + "Some words to read. ".repeat(20));
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.locator(".plan h1")).toHaveText("b".repeat(79) + "🎧");
});
