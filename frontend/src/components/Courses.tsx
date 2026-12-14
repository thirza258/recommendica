import { useEffect, useMemo, useState } from "react";
import type { ComponentType } from "react";
import { COURSES } from "../data/courses";
import { localizeCourses } from "../data/courseText";
import type { TranslationTable } from "../data/courseText";
import { LANGUAGE_TAGS, useTranslation } from "../i18n";
import type { Language } from "../languages";
import {
  COURSE_PROGRESS_KEY,
  lessonHref,
  lessonKey,
  nextCourseLesson,
  parseCourseProgress,
  resolveLesson,
} from "../learning";
import CourseLessonReader from "./CourseLesson";
import TopBar from "./Topbar";
import {
  ArrowRightIcon,
  BookMarkIcon,
  ChartIcon,
  CheckIcon,
  GraduationCapIcon,
  LayersIcon,
  ListFilterIcon,
  PenLineIcon,
  SearchIcon,
  SendIcon,
  SigmaIcon,
  SparklesIcon,
} from "./Icons";
import "./Courses.css";

type CourseIcon = ComponentType<{ size?: number; className?: string }>;

/** Each course keeps its own icon; a course without one cycles the originals. */
const COURSE_ICONS: Record<string, CourseIcon> = {
  "create-research": BookMarkIcon,
  "research-step-by-step": LayersIcon,
  "website-tutorial": SearchIcon,
  "read-research": GraduationCapIcon,
  "systematic-review": ListFilterIcon,
  "statistics-essentials": ChartIcon,
  "write-paper": PenLineIcon,
  "latex-essentials": SigmaIcon,
  "publish-research": SendIcon,
  "ai-in-research": SparklesIcon,
};
const FALLBACK_ICONS: CourseIcon[] = [
  BookMarkIcon,
  LayersIcon,
  SearchIcon,
  GraduationCapIcon,
];
/** Courses.css tints `.course-icon--0` to `--3`; later cards reuse them in turn. */
const ICON_TONES = 4;
const totalLessons = COURSES.reduce(
  (sum, course) => sum + course.lessons.length,
  0,
);

// One chunk per language, loaded only for the language being read.
const TRANSLATIONS = import.meta.glob<TranslationTable>(
  "../data/curriculum/translations/*.json",
  { import: "default" },
);

/**
 * The courses in language, and the language they are actually in: English
 * until that language's translations have loaded, or if it has none.
 */
function useLocalizedCourses(language: Language) {
  const [loaded, setLoaded] = useState<{
    language: Language;
    table: TranslationTable;
  } | null>(null);
  useEffect(() => {
    const load =
      TRANSLATIONS[`../data/curriculum/translations/${language}.json`];
    if (language === "en" || !load) return;
    let live = true;
    load().then(
      (table) => {
        if (live) setLoaded({ language, table });
      },
      () => {
        // Offline or a stale chunk: the English text still reads fine.
      },
    );
    return () => {
      live = false;
    };
  }, [language]);
  const table = loaded?.language === language ? loaded.table : null;
  const courses = useMemo(() => localizeCourses(COURSES, table), [table]);
  return { courses, contentLanguage: table ? language : ("en" as const) };
}

interface CoursesProps {
  hash: string;
  onHome: () => void;
  onSearch: (prompt?: string) => void;
  onDonate?: () => void;
}

function Courses({ hash, onHome, onSearch, onDonate }: CoursesProps) {
  const { t, language } = useTranslation();
  const { courses, contentLanguage } = useLocalizedCourses(language);
  const [completed, setCompleted] = useState<string[]>(() => {
    try {
      return parseCourseProgress(
        window.localStorage.getItem(COURSE_PROGRESS_KEY),
      );
    } catch {
      return [];
    }
  });
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  // Routes resolve against the English ids; the text comes from the
  // localized copy of the same course and lesson.
  const found = resolveLesson(hash);
  const localCourse = found
    ? courses.find((course) => course.id === found.course.id)
    : undefined;
  const localLesson = localCourse?.lessons.find(
    (lesson) => lesson.id === found?.lesson.id,
  );
  const selection =
    localCourse && localLesson
      ? { course: localCourse, lesson: localLesson }
      : null;
  const routeCourse = courses.find(
    (c) => hash === `#courses/${c.id}` || hash === `/courses/${c.id}`,
  );
  const isCatalogRoute =
    hash === "#courses" ||
    hash === "/courses" ||
    hash === "" ||
    COURSES.some(
      (c) => hash === `#courses/${c.id}` || hash === `/courses/${c.id}`,
    );
  const isMissingLesson = !isCatalogRoute && !selection;
  const courseTitle = selection?.course.title ?? routeCourse?.title;
  const lessonTitle = selection?.lesson.title;
  const docTitle = lessonTitle
    ? t("courses.lesson_doc_title", {
        lesson: lessonTitle,
        course: courseTitle ?? "",
      })
    : courseTitle
      ? t("courses.course_doc_title", { course: courseTitle })
      : t("courses.doc_title");

  useEffect(() => {
    try {
      window.localStorage.setItem(
        COURSE_PROGRESS_KEY,
        JSON.stringify(completed),
      );
      setStorageUnavailable(false);
    } catch {
      setStorageUnavailable(true);
    }
  }, [completed]);

  useEffect(() => {
    document.title = docTitle;
  }, [docTitle]);

  useEffect(() => {
    document.getElementById("learning-heading")?.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [hash]);

  const completeLesson = (courseId: string, lessonId: string) => {
    const key = lessonKey(courseId, lessonId);
    setCompleted((previous) =>
      previous.includes(key) ? previous : [...previous, key],
    );
  };

  return (
    <div className="app-shell learning-shell">
      <a
        className="learning-skip-link"
        href="#learning-content"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("learning-content")?.focus();
        }}
      >
        {t("courses.skip_link")}
      </a>
      <TopBar
        status="idle"
        onHome={onHome}
        onSearch={() => onSearch()}
        onDonate={onDonate}
        isLearning
      />
      <main
        className="learning-main"
        id="learning-content"
        tabIndex={-1}
        lang={LANGUAGE_TAGS[contentLanguage]}
      >
        {selection ? (
          <CourseLessonReader
            key={lessonKey(selection.course.id, selection.lesson.id)}
            course={selection.course}
            lesson={selection.lesson}
            completed={completed}
            onComplete={completeLesson}
            onSearch={onSearch}
          />
        ) : (
          <>
            {isMissingLesson && (
              <p className="learning-notice" role="status">
                {t("courses.missing_lesson")}
              </p>
            )}
            <header className="learning-hero">
              <div>
                <p className="learning-eyebrow">
                  <GraduationCapIcon size={18} /> {t("courses.eyebrow")}
                </p>
                <h1 id="learning-heading" tabIndex={-1}>
                  {t("courses.hero_line1")} <br />
                  {t("courses.hero_line2")}
                </h1>
                <p className="learning-intro">{t("courses.intro")}</p>
                <div className="learning-meta">
                  <span>
                    {t("courses.meta_courses", { count: courses.length })}
                  </span>
                  <span>
                    {t("courses.meta_lessons", { count: totalLessons })}
                  </span>
                  <span>{t("courses.meta_pace")}</span>
                </div>
              </div>
              <aside className="learning-start">
                <SearchIcon size={24} />
                <p className="learning-eyebrow">{t("courses.start_eyebrow")}</p>
                <h2>{t("courses.start_title")}</h2>
                <p>{t("courses.start_body")}</p>
                <a
                  className="learning-text-link"
                  href={lessonHref("website-tutorial", "first-search")}
                >
                  {t("courses.start_link")} <ArrowRightIcon />
                </a>
              </aside>
            </header>

            <section
              className="learning-progress-overview"
              aria-label={t("courses.progress_label")}
            >
              <div>
                <strong>
                  {completed.length === totalLessons
                    ? t("courses.progress_all")
                    : completed.length
                      ? t("courses.progress_keep")
                      : t("courses.progress_journey")}
                </strong>
                <p>
                  {t("courses.progress_count", {
                    done: completed.length,
                    total: totalLessons,
                  })}
                </p>
              </div>
              <progress
                aria-label={t("courses.progress_bar")}
                value={completed.length}
                max={totalLessons}
              />
              <span className="learning-progress-percent">
                {Math.round((completed.length / totalLessons) * 100)}%
              </span>
            </section>

            <section aria-labelledby="course-catalog-heading">
              <div className="learning-section-heading">
                <h2 id="course-catalog-heading">
                  {t("courses.catalog_heading")}
                </h2>
                <p>{t("courses.catalog_subtitle")}</p>
              </div>
              <div className="course-grid">
                {courses.map((course, index) => {
                  const Icon =
                    COURSE_ICONS[course.id] ??
                    FALLBACK_ICONS[index % FALLBACK_ICONS.length];
                  const count = course.lessons.filter((lesson) =>
                    completed.includes(lessonKey(course.id, lesson.id)),
                  ).length;
                  const next = nextCourseLesson(course, completed);
                  const finished = count === course.lessons.length;
                  return (
                    <article className="course-card" key={course.id}>
                      <div className="course-card-top">
                        <span
                          className={`course-icon course-icon--${index % ICON_TONES}`}
                        >
                          <Icon size={24} />
                        </span>
                        <span className="learning-eyebrow">
                          {t("courses.card_eyebrow", {
                            number: String(index + 1).padStart(2, "0"),
                            category: course.category,
                          })}
                        </span>
                      </div>
                      <h3>{course.title}</h3>
                      <p className="course-card-description">
                        {course.description}
                      </p>
                      <p className="learning-meta">
                        {t("courses.card_lessons", {
                          count: course.lessons.length,
                        })}{" "}
                        <span aria-hidden="true">·</span>{" "}
                        {t("courses.card_minutes", {
                          count: course.lessons.reduce(
                            (sum, lesson) => sum + lesson.minutes,
                            0,
                          ),
                        })}
                      </p>
                      <ol className="course-preview-lessons">
                        {course.lessons.map((lesson) => (
                          <li key={lesson.id}>{lesson.title}</li>
                        ))}
                      </ol>
                      <p className="course-outcome">
                        <strong>{t("courses.outcome")}</strong>
                        {course.outcome}
                      </p>
                      <div className="course-card-footer">
                        <span
                          className={
                            finished
                              ? "learning-completed"
                              : "course-card-count"
                          }
                        >
                          {finished && <CheckIcon />}
                          {finished
                            ? t("courses.completed")
                            : t("courses.card_count", {
                                done: count,
                                total: course.lessons.length,
                              })}
                        </span>
                        <a
                          className="learning-text-link"
                          href={lessonHref(course.id, next.id)}
                          aria-label={t(
                            finished
                              ? "courses.review_course_label"
                              : count
                                ? "courses.continue_course_label"
                                : "courses.start_course_label",
                            { title: course.title },
                          )}
                        >
                          {finished
                            ? t("courses.review_course")
                            : count
                              ? t("courses.continue_course")
                              : t("courses.start_course")}
                          <ArrowRightIcon />
                        </a>
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>
          </>
        )}
        <p
          className="learning-storage-note"
          role={storageUnavailable ? "status" : undefined}
        >
          {storageUnavailable
            ? t("courses.storage_unavailable")
            : t("courses.storage_note")}
        </p>
      </main>
    </div>
  );
}

export default Courses;
