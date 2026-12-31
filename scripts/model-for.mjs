#!/usr/bin/env node
// Prints the model for one kind of work, read from docs/sdd/models.md at this moment.
// Order: docs/sdd/models-local.md (this project's exceptions) > an "## Until YYYY-MM-DD" section that
// hasn't ended > the main table. Use its output for every t3_thread_launch and delegate_task.
// Usage: node scripts/model-for.mjs "Build, simple"     one row, as JSON
//        node scripts/model-for.mjs                     every row
import { existsSync, readFileSync } from "node:fs";

// SDD_TODAY=YYYY-MM-DD pretends another day, for the kit's tests.
const today = process.env.SDD_TODAY ?? new Date().toISOString().slice(0, 10);
const clean = (s) => s.replace(/`/g, "").trim();
const parseOptions = (s) => {
  const out = {};
  for (const m of clean(s).matchAll(/([a-z_]+):\s*([a-z0-9_-]+)/gi)) out[m[1]] = m[2];
  return out;
};

// Reads the tables in a file. A row needs a Work cell, then a provider instance, a model and options;
// a "Steps" column, if present, is skipped.
function rows(text, source) {
  const found = new Map();
  let header = null;
  for (const line of text.split("\n")) {
    if (!line.startsWith("|")) {
      header = null;
      continue;
    }
    const cells = line
      .split("|")
      .slice(1, -1)
      .map((c) => c.trim());
    if (cells.every((c) => /^-+$/.test(c))) continue;
    if (!header) {
      header = cells.map((c) => c.toLowerCase());
      continue;
    }
    const at = (name) => header.findIndex((h) => h.startsWith(name));
    const [w, p, m, o] = [at("work"), at("provider"), at("model"), at("options")];
    if (w < 0 || p < 0 || m < 0) continue;
    found.set(clean(cells[w]), {
      work: clean(cells[w]),
      instanceId: clean(cells[p]),
      model: clean(cells[m]),
      options: o >= 0 ? parseOptions(cells[o] ?? "") : {},
      source,
    });
  }
  return found;
}

const file = "docs/sdd/models.md";
if (!existsSync(file)) {
  console.error(`model-for: ${file} is missing`);
  process.exit(2);
}
const text = readFileSync(file, "utf8");
const sections = text.split(/^(?=## )/m);
const result = new Map();
for (const s of sections)
  if (!/^## Until \d{4}-\d{2}-\d{2}/.test(s)) for (const [k, v] of rows(s, file)) if (!result.has(k)) result.set(k, v);
for (const s of sections) {
  const until = s.match(/^## Until (\d{4}-\d{2}-\d{2})/)?.[1];
  if (until && today < until) for (const [k, v] of rows(s, `${file} (until ${until})`)) result.set(k, v);
}
const local = "docs/sdd/models-local.md";
if (existsSync(local)) for (const [k, v] of rows(readFileSync(local, "utf8"), local)) result.set(k, v);
// The backups table has no model column of its own, so it never lands here; read it in models.md.

const want = process.argv[2];
if (!want) {
  console.log(JSON.stringify([...result.values()], null, 1));
  process.exit(0);
}
const hit = [...result.values()].find((r) => r.work.toLowerCase() === want.toLowerCase());
if (!hit) {
  console.error(`model-for: no row "${want}". Rows: ${[...result.keys()].join("; ")}`);
  process.exit(1);
}
console.log(JSON.stringify(hit));
