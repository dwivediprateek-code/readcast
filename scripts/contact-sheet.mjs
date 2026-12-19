#!/usr/bin/env node
// Puts many screenshots into one labelled picture, so a reviewer looks at them once instead of
// opening each file (every opened picture is re-sent on every later turn of a thread).
// Needs Playwright in the project. Usage:
//   node scripts/contact-sheet.mjs --out test-results/sheet.png [--width 1200] [--cols 4] a.png b.png ...
import { readFileSync } from "node:fs";
import { basename, extname, resolve } from "node:path";

const args = process.argv.slice(2);
const take = (flag, fallback) => {
  const i = args.indexOf(flag);
  if (i < 0) return fallback;
  const [value] = args.splice(i, 2).slice(1);
  return value;
};
const out = take("--out", "test-results/contact-sheet.png");
const width = Number(take("--width", "1200"));
const cols = Number(take("--cols", "4"));
const images = args.filter((a) => /\.(png|jpe?g|webp)$/i.test(a));
if (images.length === 0) {
  console.error("contact-sheet: give one or more .png, .jpg or .webp files");
  process.exit(2);
}

let chromium;
try {
  ({ chromium } = await import("@playwright/test"));
} catch {
  ({ chromium } = await import("playwright"));
}

const mime = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp" };
const escape = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const cells = images
  .map((file) => {
    const data = readFileSync(file).toString("base64");
    const type = mime[extname(file).toLowerCase()];
    return `<figure><img src="data:${type};base64,${data}"><figcaption>${escape(basename(file))}</figcaption></figure>`;
  })
  .join("");
const html = `<!doctype html><meta charset="utf-8"><style>
  body{margin:0;padding:8px;background:#888;font:12px system-ui,sans-serif;width:${width - 16}px}
  main{display:grid;grid-template-columns:repeat(${cols},1fr);gap:8px;align-items:start}
  figure{margin:0;background:#fff;padding:4px}img{width:100%;display:block}
  figcaption{padding-top:4px;overflow-wrap:anywhere}
</style><main>${cells}</main>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width, height: 800 } });
await page.setContent(html, { waitUntil: "load" });
await page.screenshot({ path: resolve(out), fullPage: true });
await browser.close();
console.log(`contact-sheet: ${images.length} pictures in ${out}`);
