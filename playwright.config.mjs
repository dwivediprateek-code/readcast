// Browser tests for Readcast: desktop Chrome and desktop Safari (WebKit), keyboard and mouse, and a phone (iPhone 13, WebKit, touch).
// One Readcast server per test file, started by e2e/fixtures.mjs with its own temp folders.
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.spec.mjs",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 30_000,
  reporter: [["line"]],
  outputDir: "test-results/playwright",
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "desktop-safari", use: { ...devices["Desktop Safari"] } },
    { name: "phone", use: { ...devices["iPhone 13"] } },
  ],
});
