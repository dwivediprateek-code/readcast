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

test("a double click on Record starts one recording and shows no error", async ({ page }) => {
  const recorded = files.server.seedRecorded({ title: "Double Tap", seconds: 30 });
  await signIn(page);
  let posts = 0;
  await page.route(`**/api/episodes/${recorded}/render`, async (route) => {
    posts += 1;
    await new Promise((r) => setTimeout(r, 400)); // a slow start, as on a phone
    await route.fulfill({ status: 409, contentType: "application/json", body: '{"error": "stub"}' });
  });
  await page.goto(`/?episode=${recorded}&tab=script`);
  await page.getByRole("button", { name: "Record again" }).dblclick();
  await expect(page.locator("#toast")).toContainText("stub");
  expect(posts).toBe(1);
});
