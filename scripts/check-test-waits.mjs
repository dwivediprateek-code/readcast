#!/usr/bin/env node
// Fixed-wait check: counts sleeps in test files (waitForTimeout, time.sleep, a promise around
// setTimeout, sleep(500)). They make tests slow when the machine is idle and flaky when it is busy;
// wait for a state instead (docs/sdd/test-rules.md). Existing waits sit in a baseline: they may go
// away but no file may gain one. A line marked `wait-ok: <reason>` is allowed: a fake's delay that
// imitates a slow network, or a short window proving something does not happen.
// Usage: node scripts/check-test-waits.mjs [--baseline scripts/baselines/test-waits.json]
//          [--write-baseline] [--allow-increase]
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { ratchet, ratchetFlags } from "./ratchet.mjs";

const args = process.argv.slice(2);
if (!args.includes("--baseline")) args.push("--baseline", "scripts/baselines/test-waits.json");

const TEST_FILE =
  /((^|\/)(tests?|e2e|__tests__)\/.*\.([cm]?[jt]sx?|py)$)|\.(test|spec)\.[cm]?[jt]sx?$|(^|\/)test_[^/]*\.py$/;
const WAIT =
  /\bwaitForTimeout\s*\(|\btime\.sleep\s*\(|new Promise\s*\(\s*\(?\s*\w*\s*\)?\s*=>\s*setTimeout\s*\(|\bawait\s+(?:sleep|delay|wait)\s*\(\s*\d/g;

let files = [];
try {
  files = execFileSync("git", ["ls-files"], { encoding: "utf8" })
    .split("\n")
    .filter((f) => TEST_FILE.test(f));
} catch {
  // not a git checkout: nothing to count
}

const scores = new Map();
const details = new Map();
for (const file of files) {
  let text;
  try {
    text = readFileSync(file, "utf8");
  } catch {
    continue;
  }
  const lines = [];
  text.split("\n").forEach((line, i) => {
    WAIT.lastIndex = 0;
    if (WAIT.test(line) && !line.includes("wait-ok:")) lines.push(`line ${i + 1}: ${line.trim().slice(0, 100)}`);
  });
  if (lines.length) {
    scores.set(file, lines.length);
    details.set(file, [...lines, "wait for an element, response or event instead (docs/sdd/test-rules.md)"]);
  }
}

const rerun =
  `node scripts/check-test-waits.mjs ${args.filter((a) => a !== "--write-baseline" && a !== "--allow-increase").join(" ")}`.trim();
process.exit(
  ratchet({
    name: "fixed waits in tests",
    scores,
    details,
    what: "waits",
    rerun,
    flags: ratchetFlags(args),
  }),
);
