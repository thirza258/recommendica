// Writes the entry HTML of every indexable page after `vite build`, so each
// URL in the sitemaps is served with its own title, description, canonical
// and hreflang set: the landing page in every language (dist/index.html,
// dist/<code>/index.html), the courses in every language
// (dist/courses/…html, dist/<code>/courses/…html) and the English-only
// views (dist/write.html, …). See src/entryPages.ts for the list and
// src/localizeHtml.ts for what changes in each copy.
//
// Run by `npm run build`; needs --experimental-strip-types to import the .ts
// modules it shares with the app. It never translates anything: the course
// translations are the committed tables `npm run translate` wrote.

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { COURSES } from "../src/data/courses.ts";
import { localizeCourses } from "../src/data/courseText.ts";
import { entryFiles } from "../src/entryPages.ts";
import { LANGUAGES } from "../src/languages.ts";

const dist = new URL("../dist/", import.meta.url);
const locales = new URL("../public/locales/", import.meta.url);
const tables = new URL("../src/data/curriculum/translations/", import.meta.url);
const source = readFileSync(new URL("index.html", dist), "utf8");

const editions = Object.fromEntries(
  LANGUAGES.map((language) => {
    const messages = JSON.parse(readFileSync(new URL(`${language}.json`, locales), "utf8"));
    const tableFile = new URL(`${language}.json`, tables);
    const table = language !== "en" && existsSync(tableFile) ? JSON.parse(readFileSync(tableFile, "utf8")) : null;
    return [language, { language, messages, courses: localizeCourses(COURSES, table) }];
  }),
);

const files = entryFiles(source, editions);
for (const { file, html } of files) {
  const target = new URL(file, dist);
  mkdirSync(new URL(".", target), { recursive: true });
  writeFileSync(target, html);
}
const count = (pattern) => files.filter(({ path }) => pattern.test(path)).length;
console.log(
  `entry pages: ${files.length} (landing ${count(/^\/(\w\w\/)?$/)}, courses ${count(/\/courses(\/|$)/)}, other ${count(/^\/(write|search|privacy|terms)$/)})`,
);
