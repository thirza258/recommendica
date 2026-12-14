/**
 * Rewrites the built index.html as the entry HTML of one indexable page.
 *
 * scripts/localize-html.mjs runs this over dist/index.html once per page (see
 * src/entryPages.ts for the list): "/" stays the English landing page,
 * dist/<code>/index.html serves "/<code>/", and every other page is written
 * to dist/<path>.html. Each copy gets its language's <html lang>, its own
 * title, descriptions and canonical URL, and its hreflang set. Translated
 * copies also carry their messages inline (so the first render is already
 * translated). Every page but the landing page gets its own <noscript>
 * summary for crawlers that do not run JavaScript, and drops the FAQPage
 * structured data, whose answers only the landing page shows.
 *
 * Every rewrite must match exactly once, or the build fails: an edit to
 * index.html that moves a tag cannot silently ship an untranslated page.
 */

import { INLINE_MESSAGES_ID, translate } from "./i18n.ts";
import type { Messages } from "./i18n.ts";
import { LANGUAGE_TAGS, LANGUAGES, OG_LOCALES, SITE_ORIGIN, hreflangCluster, landingPath } from "./languages.ts";
import type { Language } from "./languages.ts";

export { SITE_ORIGIN };

const INDENT = "    ";

export function escapeHtml(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function landingUrl(language: Language): string {
  return `${SITE_ORIGIN}${landingPath(language)}`;
}

/** The hreflang set every copy of a translated page carries, itself included. */
export function alternateLinks(pathname = "/"): string[] {
  return hreflangCluster(pathname).map(
    ([hreflang, href]) => `<link rel="alternate" hreflang="${hreflang}" href="${href}" />`,
  );
}

/** og:locale for the page's language, then og:locale:alternate for the others. */
function ogLocaleTags(language: Language, others: readonly Language[]): string[] {
  return [
    `<meta property="og:locale" content="${OG_LOCALES[language]}" />`,
    ...others
      .filter((code) => code !== language)
      .map((code) => `<meta property="og:locale:alternate" content="${OG_LOCALES[code]}" />`),
  ];
}

function countOnce(html: string, pattern: RegExp, what: string): void {
  const found = html.match(new RegExp(pattern.source, `${pattern.flags.replace("g", "")}g`))?.length ?? 0;
  if (found !== 1) throw new Error(`localizeHtml: expected one ${what} in index.html, found ${found}`);
}

function replaceOnce(html: string, pattern: RegExp, replacement: string, what: string): string {
  countOnce(html, pattern, what);
  return html.replace(pattern, () => replacement);
}

/** Replaces the lines between <!-- i18n:name --> and <!-- /i18n:name -->. */
function replaceBlock(html: string, name: string, lines: string[]): string {
  const pattern = new RegExp(`(<!-- i18n:${name} -->\\n)[\\s\\S]*?(\\n${INDENT}<!-- /i18n:${name} -->)`);
  const body = lines.map((line) => `${INDENT}${line}`).join("\n");
  const match = pattern.exec(html);
  if (!match) throw new Error(`localizeHtml: missing the i18n:${name} block in index.html`);
  return html.replace(pattern, (_, open: string, close: string) => `${open}${body}${close}`);
}

/** Sets the content of the one <meta> identified by attr, e.g. name="description". */
function setMetaContent(html: string, attr: string, value: string): string {
  const pattern = new RegExp(`(<meta\\s+${attr}\\s+content=")[^"]*(")`);
  countOnce(html, pattern, attr);
  return html.replace(pattern, (_, open: string, close: string) => `${open}${escapeHtml(value)}${close}`);
}

/**
 * The <noscript> body for a translated landing page: what the translated
 * landing page says, without the interactive parts.
 */
function noscriptMain(messages: Messages, courseCount: number): string {
  const t = (key: string) => escapeHtml(translate(messages, key, { count: courseCount }));
  const steps = [1, 2, 3, 4]
    .map((n) => `<li><strong>${t(`landing.pipeline_steps.step${n}`)}:</strong> ${t(`landing.pipeline_steps.step${n}_desc`)}</li>`)
    .join("\n            ");
  const faqs = Array.from({ length: 10 }, (_, index) => index + 1)
    .map(
      (n) => `<article class="faq-item">
            <h3>${t(`faq.q${n}`)}</h3>
            <p>${t(`faq.a${n}`)}</p>
          </article>`,
    )
    .join("\n          ");
  return `<main class="noscript-fallback">
        <header>
          <h1>${t("landing.hero.heading")}</h1>
          <p>${t("landing.hero.lead")}</p>
        </header>
        <section>
          <h2>${t("landing.free_access.heading")}</h2>
          <p>${t("landing.free_access.subtitle")}</p>
        </section>
        <section>
          <h2>${t("landing.pipeline_steps.title")}</h2>
          <p>${t("landing.pipeline_steps.subtitle")}</p>
          <ol>
            ${steps}
          </ol>
        </section>
        <section>
          <h2>${t("faq.heading")}</h2>
          ${faqs}
        </section>
      </main>`;
}

/** Drops the FAQPage node: its answers are only on the English landing page. */
function dropFaqStructuredData(html: string): string {
  const pattern = /(<script type="application\/ld\+json">)([\s\S]*?)(<\/script>)/;
  const match = pattern.exec(html);
  if (!match) throw new Error("localizeHtml: missing the JSON-LD block in index.html");
  const data = JSON.parse(match[2]) as { "@graph"?: { "@type"?: string }[] };
  if (Array.isArray(data["@graph"])) data["@graph"] = data["@graph"].filter((node) => node["@type"] !== "FAQPage");
  const json = JSON.stringify(data, null, 2).replace(/</g, "\\u003c");
  return html.replace(pattern, (_, open: string, __: string, close: string) => `${open}\n${json}\n${INDENT}${close}`);
}

/** One indexable page: everything its entry HTML says about itself. */
export interface EntryPage {
  /** The URL path, which is also the canonical: "/id/courses/write-paper". */
  path: string;
  language: Language;
  title: string;
  description: string;
  /** For og: and twitter: tags; defaults to description. */
  socialDescription?: string;
  /** The page's <link rel="alternate"> tags, itself included. */
  alternates: string[];
  /** The languages this page exists in, for og:locale:alternate. */
  locales: readonly Language[];
  /** Replaces index.html's <noscript> <main>; omit to keep it. */
  main?: string;
  /** Inlined so the first render is translated; omit for English. */
  messages?: Messages;
  /** Keep the FAQPage structured data (the English landing page only). */
  keepFaq?: boolean;
}

export function renderEntryPage(html: string, page: EntryPage): string {
  const url = `${SITE_ORIGIN}${page.path}`;
  const social = page.socialDescription ?? page.description;

  let out = html;
  out = replaceOnce(out, /<html lang="[^"]*">/, `<html lang="${LANGUAGE_TAGS[page.language]}">`, "<html lang>");
  out = replaceOnce(out, /<title>[^<]*<\/title>/, `<title>${escapeHtml(page.title)}</title>`, "<title>");
  out = replaceOnce(out, /<link rel="canonical" href="[^"]*" \/>/, `<link rel="canonical" href="${url}" />`, "canonical link");
  out = setMetaContent(out, 'name="description"', page.description);
  out = setMetaContent(out, 'property="og:title"', page.title);
  out = setMetaContent(out, 'property="og:description"', social);
  out = setMetaContent(out, 'property="og:url"', url);
  out = setMetaContent(out, 'name="twitter:title"', page.title);
  out = setMetaContent(out, 'name="twitter:description"', social);
  out = setMetaContent(out, 'name="twitter:url"', url);
  out = replaceBlock(out, "alternates", page.alternates);
  out = replaceBlock(out, "og-locale", ogLocaleTags(page.language, page.locales));
  if (!page.keepFaq) out = dropFaqStructuredData(out);
  if (page.main !== undefined) {
    out = replaceOnce(out, /<main class="noscript-fallback">[\s\S]*?<\/main>/, page.main, "noscript <main>");
  }
  if (page.messages) {
    const inline = JSON.stringify(page.messages).replace(/</g, "\\u003c");
    out = replaceOnce(
      out,
      /\n\s*<\/head>/,
      `\n${INDENT}<script type="application/json" id="${INLINE_MESSAGES_ID}" data-lang="${page.language}">${inline}</script>\n  </head>`,
      "</head>",
    );
  }
  return out;
}

/**
 * index.html, rewritten as the landing page in language. courseCount fills
 * the {count} placeholders, as Landing.tsx does from the course catalog.
 */
export function localizeHtml(html: string, language: Language, messages: Messages, courseCount: number): string {
  const english = language === "en";
  return renderEntryPage(html, {
    path: landingPath(language),
    language,
    title: translate(messages, "meta.title"),
    description: translate(messages, "meta.description"),
    socialDescription: translate(messages, "meta.social_description"),
    alternates: alternateLinks("/"),
    locales: LANGUAGES,
    main: english ? undefined : noscriptMain(messages, courseCount),
    messages: english ? undefined : messages,
    keepFaq: english,
  });
}
