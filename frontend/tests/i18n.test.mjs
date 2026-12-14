import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { COURSE_CATALOG } from "../src/data/courseCatalog.ts";
import {
  ENGLISH,
  INLINE_MESSAGES_ID,
  interpolate,
  LANGUAGES,
  normalizeLanguage,
  pickLanguage,
  translate,
} from "../src/i18n.ts";
import { LANGUAGE_TAGS, languageFromPath, landingPath, stripLanguagePrefix } from "../src/languages.ts";
import { alternateLinks, escapeHtml, landingUrl, localizeHtml } from "../src/localizeHtml.ts";

const LOCALES_DIR = new URL("../public/locales/", import.meta.url);
const SRC_DIR = new URL("../src/", import.meta.url);

function flatten(node, prefix = "") {
  return Object.entries(node).flatMap(([key, value]) =>
    value && typeof value === "object" ? flatten(value, `${prefix}${key}.`) : [[`${prefix}${key}`, value]],
  );
}

function readLocale(language) {
  return JSON.parse(readFileSync(new URL(`${language}.json`, LOCALES_DIR), "utf8"));
}

const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort();

const english = new Map(flatten(ENGLISH));

test("every supported language has a locale file, and every locale file is supported", () => {
  const files = readdirSync(LOCALES_DIR).sort();
  assert.deepEqual(files, LANGUAGES.map((code) => `${code}.json`).sort());
});

for (const language of LANGUAGES.filter((code) => code !== "en")) {
  test(`${language} has exactly the English keys, with the same placeholders`, () => {
    const messages = new Map(flatten(readLocale(language)));
    assert.deepEqual([...messages.keys()].sort(), [...english.keys()].sort());
    for (const [key, value] of messages) {
      assert.equal(typeof value, "string", key);
      assert.ok(value.trim(), `${key} is empty`);
      assert.deepEqual(placeholders(value), placeholders(english.get(key)), key);
    }
  });
}

test("every key the code asks for exists in English", () => {
  const files = readdirSync(SRC_DIR, { recursive: true }).filter((file) => /\.tsx?$/.test(file));
  const used = new Set();
  for (const file of files) {
    const source = readFileSync(join(SRC_DIR.pathname, file), "utf8");
    for (const match of source.matchAll(/\bt\(\s*"([^"]+)"/g)) used.add(match[1]);
  }
  // Keys built at run time in Landing.tsx: the nav links and the FAQ entries.
  const landing = readFileSync(new URL("components/Landing.tsx", SRC_DIR), "utf8");
  for (const match of landing.matchAll(/\{ href: "#[\w-]+", key: "(\w+)" \}/g)) {
    used.add(`landing.nav.${match[1]}`);
  }
  const faqCount = Number(landing.match(/const FAQ_COUNT = (\d+);/)[1]);
  for (let index = 1; index <= faqCount; index += 1) used.add(`faq.q${index}`).add(`faq.a${index}`);

  assert.ok(used.size > 50, `found only ${used.size} keys; is the scan still matching?`);
  const missing = [...used].filter((key) => !english.has(key));
  assert.deepEqual(missing, []);
});

test("language tags map onto the supported set", () => {
  assert.equal(normalizeLanguage("zh-CN"), "zh");
  assert.equal(normalizeLanguage("ID"), "id");
  assert.equal(normalizeLanguage("ja_JP"), "ja");
  assert.equal(normalizeLanguage("fr-FR"), null);
  assert.equal(normalizeLanguage(undefined), null);
});

test("the URL names the language; a stored choice only fills in where it does not", () => {
  assert.equal(pickLanguage("id", "ru"), "id", "the path wins over a stored choice");
  assert.equal(pickLanguage(null, "ru"), "ru");
  assert.equal(pickLanguage(null, "garbage"), "en");
  assert.equal(pickLanguage(null, null), "en");

  assert.equal(languageFromPath("/id/"), "id");
  assert.equal(languageFromPath("/id"), "id");
  assert.equal(languageFromPath("/zh/courses/write-paper"), "zh");
  assert.equal(languageFromPath("/"), null);
  assert.equal(languageFromPath("/en/"), null, "English has no prefix");
  assert.equal(languageFromPath("/identity"), null, "a prefix is a whole path segment");
  assert.equal(languageFromPath("/courses"), null);

  assert.equal(stripLanguagePrefix("/id/"), "/");
  assert.equal(stripLanguagePrefix("/id"), "/");
  assert.equal(stripLanguagePrefix("/ja/courses/x"), "/courses/x");
  assert.equal(stripLanguagePrefix("/identity"), "/identity");
  assert.equal(landingPath("en"), "/");
  assert.equal(landingPath("ru"), "/ru/");
});

test("placeholders fill by name, and missing messages fall back to English then the key", () => {
  assert.equal(interpolate("Between {min} and {max} {currency}.", { min: 1, max: 500, currency: "USD" }), "Between 1 and 500 USD.");
  assert.equal(interpolate("{count} courses", {}), "{count} courses", "an unknown placeholder stays visible");

  const partial = { donate: { title: "Dukung Recommendica" } };
  assert.equal(translate(partial, "donate.title"), "Dukung Recommendica");
  assert.equal(translate(partial, "donate.not_now"), "Not now");
  assert.equal(translate(partial, "no.such.key"), "no.such.key");
});

const INDEX_HTML = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const COURSES = COURSE_CATALOG.length;

test("index.html is already the English page the build writes", () => {
  // Fails when the <title>, descriptions or hreflang set drift from
  // meta.* in public/locales/en.json or src/languages.ts.
  assert.equal(localizeHtml(INDEX_HTML, "en", ENGLISH, COURSES), INDEX_HTML);
});

for (const language of LANGUAGES.filter((code) => code !== "en")) {
  test(`the ${language} landing page is indexable on its own URL`, () => {
    const messages = readLocale(language);
    const html = localizeHtml(INDEX_HTML, language, messages, COURSES);
    const url = landingUrl(language);

    assert.match(html, new RegExp(`<html lang="${LANGUAGE_TAGS[language]}">`));
    assert.ok(html.includes(`<title>${escapeHtml(messages.meta.title)}</title>`));
    assert.ok(html.includes(`<link rel="canonical" href="${url}" />`), "canonical points at itself");
    assert.ok(html.includes(`<meta property="og:url" content="${url}" />`));
    assert.ok(html.includes(escapeHtml(messages.meta.description)));
    for (const link of alternateLinks()) assert.ok(html.includes(link), `missing ${link}`);
    assert.ok(alternateLinks().some((link) => link.includes(`href="${url}"`)), "hreflang set lists itself");

    // The first render needs no fetch: the messages are inline, and parse back.
    const inline = html.match(new RegExp(`<script type="application/json" id="${INLINE_MESSAGES_ID}" data-lang="${language}">(.*?)</script>`));
    assert.ok(inline, "inline messages");
    assert.deepEqual(JSON.parse(inline[1]), messages);

    // Crawlers without JavaScript read the translated summary.
    const noscript = html.slice(html.indexOf('<main class="noscript-fallback">'));
    assert.ok(noscript.includes(escapeHtml(messages.landing.hero.heading)));
    assert.ok(!html.includes('"FAQPage"'), "English FAQ structured data is dropped");
    assert.ok(!/\{count\}/.test(noscript), "placeholders are filled");
  });
}

test("a moved or missing tag fails the build instead of shipping an English page", () => {
  assert.throws(() => localizeHtml(INDEX_HTML.replace(/<title>.*<\/title>/, ""), "id", readLocale("id"), COURSES), /<title>/);
  assert.throws(
    () => localizeHtml(INDEX_HTML.replace("<!-- i18n:alternates -->", ""), "id", readLocale("id"), COURSES),
    /i18n:alternates/,
  );
});

test("the sitemap lists every landing page with the same hreflang set as the pages", () => {
  const sitemap = readFileSync(new URL("../public/sitemap.xml", import.meta.url), "utf8");
  const expected = alternateLinks()
    .map((link) => link.replace("<link ", "<xhtml:link "))
    .sort();
  for (const language of LANGUAGES) {
    const loc = `<loc>${landingUrl(language)}</loc>`;
    const start = sitemap.indexOf(loc);
    assert.ok(start >= 0, `sitemap lacks ${loc}`);
    const entry = sitemap.slice(start, sitemap.indexOf("</url>", start));
    const links = entry.match(/<xhtml:link [^>]*\/>/g) ?? [];
    assert.deepEqual(links.sort(), expected, language);
  }
});
