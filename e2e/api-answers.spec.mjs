// An answer the page can't read is reported as that, not as a crash somewhere later (BUG-005).
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();
let id = "";

test.beforeAll(() => {
  id = files.server.seedEpisode("Tea Time");
});

test("an unreadable episode answer says so and offers the way back", async ({ page }) => {
  await signIn(page);
  await page.route(`**/api/episodes/${id}`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: '{"speed": NaN}' }));
  await page.goto(`/?episode=${id}`);
  await expect(page.locator("#view")).toContainText("Readcast sent an answer it couldn't read.");
  await expect(page.getByRole("link", { name: "Back to your episodes" })).toBeVisible();
  await expect(page.locator("#view")).not.toContainText("Cannot read properties");
});
