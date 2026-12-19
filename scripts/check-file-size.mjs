#!/usr/bin/env node
// File size check: fails when a source file (tests excluded) is longer than --max lines, so no
// screen grows into a file nobody can review. An existing product starts with a baseline, so its
// long files may shrink but never grow.
// Usage: node scripts/check-file-size.mjs [--dir src] [--max 350]
//          [--baseline scripts/baselines/file-size.json] [--write-baseline] [--allow-increase]
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { ratchet, ratchetFlags } from "./ratchet.mjs";

const args = process.argv.slice(2);
const valueOf = (flag, fallback) => {
  const i = args.indexOf(flag);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
};
const rootDir = valueOf("--dir", "src");
const max = Number(valueOf("--max", "350"));

const SKIP_DIRS = new Set(["node_modules", ".git", "dist", "build", "coverage", "generated"]);
const CODE = /\.(?:ts|tsx|js|jsx|mjs|cjs|py)$/;
const TEST = /\.(?:test|spec)\.[^.]+$/;

function walk(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (SKIP_DIRS.has(entry.name)) continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (entry.isFile() && CODE.test(entry.name) && !TEST.test(entry.name)) out.push(full);
  }
  return out;
}

const scores = new Map();
for (const file of walk(rootDir)) {
  const lines = (readFileSync(file, "utf8").match(/\n/g) ?? []).length;
  if (lines > max) scores.set(relative(process.cwd(), file), lines);
}

const rerun = `node scripts/check-file-size.mjs ${args.filter((a) => a !== "--write-baseline" && a !== "--allow-increase").join(" ")}`.trim();
process.exit(
  ratchet({
    name: `file size (max ${max} lines)`,
    scores,
    what: "lines",
    rerun,
    flags: ratchetFlags(args),
  }),
);
