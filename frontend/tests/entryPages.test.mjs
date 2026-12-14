import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { COURSES } from "../src/data/courses.ts";
import { courseStrings, localizeCourses } from "../src/data/courseText.ts";
import { entryFileFor, entryFiles } from "../src/entryPages.ts";
import {
  LANGUAGE_TAGS,
  LANGUAGES,
  SITE_ORIGIN,
  hreflangCluster,
  isTranslatedPath,
  localizedPath,
} from "../src/languages.ts";

const read = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8");
const readJson = (relative) => JSON.parse(read(relative));
const TABLE = (code) => new URL(`../src/data/curriculum/translations/${code}.json`, import.meta.url);

const editions = Object.fromEntries(
  LANGUAGES.map((language) => [
    language,
    {
      language,
      messages: readJson(`../public/locales/${language}.json`),
      courses: localizeCourses(COURSES, language === "en" ? null : JSON.parse(readFileSync(TABLE(language), "utf8"))),
    },
  ]),
);

test("courses and the landing page are the translated paths, and keep their place across languages", () => {
  for (const path of ["/", "/courses", "/courses/write-paper", "/id/courses/write-paper/one-message", "/ja/"]) {
    assert.ok(isTranslatedPath(path), path);
  }
  for (const path of ["/write", "/search", "/privacy", "/id/write", "/coursesx", "/workspace"]) {
    assert.ok(!isTranslatedPath(path), path);
  }
  assert.equal(localizedPath("/courses/a/b", "id"), "/id/courses/a/b");
  assert.equal(localizedPath("/ja/courses/a/b", "en"), "/courses/a/b");
  assert.equal(localizedPath("/ja/courses", "zh"), "/zh/courses");
  assert.equal(localizedPath("/ru/", "en"), "/");
  assert.equal(localizedPath("/", "es"), "/es/");
  assert.deepEqual(hreflangCluster("/id/courses"), [
    ["x-default", `${SITE_ORIGIN}/courses`],
    ["en", `${SITE_ORIGIN}/courses`],
    ["es", `${SITE_ORIGIN}/es/courses`],
    ["id", `${SITE_ORIGIN}/id/courses`],
    ["ja", `${SITE_ORIGIN}/ja/courses`],
    ["ru", `${SITE_ORIGIN}/ru/courses`],
    ["zh-Hans", `${SITE_ORIGIN}/zh/courses`],
  ]);
});

test("every language translates the courses, and keeps their code and placeholders intact", () => {
  const strings = courseStrings(COURSES);
  // LaTeX commands, {placeholders}, file names and URLs must come through
  // exactly: scripts/argos_translate.py keeps English for any string where
  // they do not.
  const code = (text) =>
    (text.match(/\\[a-zA-Z@]+|\{[a-z_]+\}|https?:\/\/\S+|\b[\w-]+\.(?:tex|bib|zip|pdf|csv)\b/g) ?? []).sort();
  for (const language of LANGUAGES.filter((code) => code !== "en")) {
    assert.ok(existsSync(TABLE(language)), `no course translations for ${language}; run npm run translate`);
    const table = JSON.parse(readFileSync(TABLE(language), "utf8"));
    const translated = strings.filter((text) => table[text] && table[text] !== text);
    assert.ok(
      translated.length >= strings.length * 0.95,
      `${language}: only ${translated.length} of ${strings.length} course strings are translated`,
    );
    assert.deepEqual(
      Object.keys(table).filter((key) => !strings.includes(key)),
      [],
      `${language}: translations for text no course uses (run npm run translate to prune)`,
    );
    for (const [english, text] of Object.entries(table)) {
      assert.deepEqual(code(text), code(english), `${language}: ${english}`);
    }
  }
});

test("a translation changes the text, never ids, links, timings or answers", () => {
  const table = JSON.parse(readFileSync(TABLE("id"), "utf8"));
  const [en, id] = [COURSES, localizeCourses(COURSES, table)];
  const shape = (courses) =>
    courses.map((course) => ({
      id: course.id,
      resources: course.resources,
      lessons: course.lessons.map((lesson) => ({
        id: lesson.id,
        minutes: lesson.minutes,
        answer: lesson.quiz.answer,
        options: lesson.quiz.options.length,
        sections: lesson.sections.length,
        practicePrompt: lesson.practicePrompt,
      })),
    }));
  assert.deepEqual(shape(id), shape(en));
  assert.notEqual(id[0].title, en[0].title);
});

const INDEX_HTML = read("../index.html");
const files = entryFiles(INDEX_HTML, editions);
const byFile = new Map(files.map((entry) => [entry.file, entry]));

/** What nginx.conf serves for a path: the same rules, in the same order. */
function servedFile(path) {
  if (path === "/") return "index.html";
  if (/^\/(es|id|ja|ru|zh)\/$/.test(path)) return `${path.slice(1)}index.html`;
  if (/^\/((es|id|ja|ru|zh)\/)?courses(\/|$)/.test(path) || /^\/(write|search|privacy|terms)(\/|$)/.test(path)) {
    const file = `${path.slice(1)}.html`;
    return byFile.has(file) ? file : "index.html";
  }
  return "index.html";
}

const canonical = (html) => html.match(/<link rel="canonical" href="([^"]+)" \/>/)[1];
const alternates = (html, tag) => (html.match(new RegExp(`<${tag} rel="alternate" hreflang="[^"]+" href="[^"]+" />`, "g")) ?? []).map((link) => link.replace(`<${tag} `, "<")).sort();

const SITEMAPS = ["sitemap.xml", "sitemap-courses.xml", "sitemap-topics.xml"].map((name) => read(`../public/${name}`));
const sitemapEntries = new Map();
for (const xml of SITEMAPS) {
  for (const [, entry] of xml.matchAll(/<url>([\s\S]*?)<\/url>/g)) {
    const loc = entry.match(/<loc>([^<]+)<\/loc>/)[1].replaceAll("&amp;", "&");
    const links = alternates(entry, "xhtml:link");
    const known = sitemapEntries.get(loc);
    if (known) assert.deepEqual(links, known, `${loc} is listed twice with different hreflang sets`);
    sitemapEntries.set(loc, links);
  }
}

// Sitemap URLs that are sections of the landing page rather than pages of
// their own: they get index.html, whose canonical is "/".
const LANDING_SECTIONS = /^\/(comparison|disciplines|evidence-demo|faq|methodology|topics\/[\w-]+)$/;

test("every sitemap URL is served a page that names itself as canonical", () => {
  assert.ok(sitemapEntries.size > 400, `only ${sitemapEntries.size} sitemap URLs`);
  for (const loc of sitemapEntries.keys()) {
    const url = new URL(loc);
    const page = byFile.get(servedFile(url.pathname));
    assert.ok(page, `${loc}: no entry page`);
    const expected = LANDING_SECTIONS.test(url.pathname)
      ? `${SITE_ORIGIN}/`
      : `${SITE_ORIGIN}${url.pathname}`; // "/search?q=…" are one page, /search
    assert.equal(canonical(page.html), expected, loc);
  }
});

test("each page carries the hreflang set its sitemap entry lists, and every version lists the same set", () => {
  for (const [loc, links] of sitemapEntries) {
    const page = byFile.get(servedFile(new URL(loc).pathname));
    if (canonical(page.html) !== loc) continue; // a section of the landing page
    assert.deepEqual(alternates(page.html, "link"), links, loc);
    for (const link of links) {
      const href = link.match(/href="([^"]+)"/)[1];
      assert.deepEqual(sitemapEntries.get(href), links, `${loc} names ${href}, which must name it back`);
    }
  }
});

test("course pages are written in their language, with the lesson in the HTML", () => {
  const lesson = COURSES[0].lessons[0];
  for (const language of LANGUAGES) {
    const path = localizedPath(`/courses/${COURSES[0].id}/${lesson.id}`, language);
    const { html } = byFile.get(entryFileFor(path));
    const text = editions[language].courses[0].lessons[0];
    assert.match(html, new RegExp(`<html lang="${LANGUAGE_TAGS[language]}">`));
    assert.ok(html.includes(`<h1>${text.title.replaceAll("&", "&amp;")}</h1>`), `${language}: lesson heading`);
    assert.ok(html.includes("<title>") && !html.includes("FAQPage"), language);
    assert.equal(html.includes('id="i18n-messages"'), language !== "en", `${language}: inline messages`);
    assert.ok(!/\{\w+\}/.test(html.match(/<title>[^<]*<\/title>/)[0]), `${language}: unfilled title`);
  }
  assert.equal(files.length, new Set(files.map((entry) => entry.file)).size, "two pages write the same file");
});
