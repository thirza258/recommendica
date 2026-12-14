import { useRef, useState } from "react";
import type { Course, CourseLesson } from "../data/courses";
import { useTranslation } from "../i18n";
import { lessonHref, lessonKey } from "../learning";
import {
  ArrowRightIcon,
  CheckIcon,
  ChevronRightIcon,
  ExternalLinkIcon,
  GraduationCapIcon,
} from "./Icons";

interface CourseLessonProps {
  course: Course;
  lesson: CourseLesson;
  completed: string[];
  onComplete: (courseId: string, lessonId: string) => void;
  onSearch: (prompt: string) => void;
}

function CourseLessonReader({
  course,
  lesson,
  completed,
  onComplete,
  onSearch,
}: CourseLessonProps) {
  const [answer, setAnswer] = useState<number | null>(null);
  const [checked, setChecked] = useState(false);
  const nextLessonRef = useRef<HTMLAnchorElement>(null);
  const { t } = useTranslation();
  const index = course.lessons.findIndex((item) => item.id === lesson.id);
  const isComplete = completed.includes(lessonKey(course.id, lesson.id));
  const completedCount = course.lessons.filter((item) =>
    completed.includes(lessonKey(course.id, item.id)),
  ).length;
  const courseComplete = completedCount === course.lessons.length;
  const passed = checked && answer === lesson.quiz.answer;
  const previous = course.lessons[index - 1];
  const next = course.lessons[index + 1];
  const practicePrompt = lesson.practicePrompt;

  return (
    <>
      <nav className="learning-breadcrumb" aria-label={t("courses.breadcrumb")}>
        <a href="#courses">{t("courses.all_courses")}</a>
        <ChevronRightIcon />
        <span>{course.title}</span>
      </nav>
      <div className="lesson-layout">
        <aside className="course-outline" aria-label={t("courses.outline")}>
          <p className="learning-eyebrow">{course.category}</p>
          <h2>{course.title}</h2>
          <p className="course-outline-progress">
            {t("courses.progress_count", {
              done: completedCount,
              total: course.lessons.length,
            })}
          </p>
          <progress
            aria-label={t("courses.completion_label", { title: course.title })}
            value={completedCount}
            max={course.lessons.length}
          />
          <nav aria-label={t("courses.lessons_nav")}>
            <ol>
              {course.lessons.map((item, lessonIndex) => {
                const done = completed.includes(lessonKey(course.id, item.id));
                return (
                  <li key={item.id}>
                    <a
                      href={lessonHref(course.id, item.id)}
                      aria-current={item.id === lesson.id ? "step" : undefined}
                    >
                      <span
                        className={`lesson-number${done ? " lesson-number--done" : ""}`}
                      >
                        {done ? (
                          <CheckIcon size={18} />
                        ) : (
                          String(lessonIndex + 1).padStart(2, "0")
                        )}
                      </span>
                      <span>
                        {item.title}
                        <small>
                          {t("courses.minutes", { count: item.minutes })}
                          {done ? ` · ${t("courses.completed")}` : ""}
                        </small>
                      </span>
                    </a>
                  </li>
                );
              })}
            </ol>
          </nav>
          <p className="course-outline-tip">{t("courses.outline_tip")}</p>
        </aside>

        <article className="lesson-article">
          <header className="lesson-header">
            <p className="learning-eyebrow">
              {t("courses.lesson_of", {
                number: index + 1,
                total: course.lessons.length,
              })}{" "}
              <span aria-hidden="true">/</span>{" "}
              {t("courses.minutes", { count: lesson.minutes })}
            </p>
            <h1 id="learning-heading" tabIndex={-1}>
              {lesson.title}
            </h1>
            <p className="lesson-objective">{lesson.objective}</p>
          </header>
          {lesson.sections.map((section) => (
            <section className="lesson-section" key={section.title}>
              <h2>{section.title}</h2>
              <p>{section.text}</p>
              {section.points && (
                <ul>
                  {section.points.map((point) => (
                    <li key={point}>{point}</li>
                  ))}
                </ul>
              )}
            </section>
          ))}
          <aside
            className="lesson-example"
            aria-label={t("courses.worked_example")}
          >
            <p className="learning-eyebrow">{t("courses.in_practice")}</p>
            <h2>{lesson.example.title}</h2>
            <p>{lesson.example.text}</p>
          </aside>
          <section
            className="lesson-exercise"
            aria-labelledby="exercise-heading"
          >
            <p className="learning-eyebrow">
              <GraduationCapIcon size={18} /> {t("courses.make_it_yours")}
            </p>
            <h2 id="exercise-heading">{t("courses.exercise_heading")}</h2>
            <p>{lesson.exercise}</p>
            {practicePrompt && (
              <button
                className="ghost-button"
                type="button"
                onClick={() => onSearch(practicePrompt)}
              >
                {t("courses.try_in_search")} <ArrowRightIcon />
              </button>
            )}
          </section>
          <form
            className="lesson-quiz"
            onSubmit={(event) => {
              event.preventDefault();
              if (answer !== null) setChecked(true);
            }}
          >
            <p className="learning-eyebrow">
              {t("courses.check_understanding")}
            </p>
            <fieldset aria-describedby={checked ? "quiz-feedback" : undefined}>
              <legend>{lesson.quiz.question}</legend>
              {lesson.quiz.options.map((option, optionIndex) => (
                <label
                  className={`quiz-option${answer === optionIndex ? " quiz-option--selected" : ""}`}
                  key={option}
                >
                  <input
                    type="radio"
                    name="lesson-answer"
                    value={optionIndex}
                    checked={answer === optionIndex}
                    onChange={() => {
                      setAnswer(optionIndex);
                      setChecked(false);
                    }}
                  />
                  <span>{option}</span>
                </label>
              ))}
            </fieldset>
            <button
              type="submit"
              className="ghost-button"
              disabled={answer === null}
            >
              {t("courses.check_answer")}
            </button>
            {checked && (
              <div
                id="quiz-feedback"
                className={`quiz-feedback${passed ? " quiz-feedback--correct" : ""}`}
                role="status"
              >
                <strong>
                  {passed ? t("courses.correct") : t("courses.incorrect")}
                </strong>
                <p>{lesson.quiz.explanation}</p>
              </div>
            )}
          </form>
          <div className="lesson-completion" aria-live="polite">
            {isComplete ? (
              <p className="learning-completed">
                <CheckIcon size={20} /> {t("courses.lesson_completed")}
              </p>
            ) : (
              <>
                <button
                  type="button"
                  className="primary-button"
                  disabled={!passed}
                  onClick={() => {
                    onComplete(course.id, lesson.id);
                    nextLessonRef.current?.focus();
                  }}
                >
                  {t("courses.mark_complete")} <CheckIcon size={18} />
                </button>
                <p>
                  {passed ? t("courses.passed_hint") : t("courses.quiz_hint")}
                </p>
              </>
            )}
          </div>
          {courseComplete && (
            <section
              className="course-finished"
              aria-labelledby="course-finished-heading"
            >
              <GraduationCapIcon size={28} />
              <h2 id="course-finished-heading">
                {t("courses.finished_heading")}
              </h2>
              <p>{t("courses.finished_body", { title: course.title })}</p>
              <a href="#courses" className="learning-text-link">
                {t("courses.explore_other")} <ArrowRightIcon />
              </a>
            </section>
          )}
          <nav
            className="lesson-pagination"
            aria-label={t("courses.lesson_navigation")}
          >
            {previous ? (
              <a href={lessonHref(course.id, previous.id)}>
                ← {t("courses.previous_lesson")}
              </a>
            ) : (
              <a href="#courses">← {t("courses.all_courses")}</a>
            )}
            {next ? (
              <a ref={nextLessonRef} href={lessonHref(course.id, next.id)}>
                {t("courses.next_lesson")} <ArrowRightIcon />
              </a>
            ) : (
              <a ref={nextLessonRef} href="#courses">
                {t("courses.back_to_courses")} <ArrowRightIcon />
              </a>
            )}
          </nav>
          {course.resources.length > 0 && (
            <aside
              className="lesson-resources"
              aria-label={t("courses.further_reading")}
            >
              <h2>{t("courses.continue_reading")}</h2>
              <ul>
                {course.resources.map((resource) => (
                  <li key={resource.url}>
                    <a
                      href={resource.url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {/* Titles of English pages; never translated. */}
                      <span lang="en">{resource.title}</span>
                      <ExternalLinkIcon />
                      <span className="visually-hidden">
                        {" "}
                        {t("courses.new_tab")}
                      </span>
                    </a>
                  </li>
                ))}
              </ul>
            </aside>
          )}
        </article>
      </div>
    </>
  );
}

export default CourseLessonReader;
