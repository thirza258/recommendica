/**
 * Every page the build gives its own entry HTML, so each URL in the sitemaps
 * is served with its own title, description, canonical and hreflang set
 * instead of the landing page's (which would make search engines fold it
 * into "/" as a duplicate). scripts/localize-html.mjs writes each one to
 * dist/<path>.html, or dist/<code>/index.html for a landing page, and nginx
 * serves that file for the path (frontend/nginx.conf).
 *
 *   - the landing page, in every language: "/", "/es/", …;
 *   - the courses, in every language: the catalog, each course and each
 *     lesson ("/courses/<course>/<lesson>", "/id/courses/<course>/<lesson>");
 *   - the English-only views: "/write", "/search", "/privacy", "/terms".
 *
 * Anything else ("/write/<id>", "/workspace", "/topics/…", a stale course
 * link) falls back to index.html, the English landing page.
 */

import type { Course, CourseLesson } from "./data/curriculum/types.ts";
import { translate } from "./i18n.ts";
import type { Messages, Vars } from "./i18n.ts";
import { LANGUAGES, localizedPath } from "./languages.ts";
import type { Language } from "./languages.ts";
import { alternateLinks, escapeHtml, localizeHtml, renderEntryPage, SITE_ORIGIN } from "./localizeHtml.ts";
import type { EntryPage } from "./localizeHtml.ts";
import { VIEW_TITLES } from "./views.ts";

export interface EntryFile {
  /** Where it goes under dist/: "id/index.html", "id/courses/write-paper.html". */
  file: string;
  /** The URL path it serves, which is also its canonical. */
  path: string;
  html: string;
}

/** dist/-relative file for a path: "/id/" → "id/index.html", "/courses/a" → "courses/a.html". */
export function entryFileFor(path: string): string {
  if (path === "/") return "index.html";
  if (path.endsWith("/")) return `${path.slice(1)}index.html`;
  return `${path.slice(1)}.html`;
}

/** The English-only views, with the descriptions their sitemap entries carry. */
const ENGLISH_PAGES: { path: string; title: string; heading: string; description: string }[] = [
  {
    path: "/search",
    title: VIEW_TITLES.app,
    heading: "Search research papers",
    description:
      "Query research papers and live arXiv literature with AI relevance grading and verified citations.",
  },
  {
    path: "/write",
    title: VIEW_TITLES.write,
    heading: "Write a research paper",
    description:
      "Free paper editor with live LaTeX math, citations, cross-references, IEEE and APA templates, and PDF or LaTeX export.",
  },
  {
    path: "/privacy",
    title: VIEW_TITLES.legal,
    heading: "Privacy Policy",
    description:
      "Recommendica's privacy policy: what data the site processes, which services handle it, and how to reach us about it.",
  },
  {
    path: "/terms",
    title: VIEW_TITLES.legal,
    heading: "Terms of Service",
    description: "The terms for using Recommendica's research search, courses, and paper editor.",
  },
];

function englishPage(page: (typeof ENGLISH_PAGES)[number]): EntryPage {
  const url = `${SITE_ORIGIN}${page.path}`;
  return {
    path: page.path,
    language: "en",
    title: page.title,
    description: page.description,
    alternates: [
      `<link rel="alternate" hreflang="x-default" href="${url}" />`,
      `<link rel="alternate" hreflang="en" href="${url}" />`,
    ],
    locales: ["en"],
    main: `<main class="noscript-fallback">
        <h1>${escapeHtml(page.heading)}</h1>
        <p>${escapeHtml(page.description)}</p>
        <p><a href="/">Recommendica</a> · <a href="/courses">Research courses</a></p>
      </main>`,
  };
}

const totalMinutes = (course: Course) => course.lessons.reduce((sum, lesson) => sum + lesson.minutes, 0);

/** The courses in one language: their text, and the messages for the chrome. */
export interface CourseEdition {
  language: Language;
  courses: Course[];
  messages: Messages;
}

function coursePage(
  edition: CourseEdition,
  path: string,
  title: string,
  description: string,
  body: string,
): EntryPage {
  const { language, messages } = edition;
  return {
    path: localizedPath(path, language),
    language,
    title,
    description,
    alternates: alternateLinks(path),
    locales: LANGUAGES,
    main: `<main class="noscript-fallback">
        ${body}
      </main>`,
    messages: language === "en" ? undefined : messages,
  };
}

function catalogPage(edition: CourseEdition): EntryPage {
  const { language, courses, messages } = edition;
  const t = (key: string, vars?: Vars) => escapeHtml(translate(messages, key, vars));
  const lessons = courses.reduce((sum, course) => sum + course.lessons.length, 0);
  const cards = courses
    .map(
      (course) => `<section>
          <h2><a href="${localizedPath(`/courses/${course.id}`, language)}">${escapeHtml(course.title)}</a></h2>
          <p>${escapeHtml(course.description)}</p>
          <p>${t("courses.card_lessons", { count: course.lessons.length })} · ${t("courses.card_minutes", { count: totalMinutes(course) })}</p>
        </section>`,
    )
    .join("\n        ");
  return coursePage(
    edition,
    "/courses",
    translate(messages, "courses.doc_title"),
    translate(messages, "courses.intro"),
    `<header>
          <h1>${t("courses.hero_line1")} ${t("courses.hero_line2")}</h1>
          <p>${t("courses.intro")}</p>
          <p>${t("courses.meta_courses", { count: courses.length })} · ${t("courses.meta_lessons", { count: lessons })}</p>
        </header>
        ${cards}`,
  );
}

function courseOverviewPage(edition: CourseEdition, course: Course): EntryPage {
  const { language, messages } = edition;
  const t = (key: string, vars?: Vars) => escapeHtml(translate(messages, key, vars));
  const lessons = course.lessons
    .map(
      (lesson) =>
        `<li><a href="${localizedPath(`/courses/${course.id}/${lesson.id}`, language)}">${escapeHtml(lesson.title)}</a>: ${escapeHtml(lesson.objective)}</li>`,
    )
    .join("\n          ");
  return coursePage(
    edition,
    `/courses/${course.id}`,
    translate(messages, "courses.course_doc_title", { course: course.title }),
    course.description,
    `<nav><a href="${localizedPath("/courses", language)}">${t("courses.all_courses")}</a></nav>
        <header>
          <p>${escapeHtml(course.category)}</p>
          <h1>${escapeHtml(course.title)}</h1>
          <p>${escapeHtml(course.description)}</p>
          <p>${t("courses.card_lessons", { count: course.lessons.length })} · ${t("courses.card_minutes", { count: totalMinutes(course) })}</p>
        </header>
        <ol>
          ${lessons}
        </ol>
        <p><strong>${t("courses.outcome")}:</strong> ${escapeHtml(course.outcome)}</p>`,
  );
}

function lessonPage(edition: CourseEdition, course: Course, lesson: CourseLesson, index: number): EntryPage {
  const { language, messages } = edition;
  const t = (key: string, vars?: Vars) => escapeHtml(translate(messages, key, vars));
  const href = (item: CourseLesson) => localizedPath(`/courses/${course.id}/${item.id}`, language);
  const sections = lesson.sections
    .map((section) => {
      const points = section.points?.length
        ? `\n          <ul>${section.points.map((point) => `<li>${escapeHtml(point)}</li>`).join("")}</ul>`
        : "";
      return `<section>
          <h2>${escapeHtml(section.title)}</h2>
          <p>${escapeHtml(section.text)}</p>${points}
        </section>`;
    })
    .join("\n        ");
  const previous = course.lessons[index - 1];
  const next = course.lessons[index + 1];
  const pagination = [
    previous ? `<a href="${href(previous)}">← ${t("courses.previous_lesson")}</a>` : "",
    next ? `<a href="${href(next)}">${t("courses.next_lesson")} →</a>` : "",
  ]
    .filter(Boolean)
    .join(" · ");
  return coursePage(
    edition,
    `/courses/${course.id}/${lesson.id}`,
    translate(messages, "courses.lesson_doc_title", { lesson: lesson.title, course: course.title }),
    lesson.objective,
    `<nav><a href="${localizedPath("/courses", language)}">${t("courses.all_courses")}</a> › <a href="${localizedPath(`/courses/${course.id}`, language)}">${escapeHtml(course.title)}</a></nav>
        <article>
          <header>
            <p>${t("courses.lesson_of", { number: index + 1, total: course.lessons.length })} · ${t("courses.minutes", { count: lesson.minutes })}</p>
            <h1>${escapeHtml(lesson.title)}</h1>
            <p>${escapeHtml(lesson.objective)}</p>
          </header>
          ${sections}
          <section>
            <h2>${t("courses.in_practice")}: ${escapeHtml(lesson.example.title)}</h2>
            <p>${escapeHtml(lesson.example.text)}</p>
          </section>
          <section>
            <h2>${t("courses.exercise_heading")}</h2>
            <p>${escapeHtml(lesson.exercise)}</p>
          </section>
        </article>
        <nav>${pagination}</nav>`,
  );
}

/** Every course page in one language: the catalog, then each course and its lessons. */
export function coursePages(edition: CourseEdition): EntryPage[] {
  return [
    catalogPage(edition),
    ...edition.courses.flatMap((course) => [
      courseOverviewPage(edition, course),
      ...course.lessons.map((lesson, index) => lessonPage(edition, course, lesson, index)),
    ]),
  ];
}

/**
 * All entry files, from the built index.html. editions holds the courses and
 * messages in every language, English included.
 */
export function entryFiles(html: string, editions: Record<Language, CourseEdition>): EntryFile[] {
  const pages: EntryFile[] = [];
  const add = (page: EntryPage) =>
    pages.push({ file: entryFileFor(page.path), path: page.path, html: renderEntryPage(html, page) });

  for (const language of LANGUAGES) {
    const { messages, courses } = editions[language];
    const path = localizedPath("/", language);
    pages.push({ file: entryFileFor(path), path, html: localizeHtml(html, language, messages, courses.length) });
  }
  for (const language of LANGUAGES) coursePages(editions[language]).forEach(add);
  ENGLISH_PAGES.map(englishPage).forEach(add);
  return pages;
}
