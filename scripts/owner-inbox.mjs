#!/usr/bin/env node
// Everything waiting for the owner, across every project in ~/.config/sdd-kit/projects.txt (one path
// per line; sdd-init adds new ones). Reads files and git only, so it is quick and costs nothing.
// The `inbox` skill adds the T3 threads that are waiting for an answer.
// Usage: node scripts/owner-inbox.mjs [--json]
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join } from "node:path";

const list = join(homedir(), ".config/sdd-kit/projects.txt");
const projects = existsSync(list)
  ? readFileSync(list, "utf8")
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("#"))
  : [process.cwd()];

const git = (dir, ...a) => {
  try {
    return execFileSync("git", ["-C", dir, ...a], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return "";
  }
};
const read = (f) => (existsSync(f) ? readFileSync(f, "utf8") : "");
const cells = (line) =>
  line
    .split("|")
    .slice(1, -1)
    .map((c) => c.trim());
const isRule = (c) => c.every((x) => /^:?-+:?$/.test(x));

const out = [];
for (const dir of projects) {
  if (!existsSync(dir)) continue;
  const items = [];
  const add = (kind, text, where) => items.push({ kind, text, where });

  // 1. The inbox: one row per thing a thread asked for.
  const inbox = join(dir, "specs/owner-inbox.md");
  let header = null;
  for (const line of read(inbox).split("\n")) {
    if (!line.startsWith("|")) {
      header = null;
      continue;
    }
    const c = cells(line);
    if (isRule(c)) continue;
    if (!header) {
      header = c;
      continue;
    }
    if (c[1])
      add(
        "asked",
        `${c[1]}${c[2] ? ` (${c[2]})` : ""}`,
        `${c[3] || "specs/owner-inbox.md"}${c[0] ? `, since ${c[0]}` : ""}`,
      );
  }

  // 2. Open questions: bullets under a "Waiting for the owner" or "Needed before" heading, and table
  //    rows whose Status cell says Open.
  const oq = join(dir, "specs/interview/open-questions.md");
  let section = "";
  header = null;
  for (const line of read(oq).split("\n")) {
    if (line.startsWith("#")) {
      section = line.toLowerCase();
      header = null;
      continue;
    }
    if (/waiting for the owner|needed before/.test(section) && /^\s*-\s+\S/.test(line)) {
      add("question", line.replace(/^\s*-\s+/, ""), "specs/interview/open-questions.md");
    }
    if (line.startsWith("|")) {
      const c = cells(line);
      if (isRule(c)) continue;
      if (!header) {
        header = c.map((x) => x.toLowerCase());
        continue;
      }
      const s = header.indexOf("status");
      const q = header.findIndex((h) => h === "question" || h === "item");
      if (s >= 0 && /^open/i.test(c[s] ?? ""))
        add("question", `${c[0]}: ${c[q >= 0 ? q : 1]}`, "specs/interview/open-questions.md");
    }
  }

  // 3. Features that wait for the owner's devices or accounts.
  const fdir = join(dir, "specs/features");
  if (existsSync(fdir)) {
    for (const f of readdirSync(fdir).sort()) {
      const m = read(join(fdir, f, "requirements.md")).match(/^Waiting for owner:\s*(.+)$/m);
      if (m) add("check", `${f}: ${m[1]}`, `specs/features/${f}/validation.md`);
    }
  }

  // 4. Git: branches never merged, and uncommitted work on the main branch.
  const base = git(dir, "rev-parse", "-q", "--verify", "main") ? "main" : "master";
  for (const line of git(
    dir,
    "for-each-ref",
    "--format=%(refname:short)|%(committerdate:relative)",
    "refs/heads",
    "--no-merged",
    base,
  )
    .split("\n")
    .filter(Boolean)) {
    const [b, when] = line.split("|");
    add("branch", `${b}, not merged, last commit ${when}: merge, keep or delete?`, "git");
  }
  if (git(dir, "branch", "--show-current") === base) {
    const dirty = git(dir, "status", "--porcelain", "--untracked-files=no").split("\n").filter(Boolean).length;
    if (dirty)
      add(
        "git",
        `${dirty} uncommitted file(s) on ${base}: a thread may still be working, or forgot to commit`,
        "git status",
      );
  }
  out.push({ project: basename(dir), dir, items });
}

if (process.argv.includes("--json")) {
  console.log(JSON.stringify(out, null, 1));
} else {
  for (const p of out) {
    console.log(`## ${p.project} (${p.items.length})`);
    for (const i of p.items) console.log(`- [${i.kind}] ${i.text} (${i.where})`);
    if (!p.items.length) console.log("- nothing");
    console.log("");
  }
}
