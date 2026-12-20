// Focus topics on the Sources screen (feature 005): suggest on demand, choose with a tap or a key, use an angle.
// Criteria: AC-005.1, AC-005.2, AC-005.4, AC-005.5 (AC-005.3 is server-side, in tests/test_topics_routes.py).
// The model is never called: the Suggest press is answered by the test, and chips come from a seeded episode.
import { expect, serverForFile, signIn, test } from "./fixtures.mjs";

const files = serverForFile();

async function press(locator, testInfo) {
  if (testInfo.project.name === "phone") await locator.tap();
  else await locator.click();
}

async function open(page, id) {
  await signIn(page);
  await page.goto(`/?episode=${id}`);
  await expect(page.getByLabel("Focus")).toBeVisible();
}

const chip = (page, label, word = "neutral") => page.getByRole("button", { name: `${label}, ${word}` });

test("pressing Suggest topics shows the working banner, then chips and angles", async ({ page }) => {
  const id = files.server.seedTopics({ topics: "none" });
  await open(page, id);
  await expect(page.locator(".topic")).toHaveCount(0);
  const suggest = page.getByRole("button", { name: "Suggest topics" });
  await expect(suggest).toBeEnabled();

  const real = await (await page.request.get(`/api/episodes/${id}`)).json();
  const items = ["Pricing", "Security", "Timing"].map((label, n) => ({ id: `t${n + 1}`, label, about: `About ${label}.`, sources: ["s1"], source_titles: ["Newsletter"], size: "major", choice: "" }));
  let asked = null;
  let polls = 0;
  await page.route(`**/api/episodes/${id}/topics`, async (route) => {
    asked = route.request().postDataJSON();
    await route.fulfill({ status: 202, json: { ...real, status: "scripting", work: "topics", message: "Finding topics." } });
  });
  await page.route(`**/api/episodes/${id}`, async (route) => {
    if (route.request().method() !== "GET" || !asked) return route.fallback();
    polls += 1;
    await route.fulfill({ json: { ...real, status: "ready", work: "", message: "Found 3 topics.", topics: { items, angles: ["What changed?", "Who pays?"] } } });
  });

  await press(suggest, test.info());
  await expect(page.locator("#banner")).toContainText("Finding topics");
  await expect(page.locator("#banner").getByRole("button", { name: "Stop" })).toBeVisible();
  await expect(page.locator(".topic")).toHaveCount(3);
  expect(asked.model).toBeTruthy();
  expect(polls).toBeGreaterThan(0);
  await expect(page.locator(".angle")).toHaveText(["What changed?", "Who pays?"]);
  await expect(page.getByRole("button", { name: "Suggest again" })).toBeVisible();
  await expect(page.locator("#banner .banner")).toHaveCount(0);
  await expect(page.locator("#toast")).toHaveText("Found 3 topics.");
});

test("a failed suggestion shows the usual banner and keeps the Focus box", async ({ page }) => {
  const id = files.server.seedTopics({ topics: "none" });
  await open(page, id);
  const real = await (await page.request.get(`/api/episodes/${id}`)).json();
  const message = "Couldn't find topics in these sources. Try again, or type a focus.";
  let asked = false;
  await page.route(`**/api/episodes/${id}/topics`, async (route) => {
    asked = true;
    await route.fulfill({ status: 202, json: { ...real, status: "scripting", work: "topics", message: "Finding topics." } });
  });
  await page.route(`**/api/episodes/${id}`, async (route) => {
    if (route.request().method() !== "GET" || !asked) return route.fallback();
    await route.fulfill({ json: { ...real, status: "ready", work: "", error: message } });
  });
  await page.getByLabel("Focus").fill("Keep this");
  await press(page.getByRole("button", { name: "Suggest topics" }), test.info());
  await expect(page.locator("#banner .banner.bad")).toContainText(message);
  await expect(page.getByLabel("Focus")).toHaveValue("Keep this");
  await expect(page.locator(".topic")).toHaveCount(0);
});

test("with no source that has text, Suggest is disabled and says why", async ({ page }) => {
  const id = files.server.seedTopics({ topics: "none", noText: true });
  await open(page, id);
  await page.getByLabel("Use Memo").uncheck();
  const suggest = page.getByRole("button", { name: "Suggest topics" });
  await expect(suggest).toBeDisabled();
  await expect(suggest).toHaveAttribute("title", "Tick a source with text first.");
});

test("a tap cycles a chip: neutral, More, Leave out, neutral, with a mark and a struck label", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  const pricing = chip(page, "Pricing");
  await expect(pricing).toBeVisible();
  await press(pricing, testInfo);
  await expect(chip(page, "Pricing", "more")).toContainText("+");
  await press(chip(page, "Pricing", "more"), testInfo);
  const out = chip(page, "Pricing", "leave out");
  await expect(out).toContainText("\u2212");
  await expect(out.locator(".label")).toHaveCSS("text-decoration-line", "line-through");
  await press(out, testInfo);
  await expect(chip(page, "Pricing", "neutral")).toBeVisible();
});

test("on a desktop, Tab then Enter and Space cycle a chip", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "phone", "keyboard only");
  const id = files.server.seedTopics();
  await open(page, id);
  const first = page.locator(".topic").first();
  await first.focus();
  await expect(first).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(chip(page, "Pricing", "more")).toBeFocused();
  await page.keyboard.press("Space");
  await expect(chip(page, "Pricing", "leave out")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(chip(page, "Security")).toBeFocused();
});

test("a choice is saved and survives a reload", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  await press(chip(page, "Security"), testInfo);
  await expect(chip(page, "Security", "more")).toBeVisible();
  await expect.poll(async () => {
    const view = await (await page.request.get(`/api/episodes/${id}`)).json();
    return view.topics.items.find((t) => t.label === "Security").choice;
  }).toBe("more");
  await page.reload();
  await expect(chip(page, "Security", "more")).toBeVisible();
});

test("a choice that fails to save goes back and shows the error", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  await page.route(`**/api/episodes/${id}/topics`, (route) => (route.request().method() === "PUT" ? route.fulfill({ status: 500, json: { error: "That did not save." } }) : route.fallback()));
  await press(chip(page, "Timing"), testInfo);
  await expect(page.locator("#toast")).toContainText("That did not save.");
  await expect(chip(page, "Timing", "neutral")).toBeVisible();
});

test("the hint line says what a topic covers and where it comes from", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  const hint = page.locator(".topic-hint");
  await expect(hint).toHaveAttribute("aria-live", "polite");
  await press(chip(page, "Costs"), testInfo);
  await expect(hint).toContainText("What it covers.");
  await expect(hint).toContainText("Newsletter, Memo");
});

test("chips are at least 44 by 44, wrap, and never scroll sideways at 360 pixels", async ({ page }) => {
  const id = files.server.seedTopics();
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page, id);
  const sizes = await page.locator(".topic, .angle, .focus-head .quiet").evaluateAll((els) => els.map((el) => { const r = el.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }));
  expect(sizes.length).toBeGreaterThan(6);
  for (const [w, h] of sizes) {
    expect(w).toBeGreaterThanOrEqual(44);
    expect(h).toBeGreaterThanOrEqual(44);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("an angle goes into an empty Focus, then onto a new line, and is saved", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  const focus = page.getByLabel("Focus");
  await press(page.getByRole("button", { name: "What changed?" }), testInfo);
  await expect(focus).toHaveValue("What changed?");
  await press(page.getByRole("button", { name: "Who pays?" }), testInfo);
  await expect(focus).toHaveValue("What changed?\nWho pays?");
  await expect.poll(async () => (await (await page.request.get(`/api/episodes/${id}`)).json()).focus).toBe("What changed?\nWho pays?");
});

test("an angle that would pass 500 characters changes nothing and says so", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  const focus = page.getByLabel("Focus");
  const long = "x".repeat(495);
  await focus.fill(long);
  await focus.blur();
  await press(page.getByRole("button", { name: "What changed?" }), testInfo);
  await expect(page.locator("#toast")).toContainText("Focus is full. Shorten it first.");
  await expect(focus).toHaveValue(long);
});

test("while the episode is working, the Suggest button, chips and angles are disabled", async ({ page }) => {
  const id = files.server.seedTopics();
  files.server.setStatus(id, "scripting");
  await open(page, id);
  await expect(page.getByRole("button", { name: "Suggest again" })).toBeDisabled();
  for (const el of await page.locator(".topic, .angle").all()) await expect(el).toBeDisabled();
  await expect(page.getByLabel("Focus")).toBeDisabled();
  files.server.setStatus(id, "ready");
});

test("markup in a label, a description or an angle shows as plain text", async ({ page }, testInfo) => {
  const id = files.server.seedTopics({ topics: "html" });
  await open(page, id);
  await expect(page.locator(".topic .label").first()).toHaveText("<b>x</b>");
  await expect(page.locator("#view .topic b, #view .angle img, #view .topics script")).toHaveCount(0);
  await expect(page.locator(".angle")).toHaveText(["<img src=x>"]);
  await press(page.locator(".topic").first(), testInfo);
  await expect(page.locator(".topic-hint")).toContainText("<script>1</script>");
});

test("unticking a source clears the topics and brings Suggest back", async ({ page }) => {
  const id = files.server.seedTopics();
  await open(page, id);
  await expect(page.locator(".topic")).toHaveCount(4);
  await page.getByLabel("Use Memo").uncheck();
  await expect(page.locator(".topic")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Suggest topics" })).toBeVisible();
  await expect(page.locator(".angle")).toHaveCount(0);
});

test("pressing Suggest from down the page brings the working banner and then the failure banner into view", async ({ page }, testInfo) => {
  const id = files.server.seedTopics({ topics: "none" });
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page, id);
  const real = await (await page.request.get(`/api/episodes/${id}`)).json();
  const message = "Couldn't find topics in these sources. Try again, or type a focus.";
  let asked = false;
  let finish = false;
  await page.route(`**/api/episodes/${id}/topics`, async (route) => {
    asked = true;
    await route.fulfill({ status: 202, json: { ...real, status: "scripting", work: "topics", message: "Finding topics." } });
  });
  await page.route(`**/api/episodes/${id}`, async (route) => {
    if (route.request().method() !== "GET" || !asked) return route.fallback();
    await route.fulfill({ json: finish ? { ...real, status: "ready", work: "", error: message } : { ...real, status: "scripting", work: "topics", message: "Finding topics." } });
  });
  const suggest = page.getByRole("button", { name: "Suggest topics" });
  await suggest.scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => scrollY)).toBeGreaterThan(0);
  await press(suggest, testInfo);
  await expect(page.locator("#banner").getByRole("button", { name: "Stop" })).toBeInViewport();
  finish = true;
  await expect(page.locator("#banner .banner.bad")).toContainText(message);
  await expect(page.locator("#banner .banner.bad")).toBeInViewport();
});

test("stopping Suggest again keeps the old topics and does not say it found any", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  const real = await (await page.request.get(`/api/episodes/${id}`)).json();
  let asked = false;
  await page.route(`**/api/episodes/${id}/topics`, async (route) => {
    asked = true;
    await route.fulfill({ status: 202, json: { ...real, status: "scripting", work: "topics", message: "Finding topics." } });
  });
  await page.route(`**/api/episodes/${id}`, async (route) => {
    if (route.request().method() !== "GET" || !asked) return route.fallback();
    await route.fulfill({ json: { ...real, status: "ready", work: "", error: "", message: "Stopped. No topics were saved." } });
  });
  await press(page.getByRole("button", { name: "Suggest again" }), testInfo);
  await expect(page.locator("#banner")).toContainText("Finding topics");
  await expect(page.locator("#banner .banner")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Suggest again" })).toBeEnabled();
  await expect(page.locator(".topic")).toHaveCount(4);
  await expect(page.locator("#toast")).toBeHidden();
});

test("Write the script waits for a chip that is still saving", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  const real = await (await page.request.get(`/api/episodes/${id}`)).json();
  const events = [];
  await page.route(`**/api/episodes/${id}/topics`, async (route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    events.push("save starts");
    await new Promise((done) => setTimeout(done, 600));
    events.push("save ends");
    await route.fallback();
  });
  await page.route(`**/api/episodes/${id}/script`, async (route) => {
    events.push("write starts");
    await route.fulfill({ status: 202, json: { ...real, status: "scripting", work: "", message: "Writing." } });
  });
  await press(chip(page, "Security"), testInfo);
  await press(page.getByRole("button", { name: "Write the script" }), testInfo);
  await expect.poll(() => events.length).toBe(3);
  expect(events).toEqual(["save starts", "save ends", "write starts"]);
});

test("two quick taps where the first save fails end up the same in the page and on the server", async ({ page }, testInfo) => {
  const id = files.server.seedTopics();
  await open(page, id);
  let puts = 0;
  await page.route(`**/api/episodes/${id}/topics`, async (route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    puts += 1;
    if (puts > 1) return route.fallback();
    await new Promise((done) => setTimeout(done, 400));
    await route.fulfill({ status: 500, json: { error: "That did not save." } });
  });
  const pricing = page.locator(".topic", { hasText: "Pricing" });
  await press(pricing, testInfo);
  await press(pricing, testInfo);
  await expect.poll(async () => (await (await page.request.get(`/api/episodes/${id}`)).json()).topics.items.find((t) => t.label === "Pricing").choice).toBe("out");
  await expect(chip(page, "Pricing", "leave out")).toBeVisible();
  expect(puts).toBe(2);
});

test("on a desktop, hovering a topic shows what it covers without changing it", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "phone", "mouse only");
  const id = files.server.seedTopics();
  await open(page, id);
  const pricing = chip(page, "Pricing");
  const rest = await pricing.evaluate((el) => getComputedStyle(el).backgroundColor);
  await page.getByRole("button", { name: "Suggest again" }).hover();
  await pricing.hover();
  await expect(page.locator(".topic-hint")).toContainText("What it covers.");
  await expect.poll(() => pricing.evaluate((el) => getComputedStyle(el).backgroundColor)).not.toBe(rest);
  await expect(chip(page, "Pricing", "neutral")).toBeVisible();
});
