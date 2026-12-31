#!/usr/bin/env node
// Everything waiting for the owner, across every project in ~/.config/sdd-kit/projects.txt (one path
// per line; sdd-init adds new ones). Reads files and git only, so it is quick and costs nothing.
// The `inbox` skill adds the T3 threads that are waiting for an answer.
// Each project also shows whether it is behind the kit and has commits not yet pushed. --health adds
// the slower weekly checks: the dependency audit and worktrees left for more than 14 days.
// Usage: node scripts/owner-inbox.mjs [--json] [--health]
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const health = process.argv.includes("--health");
// Run from the kit (it has the release script), this also knows the newest kit release.
const kitDir = join(dirname(fileURLToPath(import.meta.url)), "..");
const isKit = existsSync(join(kitDir, "scripts/sdd-release.sh"));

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
const kitTag = isKit ? git(kitDir, "describe", "--tags", "--abbrev=0", "--match", "kit-*") : "";
const kitNow = isKit ? git(kitDir, "describe", "--tags", "--always") : "";
if (isKit) {
  const items = [];
  const notes = (read(join(kitDir, "CHANGELOG.md")).split(/^## Unreleased$/m)[1] ?? "").split(/^## /m)[0];
  if (/^\s*-\s+\S/m.test(notes))
    items.push({ kind: "kit", text: 'kit changes wait for a release: say "release the kit"', where: "CHANGELOG.md" });
  const ahead = git(kitDir, "rev-list", "--count", "@{u}..HEAD");
  if (Number(ahead) > 0) items.push({ kind: "backup", text: `${ahead} kit commit(s) not pushed`, where: "git" });
  if (items.length) out.push({ project: "SDD kit", dir: kitDir, items });
}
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
  // 5. Kit version and backup.
  const synced = (read(join(dir, ".sdd-kit.json")).match(/"kit":\s*"([^"]+)"/) ?? [])[1];
  if (kitTag && synced !== kitNow && !synced?.startsWith(kitTag))
    add("kit", `on kit ${synced ?? "unknown"}, newest is ${kitTag}: say "release the kit"`, ".sdd-kit.json");
  const ahead = git(dir, "rev-list", "--count", `origin/${base}..${base}`);
  if (Number(ahead) > 0) add("backup", `${ahead} commit(s) on ${base} not pushed`, "git");

  // 6. Weekly: dependency audit and old worktrees.
  if (health) {
    if (existsSync(join(dir, "package-lock.json"))) {
      let report = "";
      try {
        report = execFileSync("npm", ["audit", "--json", "--audit-level=high"], {
          cwd: dir,
          encoding: "utf8",
          stdio: ["ignore", "pipe", "ignore"],
        });
      } catch (e) {
        report = e.stdout ?? "";
      }
      try {
        const v = JSON.parse(report).metadata?.vulnerabilities ?? {};
        const bad = (v.high ?? 0) + (v.critical ?? 0);
        if (bad)
          add("audit", `${bad} high or critical dependency advisories: the next publish or CI run fails`, "npm audit");
      } catch {
        add("audit", "npm audit could not run", "npm audit");
      }
    }
    const old = [];
    for (const line of git(dir, "worktree", "list", "--porcelain").split("\n")) {
      if (!line.startsWith("worktree ")) continue;
      const w = line.slice(9);
      if (w === dir) continue;
      try {
        if (Date.now() - statSync(join(w, ".git")).mtimeMs > 14 * 864e5) old.push(w);
      } catch {
        old.push(w);
      }
    }
    if (old.length) add("tidy", `${old.length} worktree(s) older than 14 days: remove?`, "git worktree list");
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
