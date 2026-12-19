#!/usr/bin/env node
// CSS token check: fails if any stylesheet outside tokens.css uses a raw colour (hex, rgb(), hsl(),
// oklch() and the like, or a named colour such as white), a raw corner radius or a raw font size
// instead of a var(--...) token. An existing product starts with a baseline, so old stylesheets
// may only get cleaner.
// Usage: node scripts/check-tokens.mjs [--dir src] [--tokens tokens.css]
//          [--baseline scripts/baselines/tokens.json] [--write-baseline] [--allow-increase]
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { ratchet, ratchetFlags } from "./ratchet.mjs";

const args = process.argv.slice(2);
const valueOf = (flag, fallback) => {
  const i = args.indexOf(flag);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
};
const rootDir = valueOf("--dir", "src");
const tokensFile = valueOf("--tokens", "tokens.css");

const SKIP_DIRS = new Set(["node_modules", ".git", "dist", "build", "coverage"]);
const RAW_COLOR =
  /#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b|\b(?:rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\s*\(/i;
const RAW_FONT_SIZE = /^\s*font-size\s*:(?!\s*(?:var\(|inherit\b|initial\b|unset\b|revert\b))/i;
const RAW_RADIUS =
  /^\s*border(?:-(?:top|bottom|start|end)-(?:left|right|start|end))?-radius\s*:(?!\s*(?:var\(|0\s*$|50%\s*$|inherit\b|initial\b|unset\b|none\b))/i;
// Declarations whose values are names, never colours ("tan" is a font, "red" an animation name).
const NAME_VALUED =
  /^\s*(?:font|font-family|animation|animation-name|grid-area|grid-template-areas|content|will-change|transition|transition-property|view-transition-name|container-name|counter-reset|counter-increment|list-style-type)\s*:/i;
const DECLARATION = /^\s*[a-z-]+\s*:/i;
// CSS named colours, without transparent and currentColor, which are allowed.
const NAMED = new Set(
  `aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet
  brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue
  darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange
  darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise
  darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia
  gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo
  ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
  lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue
  lightslategray lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon
  mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue
  mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin
  navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen
  paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red
  rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue
  slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white
  whitesmoke yellow yellowgreen`.split(/\s+/),
);

function namedColourIn(line) {
  if (!DECLARATION.test(line) || NAME_VALUED.test(line)) return undefined;
  const value = line
    .slice(line.indexOf(":") + 1)
    .replace(/--[\w-]+/g, " ") // custom property names such as var(--blue)
    .replace(/url\([^)]*\)|"[^"]*"|'[^']*'/g, " ");
  return value
    .toLowerCase()
    .split(/[^a-z-]+/)
    .find((word) => NAMED.has(word));
}

function walkCss(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (SKIP_DIRS.has(entry.name)) continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) walkCss(full, out);
    else if (entry.isFile() && entry.name.endsWith(".css") && entry.name !== tokensFile) {
      out.push(full);
    }
  }
  return out;
}

function stripComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " "));
}

const scores = new Map();
const details = new Map();
for (const file of walkCss(rootDir)) {
  const name = relative(process.cwd(), file);
  const found = [];
  const lines = stripComments(readFileSync(file, "utf8")).split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*@(?:media|container|supports)\b/.test(line)) continue;
    const at = `${name}:${i + 1}`;
    // Drop any selector before "{" so "#main {" or "a:hover {" never count, then check each
    // declaration, so one-line rules such as ".a { color: red; font-size: 14px }" are covered.
    const body = line.includes("{") ? line.slice(line.lastIndexOf("{") + 1) : line;
    for (const part of body.replace(/\}/g, " ").split(";")) {
      if (!part.trim()) continue;
      const shown = part.trim();
      if (RAW_COLOR.test(part)) found.push(`${at}: raw colour (${shown})`);
      const named = namedColourIn(part);
      if (named) found.push(`${at}: named colour "${named}" (${shown})`);
      if (RAW_FONT_SIZE.test(part)) found.push(`${at}: raw font-size (${shown})`);
      if (RAW_RADIUS.test(part)) found.push(`${at}: raw border-radius (${shown})`);
    }
  }
  if (found.length > 0) {
    scores.set(name, found.length);
    details.set(name, found);
  }
}

const rerun = `node scripts/check-tokens.mjs ${args.filter((a) => a !== "--write-baseline" && a !== "--allow-increase").join(" ")}`.trim();
process.exit(
  ratchet({ name: "tokens", scores, details, what: "problems", rerun, flags: ratchetFlags(args) }),
);
