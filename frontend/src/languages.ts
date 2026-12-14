/**
 * The interface languages and the URLs they live at. Shared by the app
 * (src/i18n.ts) and the build step that writes one entry page per language
 * (scripts/localize-html.mjs), so it touches neither the DOM nor Node.
 *
 * English is the site root, "/". Every other language has its own landing
 * page at "/<code>/" and its own courses at "/<code>/courses/…", so search
 * engines can crawl and index each one. The rest of the site is English only.
 */

export const SITE_ORIGIN = "https://recommendica.nevatal.id";

export const LANGUAGES = ["en", "es", "id", "ja", "ru", "zh"] as const;
export type Language = (typeof LANGUAGES)[number];

/** Each language named in itself, for pickers. */
export const LANGUAGE_NAMES: Record<Language, string> = {
  en: "English",
  es: "Español",
  id: "Bahasa Indonesia",
  ja: "日本語",
  ru: "Русский",
  zh: "中文",
};

/**
 * The tag for <html lang> and hreflang. The Chinese messages are Simplified,
 * which the script subtag says (Google accepts ISO 15924 scripts in hreflang);
 * it also makes browsers pick Simplified glyphs.
 */
export const LANGUAGE_TAGS: Record<Language, string> = {
  en: "en",
  es: "es",
  id: "id",
  ja: "ja",
  ru: "ru",
  zh: "zh-Hans",
};

/** Open Graph locales (language_TERRITORY). */
export const OG_LOCALES: Record<Language, string> = {
  en: "en_US",
  es: "es_ES",
  id: "id_ID",
  ja: "ja_JP",
  ru: "ru_RU",
  zh: "zh_CN",
};

/** "zh-CN", "ID", "ja_JP" → their supported base language; anything else → null. */
export function normalizeLanguage(value: unknown): Language | null {
  if (typeof value !== "string") return null;
  const primary = value.trim().toLowerCase().split(/[-_]/)[0];
  return (LANGUAGES as readonly string[]).includes(primary) ? (primary as Language) : null;
}

const PREFIX = /^\/(es|id|ja|ru|zh)(?=\/|$)/;

/** "/id/", "/id" and "/id/courses" → "id". English has no prefix: null. */
export function languageFromPath(pathname: string): Language | null {
  const match = PREFIX.exec(pathname);
  return match ? (match[1] as Language) : null;
}

/** The path with any language prefix removed: "/id/" → "/", "/id/courses" → "/courses". */
export function stripLanguagePrefix(pathname: string): string {
  return pathname.replace(PREFIX, "") || "/";
}

/** The landing page's path in a language: "/" for English, else "/<code>/". */
export function landingPath(language: Language): string {
  return language === "en" ? "/" : `/${language}/`;
}

/** Pages that exist in every language: the landing page and the courses. */
export function isTranslatedPath(pathname: string): boolean {
  const rest = stripLanguagePrefix(pathname);
  return rest === "/" || rest === "/courses" || rest.startsWith("/courses/");
}

/** A path in another language: ("/courses/a/b", "id") → "/id/courses/a/b"; ("/id/", "en") → "/". */
export function localizedPath(pathname: string, language: Language): string {
  const rest = stripLanguagePrefix(pathname);
  if (rest === "/") return landingPath(language);
  return language === "en" ? rest : `/${language}${rest}`;
}

/**
 * Every language version of a translated page, as [hreflang, absolute URL]
 * pairs: x-default (the English page) first, then each language, the page
 * itself included. The sitemaps and each page's <link rel="alternate"> tags
 * list exactly this set, so every version names every other one.
 */
export function hreflangCluster(pathname: string): [string, string][] {
  return [
    ["x-default", `${SITE_ORIGIN}${localizedPath(pathname, "en")}`],
    ...LANGUAGES.map((code): [string, string] => [
      LANGUAGE_TAGS[code],
      `${SITE_ORIGIN}${localizedPath(pathname, code)}`,
    ]),
  ];
}
