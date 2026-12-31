#!/usr/bin/env node
// Prints the model for one kind of work, read from docs/sdd/models.md at this moment.
// Order: docs/sdd/models-local.md (this project's exceptions) > an "## Until YYYY-MM-DD" section that
// hasn't ended > the main table. Use its output for every t3_thread_launch and delegate_task.
// Usage: node scripts/model-for.mjs "Build, simple"     one row, as JSON
//        node scripts/model-for.mjs                     every row
//        node scripts/model-for.mjs "Build, simple" --backup     what to use when that model fails
// Backups come from the "## Backups" section. A row there names a model, or another row (the "X" row).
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
    found.set(clean(cells[w]).toLowerCase(), {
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
const split = (text) => text.split(/^(?=## )/m);
const isBackups = (s) => /^## Backups/.test(s);
const sections = split(readFileSync(file, "utf8"));
const result = new Map();
const backups = new Map();
for (const s of sections) {
  if (/^## Until \d{4}-\d{2}-\d{2}/.test(s)) continue;
  const into = isBackups(s) ? backups : result;
  for (const [k, v] of rows(s, file)) if (!into.has(k)) into.set(k, v);
}
for (const s of sections) {
  const until = s.match(/^## Until (\d{4}-\d{2}-\d{2})/)?.[1];
  if (until && today < until) for (const [k, v] of rows(s, `${file} (until ${until})`)) result.set(k, v);
}
const local = "docs/sdd/models-local.md";
if (existsSync(local))
  for (const s of split(readFileSync(local, "utf8")))
    for (const [k, v] of rows(s, local)) (isBackups(s) ? backups : result).set(k, v);

const args = process.argv.slice(2);
const backup = args.includes("--backup");
const want = args.find((a) => a !== "--backup");
const find = (map, work) => map.get(work.toLowerCase());
if (!want) {
  if (backup) {
    console.error('model-for: name the work, such as: model-for.mjs "Check" --backup');
    process.exit(1);
  }
  console.log(JSON.stringify([...result.values()], null, 1));
  process.exit(0);
}
let hit = find(backup ? backups : result, want);
const other = hit?.instanceId.match(/^the "(.+)" row$/)?.[1];
if (other) hit = find(result, other);
if (!hit) {
  const known = [...(backup ? backups : result).values()].map((r) => r.work).join("; ");
  console.error(`model-for: no ${backup ? "backup" : "row"} for "${want}". Rows: ${known}`);
  process.exit(1);
}
console.log(JSON.stringify(hit));
