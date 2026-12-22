// Test plumbing: one real Readcast server per test file, with its own temp folders for episodes and sign-in files.
import { test as base, expect } from "@playwright/test";
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const PASSWORD = "correct horse battery";
export const FAST = 16; // scrypt cost for tests only

const ROOT = process.cwd();
const PYTHON = process.env.PYTHON || (existsSync(join(ROOT, ".venv/bin/python")) ? join(ROOT, ".venv/bin/python") : "python3");

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = createServer();
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
    probe.on("error", reject);
  });
}

function py(code, env, args = []) {
  const run = spawnSync(PYTHON, ["-c", code, ...args], { env: { ...process.env, ...env }, encoding: "utf8" });
  if (run.status !== 0) throw new Error(`python failed: ${run.stderr}`);
  return run.stdout.trim();
}

export async function startServer({ password = PASSWORD } = {}) {
  const home = mkdtempSync(join(tmpdir(), "readcast-e2e-"));
  const env = {
    PDF_PODCAST_HOME: join(home, "episodes"),
    READCAST_AUTH_DIR: join(home, "auth"),
    READCAST_TESTING: "1",
    PYTHONPATH: join(ROOT, "src"),
  };
  const setPassword = (value) =>
    py("import sys; from pathlib import Path; from pdf_podcast.accounts import Accounts; Accounts(Path(sys.argv[1]), n=%d).set_password(None, sys.argv[2])".replace("%d", FAST), env, [env.READCAST_AUTH_DIR, value]);
  if (password) setPassword(password);
  const port = await freePort();
  const child = spawn(PYTHON, ["-m", "pdf_podcast.server", "serve", "--port", String(port)], { env: { ...process.env, ...env }, stdio: "ignore" });
  const url = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 100; i++) {
    try {
      if ((await fetch(url + "/static/icon.svg")).ok) break;
    } catch {}
    await new Promise((r) => setTimeout(r, 100));
  }
  return {
    url,
    env,
    setPassword,
    /** Make a member account straight in the accounts file, the way `readcast add-user` does. Works while the server runs. */
    addAccount(username, value = PASSWORD) {
      py("import sys; from pathlib import Path; from pdf_podcast.accounts import Accounts; Accounts(Path(sys.argv[1]), n=%d).add(sys.argv[2], sys.argv[3])".replace("%d", FAST), env, [env.READCAST_AUTH_DIR, username, value]);
    },
    /** `readcast set-limits`, from outside the running server. Only AI scripts per day is needed so far. */
    setLimits(username, { scripts }) {
      py("import sys; from pathlib import Path; from pdf_podcast.accounts import Accounts; Accounts(Path(sys.argv[1]), n=%d).set_limits(sys.argv[2], scripts=int(sys.argv[3]))".replace("%d", FAST), env, [env.READCAST_AUTH_DIR, username, String(scripts)]);
    },
    /** An episode that is ready to listen to, for tests that need something on the shelf. It goes on `as`'s shelf (the owner's by default). */
    seedEpisode(title = "Prep Room", { audio = false, as = "owner" } = {}) {
      return py(
        "import sys\n" +
          "from pathlib import Path\n" +
          "from pdf_podcast import store\n" +
          "from pdf_podcast.accounts import Accounts\n" +
          "who = Accounts(Path(sys.argv[3]), n=%d).by_username(sys.argv[4])\n".replace("%d", FAST) +
          "store.current_account.set(who['id']); store.ensure_account_root(who['id'])\n" +
          "i = store.new_id()\n" +
          "audio = sys.argv[2] == '1'\n" +
          "store.save_meta(i, {'id': i, 'status': 'done' if audio else 'script_ready', 'title': sys.argv[1], 'created': '2026-01-01T00:00:00+00:00', 'duration': 6.0, 'mode': 'solo'})\n" +
          "store.save_script(i, {'title': sys.argv[1], 'dek': '', 'mode': 'solo', 'words': 3, 'turns': [{'speaker': 'host', 'section': 'Open', 'text': 'One two three.'}, {'speaker': 'host', 'section': 'Open', 'text': 'Four five six.'}]})\n" +
          "audio and (store.episode_dir(i) / 'episode.mp3').write_bytes(b'ID3' + bytes(2000))\n" +
          "print(i)",
        env,
        [title, audio ? "1" : "0", env.READCAST_AUTH_DIR, as],
      );
    },
    /** An episode on the Sources screen: two ticked sources with text, and (unless `topics` is "none") suggested topics saved on it.
     *  `topics` is "none", "plain" (Pricing, Security, Timing, Costs and two angles) or "html" (labels with markup in them). `noText` gives a source with no words. */
    seedTopics({ as = "owner", title = "Prep Room", topics = "plain", noText = false } = {}) {
      return py(
        "import sys\n" +
          "from pathlib import Path\n" +
          "from pdf_podcast import store\n" +
          "from pdf_podcast.accounts import Accounts\n" +
          "from pdf_podcast.topics import clean_topics, source_key\n" +
          "who = Accounts(Path(sys.argv[3]), n=%d).by_username(sys.argv[4])\n".replace("%d", FAST) +
          "store.current_account.set(who['id']); store.ensure_account_root(who['id'])\n" +
          "i = store.new_id(); store.new_episode_dir(i)\n" +
          "text = '' if sys.argv[6] == '1' else 'Pricing\\n\\nPrices rose in June. They may rise again.'\n" +
          "sources = [{'id': 's1', 'kind': 'text', 'title': 'Newsletter', 'text': text, 'word_count': len(text.split()), 'included': True, 'warnings': [], 'labels': []},\n" +
          "  {'id': 's2', 'kind': 'text', 'title': 'Memo', 'text': 'Security\\n\\nA new key size is required.', 'word_count': 7, 'included': True, 'warnings': [], 'labels': []}]\n" +
          "store.save_sources(i, sources)\n" +
          "meta = {'id': i, 'status': 'ready', 'title': sys.argv[1], 'created': '2026-01-01T00:00:00+00:00', 'mode': 'solo', 'model': 'opencode-go/glm-5.3-flash'}\n" +
          "labels = ['Pricing', 'Security', 'Timing', 'Costs'] if sys.argv[2] == 'plain' else ['<b>x</b>', '<i>y</i>', '<u>z</u>']\n" +
          "about = 'What it covers.' if sys.argv[2] == 'plain' else '<script>1</script>'\n" +
          "angles = ['What changed?', 'Who pays?'] if sys.argv[2] == 'plain' else ['<img src=x>']\n" +
          "if sys.argv[2] != 'none':\n" +
          "    found = clean_topics({'topics': [{'label': l, 'about': about, 'sources': ['s1', 's2'], 'size': 'major'} for l in labels], 'angles': angles}, ['s1', 's2'])\n" +
          "    meta['topics'] = {'key': source_key(sources), **found}\n" +
          "store.save_meta(i, meta)\n" +
          "print(i)",
        env,
        [title, topics, env.READCAST_AUTH_DIR, as, "", noText ? "1" : "0"],
      );
    },
    /** A finished two-voice recording (12 s of silence, with cues, chapters and word times) on `as`'s shelf. Returns its id. */
    seedRecorded({ as = "owner", title = "Tea Time", duo = true, seconds = 12 } = {}) {
      return py(
        "import sys\n" +
          "from pathlib import Path\n" +
          "from pdf_podcast.accounts import Accounts\n" +
          "from tests.recorded_fixture import make_recorded\n" +
          "who = Accounts(Path(sys.argv[1]), n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "print(make_recorded(who['id'], seconds=int(sys.argv[3]), duo=sys.argv[4] == '1', title=sys.argv[5]))",
        { ...env, PYTHONPATH: join(ROOT, "src") + ":" + ROOT },
        [env.READCAST_AUTH_DIR, as, String(seconds), duo ? "1" : "0", title],
      );
    },
    /** Share an episode the way the app does, from outside it. Returns the path of its link (/s/<token>). */
    share(episode, { as = "owner" } = {}) {
      return py(
        "import sys\n" +
          "from pathlib import Path\n" +
          "from pdf_podcast.accounts import Accounts\n" +
          "from pdf_podcast.shares import Shares\n" +
          "who = Accounts(Path(sys.argv[1]), n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "print('/s/' + Shares(Path(sys.argv[1])).create(who['id'], sys.argv[3]))",
        env,
        [env.READCAST_AUTH_DIR, as, episode],
      );
    },
    /** Count listens on an episode's link, as the listener's page would have reported them: [[listened, heard, epoch seconds], ...] for a 20-second recording.
     *  With `damage`, leave an unreadable stats file there instead. */
    seedListens(episode, plays, { as = "owner", damage = false } = {}) {
      return py(
        "import json, sys\nfrom pathlib import Path\nfrom pdf_podcast import listens\nfrom pdf_podcast.accounts import Accounts\nfrom pdf_podcast.shares import Shares\n" +
          "auth = Path(sys.argv[1])\n" +
          "who = Accounts(auth, n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "token = Shares(auth).token_for(who['id'], sys.argv[3])\n" +
          "if sys.argv[5] == '1':\n    p = listens.path_for(auth, token); p.parent.mkdir(mode=0o700, exist_ok=True); p.write_text('{broken')\n" +
          "for n, (listened, heard, at) in enumerate(json.loads(sys.argv[4])):\n    listens.record(auth, token, 'abcdef012345', 20, 'play%018d' % (n + int(at)), listened, heard, at, '2026-01-01')",
        env,
        [env.READCAST_AUTH_DIR, as, episode, JSON.stringify(plays), damage ? "1" : "0"],
      );
    },
    /** `readcast stop-sharing`, for one account. */
    stopSharing({ as = "owner" } = {}) {
      py(
        "import sys\nfrom pathlib import Path\nfrom pdf_podcast.accounts import Accounts\nfrom pdf_podcast.shares import Shares\n" +
          "who = Accounts(Path(sys.argv[1]), n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "Shares(Path(sys.argv[1])).stop_all(who['id'])",
        env,
        [env.READCAST_AUTH_DIR, as],
      );
    },
    /** Record an episode again (new audio, new title), the way a finished recording replaces the old one. */
    reRecord(episode, { as = "owner", title = "Tea Time", seconds = 12 } = {}) {
      return py(
        "import sys\n" +
          "from pathlib import Path\n" +
          "from pdf_podcast.accounts import Accounts\n" +
          "from tests.recorded_fixture import make_recorded\n" +
          "who = Accounts(Path(sys.argv[1]), n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "print(make_recorded(who['id'], seconds=int(sys.argv[3]), title=sys.argv[4], episode_id=sys.argv[5]))",
        { ...env, PYTHONPATH: join(ROOT, "src") + ":" + ROOT },
        [env.READCAST_AUTH_DIR, as, String(seconds), title, episode],
      );
    },
    /** Take the word times of a recording away, as for an older episode that was never timed. */
    dropWords(episode, { as = "owner" } = {}) {
      py(
        "import sys\nfrom pathlib import Path\nfrom pdf_podcast import store\nfrom pdf_podcast.accounts import Accounts\n" +
          "who = Accounts(Path(sys.argv[1]), n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "with store.account_scope(who['id']):\n    (store.episode_dir(sys.argv[3]) / 'words.json').unlink()",
        env,
        [env.READCAST_AUTH_DIR, as, episode],
      );
    },
    /** Put an episode in a state (for example "rendering") without a real job, the way a half-finished one looks. */
    setStatus(episode, status, { as = "owner" } = {}) {
      py(
        "import sys\nfrom pathlib import Path\nfrom pdf_podcast import store\nfrom pdf_podcast.accounts import Accounts\n" +
          "who = Accounts(Path(sys.argv[1]), n=%d).by_username(sys.argv[2])\n".replace("%d", FAST) +
          "with store.account_scope(who['id']):\n    store.update_meta(sys.argv[3], status=sys.argv[4])",
        env,
        [env.READCAST_AUTH_DIR, as, episode, status],
      );
    },
    /** Delete every session on disk, as if they had all expired. */
    endSessions() {
      py("import sys, pathlib; pathlib.Path(sys.argv[1], 'sessions.json').write_text('{}')", env, [env.READCAST_AUTH_DIR]);
    },
    stop() {
      child.kill("SIGTERM");
      rmSync(home, { recursive: true, force: true });
    },
  };
}

let current = null;
let visitor = 0;

/** Call once at the top of a spec file: starts a server before its tests and stops it after. */
export function serverForFile(options) {
  const holder = { server: null };
  test.beforeAll(async () => {
    holder.server = await startServer(options);
    current = holder.server;
  });
  test.afterAll(() => {
    holder.server?.stop();
    current = null;
  });
  return holder;
}

export const test = base.extend({
  baseURL: async ({}, use) => use(current?.url),
  // Each test is a different visitor to the tunnel, so wrong-password counts never leak between tests.
  context: async ({ context }, use) => {
    visitor += 1;
    await context.setExtraHTTPHeaders({ "CF-Connecting-IP": `198.51.100.${(visitor % 250) + 1}` });
    await use(context);
  },
});

export { expect };

/** Sign in through the page, the way the owner does. Leaves the page on the app. */
export async function signIn(page, path = "/", password = PASSWORD, username = "owner") {
  await page.goto(path);
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.locator("#password").press("Enter");
  await expect(page.locator("#view")).toBeAttached();
  await expect(page.locator("#view .loading")).toHaveCount(0); // the app has drawn its first screen
}

/** The way this device presses the main button: a tap on the phone, Enter on the desktop. */
export async function submitLikeThisDevice(page, testInfo, selector = "#go") {
  if (testInfo.project.name === "phone") await page.locator(selector).tap();
  else await page.locator("#password").press("Enter");
}
