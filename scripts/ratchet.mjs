// Shared baseline ("ratchet") logic for the kit's checks, so an existing product can turn a check on
// today without fixing every old problem first.
// A baseline file records how bad each file is today. The check fails when a file gets worse than
// its baseline, or a file not in the baseline has any problem. Better files pass with a note, and
// `--write-baseline` locks the gain in. Writing never raises a number unless `--allow-increase` is
// given, which needs the owner's yes.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

/** Reads the shared flags: --baseline <file>, --write-baseline, --allow-increase. */
export function ratchetFlags(args) {
  const i = args.indexOf("--baseline");
  return {
    baselinePath: i >= 0 ? args[i + 1] : undefined,
    write: args.includes("--write-baseline"),
    allowIncrease: args.includes("--allow-increase"),
  };
}

/**
 * @param {object} o
 * @param {string} o.name        check name for messages, e.g. "tokens"
 * @param {Map<string, number>} o.scores  file -> how bad it is now (only files with problems)
 * @param {Map<string, string[]>} [o.details]  file -> lines to print when that file fails
 * @param {string} o.what        what the number means, e.g. "problems" or "lines"
 * @param {string} o.rerun       the command that reruns this check, for messages
 * @param {{baselinePath?: string, write: boolean, allowIncrease: boolean}} o.flags
 * @returns {number} the exit code
 */
export function ratchet({ name, scores, details = new Map(), what, rerun, flags }) {
  const { baselinePath, write, allowIncrease } = flags;
  const baseline =
    baselinePath && existsSync(baselinePath)
      ? JSON.parse(readFileSync(baselinePath, "utf8"))
      : {};

  const worse = [];
  const better = [];
  for (const [file, score] of scores) {
    const allowed = baseline[file] ?? 0;
    if (score > allowed) worse.push([file, allowed, score]);
    else if (score < allowed) better.push([file, allowed, score]);
  }
  for (const [file, allowed] of Object.entries(baseline)) {
    if (!scores.has(file)) better.push([file, allowed, 0]);
  }

  if (write) {
    if (!baselinePath) {
      console.error(`${name}: --write-baseline needs --baseline <file>`);
      return 2;
    }
    // Creating the first baseline is how a product adopts a check; after that, numbers only go down.
    if (worse.length > 0 && !allowIncrease && baselinePath && existsSync(baselinePath)) {
      console.error(`${name}: refusing to raise the baseline for:`);
      for (const [file, allowed, score] of worse) console.error(`  ${file}: ${allowed} -> ${score} ${what}`);
      console.error("Fix these instead. Raising a baseline needs the owner's yes (--allow-increase).");
      return 1;
    }
    const next = Object.fromEntries([...scores].sort(([a], [b]) => a.localeCompare(b)));
    mkdirSync(dirname(baselinePath), { recursive: true });
    writeFileSync(baselinePath, `${JSON.stringify(next, null, 2)}\n`);
    const total = [...scores.values()].reduce((sum, n) => sum + n, 0);
    console.log(`${name}: baseline written (${scores.size} files, ${total} ${what}) to ${baselinePath}`);
    return 0;
  }

  if (worse.length > 0) {
    console.error(`${name}: FAIL`);
    for (const [file, allowed, score] of worse) {
      console.error(
        allowed === 0
          ? `  ${file}: ${score} ${score === 1 ? what.replace(/s$/, "") : what} (none allowed)`
          : `  ${file}: ${score} ${what}, more than the ${allowed} allowed by ${baselinePath}`,
      );
      for (const line of details.get(file) ?? []) console.error(`    ${line}`);
    }
    return 1;
  }

  const note =
    better.length > 0
      ? `; ${better.length} file${better.length === 1 ? "" : "s"} better than the baseline, lock it in with: ${rerun} --write-baseline`
      : "";
  console.log(`${name}: ok${note}`);
  return 0;
}
