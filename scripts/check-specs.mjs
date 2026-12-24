#!/usr/bin/env node
// Spec format check. Runs in check.sh before everything else, in well under a second.
// Fails when:
//   - an acceptance criterion heading isn't "### AC-NNN.N Title" with NNN = the feature folder's number
//   - a criterion is missing **Given**, **When** or **Then**, or its id repeats
//   - a "Changes AC-x.y" or "Removes AC-x.y" line names a criterion that doesn't exist
//   - a "Capabilities:" line names a file that isn't in specs/capabilities/
//   - a capability file names a criterion that doesn't exist
//   - a feature with Status: Done has a criterion no capability file names (once specs/capabilities/ exists),
//     unless a Done feature's "Removes AC-x.y" line retired it
//   - on the main branch: a feature merged into main isn't Done and has no "Waiting for owner:" line
//     saying what it waits for, so its status and git disagree
//   - a test file still names a criterion that a finished or merged feature removed ("Removes AC-x.y")
//   - a picture in specs/features/ is larger than 500 KB (screenshots belong in test-results/)
// Usage: node scripts/check-specs.mjs [--root .]
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { execFileSync } from "node:child_process";

const args = process.argv.slice(2);
const root = args.includes("--root") ? args[args.indexOf("--root") + 1] : ".";
const featuresDir = join(root, "specs/features");
const capsDir = join(root, "specs/capabilities");
if (!existsSync(featuresDir)) process.exit(0);

const problems = [];
function execGit(a) {
  try {
    return execFileSync("git", ["-C", root, ...a], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], maxBuffer: 64 << 20 }).trim();
  } catch {
    return null;
  }
}
const git = (...a) => execGit(a);
const known = new Map(); // id -> feature folder
const features = [];

for (const dir of readdirSync(featuresDir).sort()) {
  const file = join(featuresDir, dir, "requirements.md");
  if (!existsSync(file)) continue;
  const num = dir.match(/^(\d{3})-/)?.[1];
  const text = readFileSync(file, "utf8");
  const where = `specs/features/${dir}/requirements.md`;
  const status = text.match(/^Status:\s*(\w+)/m)?.[1] ?? "";
  const caps = (text.match(/^Capabilities:\s*(.+)$/m)?.[1] ?? "")
    .split(",").map((s) => s.trim()).filter((s) => s && !/^none$/i.test(s));
  const ids = [];
  // Split into criteria blocks at each "### AC-" heading; a block ends at the next ### or ## heading.
  const blocks = text.split(/^(?=#{2,3} )/m).filter((b) => /^### AC-/.test(b));
  for (const b of blocks) {
    const head = b.split("\n")[0];
    const m = head.match(/^### (AC-(\d{3})\.(\d+)) \S/);
    if (!m) { problems.push(`${where}: bad heading "${head}" (want "### AC-${num ?? "NNN"}.N Title")`); continue; }
    const [, id, n] = m;
    if (num && n !== num) problems.push(`${where}: ${id} is numbered for feature ${n}, folder is ${num}`);
    if (known.has(id) || ids.includes(id)) problems.push(`${where}: ${id} is used twice`);
    for (const w of ["Given", "When", "Then"]) {
      if (!new RegExp(`\\*\\*${w}\\*\\*`).test(b)) problems.push(`${where}: ${id} has no **${w}**`);
    }
    ids.push(id);
  }
  for (const id of ids) known.set(id, dir);
  features.push({ dir, where, status, caps, ids, text });
}

const removed = new Set();
const retired = new Map(); // id -> feature that removed it, once that feature is finished or merged
for (const f of features) {
  const landed = f.status === "Done" || /^Waiting for owner:\s*\S/m.test(f.text);
  for (const m of f.text.matchAll(/^\s*-\s+(Changes|Removes)\s+(AC-\d{3}\.\d+)/gm)) {
    if (!known.has(m[2])) problems.push(`${f.where}: "${m[1]} ${m[2]}" names a criterion that doesn't exist`);
    if (m[1] === "Removes" && f.status === "Done") removed.add(m[2]);
    if (m[1] === "Removes" && landed) retired.set(m[2], f.dir);
  }
}

if (existsSync(capsDir)) {
  const capFiles = readdirSync(capsDir).filter((f) => f.endsWith(".md"));
  const named = new Set();
  for (const c of capFiles) {
    const text = readFileSync(join(capsDir, c), "utf8");
    for (const m of text.matchAll(/AC-\d{3}\.\d+/g)) {
      named.add(m[0]);
      if (!known.has(m[0])) problems.push(`specs/capabilities/${c}: ${m[0]} doesn't exist`);
    }
  }
  for (const f of features) {
    for (const cap of f.caps) {
      const name = cap.endsWith(".md") ? cap : `${cap}.md`;
      if (!capFiles.includes(name)) problems.push(`${f.where}: Capabilities names ${name}, which isn't in specs/capabilities/`);
    }
    if (f.status === "Done") {
      const missing = f.ids.filter((id) => !named.has(id) && !removed.has(id));
      if (missing.length) problems.push(`${f.where}: Done, but no capability file names ${missing.join(", ")} (sdd-replan merges them)`);
    }
  }
}

// Tests of removed behaviour must go, or they keep costing time and guard nothing.
const tracked = (() => {
  const out = execGit(["ls-files"]);
  return out === null ? [] : out.split("\n").filter(Boolean);
})();
if (retired.size) {
  const testFile = /(^|\/)(tests?|e2e|__tests__)\/|\.(test|spec)\.[cm]?[jt]sx?$|(^|\/)test_[^/]*\.py$/;
  for (const file of tracked.filter((t) => testFile.test(t))) {
    let text;
    try { text = readFileSync(join(root, file), "utf8"); } catch { continue; }
    for (const [id, by] of retired) {
      if (new RegExp(`${id.replace(".", "\\.")}(?!\\d)`).test(text)) problems.push(`${file}: tests ${id}, which ${by} removed. Delete or rewrite that test`);
    }
  }
}
for (const file of tracked.filter((t) => /^specs\/features\/.+\.(png|jpe?g|webp|gif|mp4|webm)$/i.test(t))) {
  try {
    const kb = Math.round(statSync(join(root, file)).size / 1024);
    if (kb > 500) problems.push(`${file}: ${kb} KB. Keep pictures in specs/features/ under 500 KB; screenshots go in test-results/`);
  } catch {}
}

// Status and git must agree. Only on main or master, where merges into the main line are visible.
const branch = git("symbolic-ref", "--quiet", "--short", "HEAD");
if (branch === "main" || branch === "master") {
  const merged = new Set();
  for (const subject of (git("log", "--first-parent", "--merges", "--format=%s", "HEAD") ?? "").split("\n")) {
    const m = subject.match(/^Merge (?:branch ')?feat\/(\d{3})-/);
    if (m && !/ into (?!main|master)/.test(subject)) merged.add(m[1]);
  }
  for (const f of features) {
    const num = f.dir.slice(0, 3);
    if (merged.has(num) && f.status !== "Done" && !/^Waiting for owner:\s*\S/m.test(f.text)) {
      problems.push(`${f.where}: merged into ${branch} but Status is ${f.status || "missing"}. Set Done, or add a "Waiting for owner:" line saying what is left`);
    }
  }
}

if (problems.length) {
  console.error(`specs: FAIL, ${problems.length} problem(s)`);
  for (const p of problems.slice(0, 30)) console.error(`  ${p}`);
  if (problems.length > 30) console.error(`  ...and ${problems.length - 30} more`);
  process.exit(1);
}
console.log(`specs: ok (${known.size} criteria in ${features.length} features)`);
