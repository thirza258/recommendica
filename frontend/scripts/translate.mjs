// Fills in machine translations with Argos Translate, offline.
//
//   ARGOS_PYTHON=/path/to/python npm run translate [-- --only=id,ja --scope=courses]
//
// ARGOS_PYTHON is a Python with `argostranslate` installed and the en→<code>
// packages for every language (argospm install translate-en_id, …). The npm
// script then runs `courses:sync`, which copies the course titles into the
// landing page's catalog. `npm run build` never runs Argos: it uses the
// committed results.
//
// Two kinds of text, both incremental, so re-running only translates what is new:
//
//   courses   src/data/curriculum/translations/<code>.json, keyed by the English
//             sentence (see src/data/courseText.ts). Sentences no lesson uses
//             any more are dropped; edited sentences are translated afresh.
//   messages  public/locales/<code>.json: every message still identical to
//             English is translated. Messages that differ from English are
//             left alone, so reviewed or hand-written translations are never
//             overwritten. A message whose English changes keeps its old
//             translation: re-check it by hand.
//
// Machine translation needs a native speaker's review before it is relied on.

import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { COURSES } from "../src/data/courses.ts";
import { courseStrings } from "../src/data/courseText.ts";
import { LANGUAGES } from "../src/languages.ts";

const root = new URL("../", import.meta.url);
const path = (relative) => fileURLToPath(new URL(relative, root));
const TABLES = path("src/data/curriculum/translations/");
const LOCALES = path("public/locales/");
const PYTHON = process.env.ARGOS_PYTHON || "python3";
const HELPER = path("scripts/argos_translate.py");

const option = (name) => process.argv.find((arg) => arg.startsWith(`--${name}=`))?.split("=")[1];
const targets = (option("only")?.split(",") ?? LANGUAGES).filter((code) => code !== "en");
const scopes = option("scope") ? [option("scope")] : ["courses", "messages"];

const readJson = (file, fallback) => (existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : fallback);
const writeJson = (file, data) => writeFileSync(file, `${JSON.stringify(data, null, 2)}\n`);

function argos(language, strings) {
  if (!strings.length) return Promise.resolve({});
  return new Promise((resolve, reject) => {
    const child = spawn(PYTHON, [HELPER], { stdio: ["pipe", "pipe", "inherit"] });
    let out = "";
    child.stdout.on("data", (chunk) => (out += chunk));
    child.on("error", reject);
    child.on("close", (code) =>
      code === 0 ? resolve(JSON.parse(out)) : reject(new Error(`argos ${language} exited ${code}`)),
    );
    child.stdin.end(JSON.stringify({ language, strings }));
  });
}

async function translateCourses(language) {
  const file = `${TABLES}${language}.json`;
  const table = readJson(file, {});
  const strings = courseStrings(COURSES);
  const missing = strings.filter((text) => !table[text]);
  console.log(`[${language}] courses: ${missing.length} of ${strings.length} strings to translate`);
  const fresh = await argos(language, missing);
  // Curriculum order, and only sentences the curriculum still uses.
  const next = {};
  for (const text of strings) {
    const value = fresh[text] ?? table[text];
    if (value) next[text] = value;
  }
  mkdirSync(TABLES, { recursive: true });
  writeJson(file, next);
}

function flatten(node, prefix = "") {
  return Object.entries(node).flatMap(([key, value]) =>
    value && typeof value === "object" ? flatten(value, `${prefix}${key}.`) : [[`${prefix}${key}`, value]],
  );
}

function rebuild(enNode, lookup, prefix = "") {
  const out = {};
  for (const [key, value] of Object.entries(enNode)) {
    const dotted = `${prefix}${key}`;
    out[key] = value && typeof value === "object" ? rebuild(value, lookup, `${dotted}.`) : lookup(dotted, value);
  }
  return out;
}

async function translateMessages(language) {
  const en = readJson(`${LOCALES}en.json`, {});
  const file = `${LOCALES}${language}.json`;
  const current = new Map(flatten(readJson(file, {})));
  const english = new Map(flatten(en));
  const untranslated = [...english].filter(([key, value]) => (current.get(key) ?? value) === value);
  const sources = [...new Set(untranslated.map(([, value]) => value))];
  console.log(`[${language}] messages: ${sources.length} still in English`);
  const fresh = await argos(language, sources);
  writeJson(
    file,
    rebuild(en, (key, value) => {
      const existing = current.get(key);
      return existing !== undefined && existing !== value ? existing : (fresh[value] ?? value);
    }),
  );
}

for (const scope of scopes) {
  const run = scope === "courses" ? translateCourses : translateMessages;
  // One Argos process per language, side by side.
  await Promise.all(targets.map(run));
}
