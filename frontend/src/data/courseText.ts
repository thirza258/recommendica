/**
 * The translatable text of the curriculum, and the curriculum in another
 * language.
 *
 * Translations are string tables, one per language, in
 * src/data/curriculum/translations/<code>.json: { "<English>": "<translated>" }.
 * Keyed by the English text, not by position, so editing a lesson can never
 * attach a translation to the wrong sentence: a changed sentence simply shows
 * in English until `npm run translate` (scripts/translate.mjs) fills it in, and
 * a reviewer can correct any entry by editing its value.
 *
 * Ids, URLs, minutes and quiz answers are never translated, and neither are
 * resource titles (they name the English pages the links open) or practice
 * prompts (they run as searches over English literature).
 */

import type { Course, CourseLesson } from "./curriculum/types.ts";

export type TranslationTable = Record<string, string>;

function lessonStrings(lesson: CourseLesson): string[] {
  return [
    lesson.title,
    lesson.objective,
    ...lesson.sections.flatMap((section) => [section.title, section.text, ...(section.points ?? [])]),
    lesson.example.title,
    lesson.example.text,
    lesson.exercise,
    lesson.quiz.question,
    ...lesson.quiz.options,
    lesson.quiz.explanation,
  ];
}

/** Every distinct translatable string in the courses, in curriculum order. */
export function courseStrings(courses: readonly Course[]): string[] {
  const all = courses.flatMap((course) => [
    course.title,
    course.category,
    course.description,
    course.outcome,
    ...course.lessons.flatMap(lessonStrings),
  ]);
  return [...new Set(all.filter((text) => text.trim()))];
}

function localizeLesson(lesson: CourseLesson, tr: (text: string) => string): CourseLesson {
  return {
    ...lesson,
    title: tr(lesson.title),
    objective: tr(lesson.objective),
    sections: lesson.sections.map((section) => ({
      ...section,
      title: tr(section.title),
      text: tr(section.text),
      ...(section.points ? { points: section.points.map(tr) } : {}),
    })),
    example: { title: tr(lesson.example.title), text: tr(lesson.example.text) },
    exercise: tr(lesson.exercise),
    quiz: {
      ...lesson.quiz,
      question: tr(lesson.quiz.question),
      options: lesson.quiz.options.map(tr),
      explanation: tr(lesson.quiz.explanation),
    },
  };
}

/** The courses with every string the table translates replaced; the rest stay English. */
export function localizeCourses(courses: readonly Course[], table: TranslationTable | null): Course[] {
  if (!table) return [...courses];
  const tr = (text: string) => table[text] || text;
  return courses.map((course) => ({
    ...course,
    title: tr(course.title),
    category: tr(course.category),
    description: tr(course.description),
    outcome: tr(course.outcome),
    lessons: course.lessons.map((lesson) => localizeLesson(lesson, tr)),
  }));
}
