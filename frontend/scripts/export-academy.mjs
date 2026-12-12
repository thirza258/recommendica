// Exports the curriculum's stable course/lesson identifiers and summaries for
// the backend Academy. Run from frontend/: node --experimental-strip-types
// scripts/export-academy.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { COURSES } from "../src/data/courses.ts";

const destination = fileURLToPath(
  new URL("../../backend/research_platform/data/academy.json", import.meta.url),
);
mkdirSync(fileURLToPath(new URL("../../backend/research_platform/data/", import.meta.url)), {
  recursive: true,
});

const catalog = COURSES.map((course) => ({
  id: course.id,
  title: course.title,
  category: course.category,
  description: course.description,
  published: true,
  lessons: course.lessons.map((lesson) => ({
    id: lesson.id,
    title: lesson.title,
    minutes: lesson.minutes,
    objective: lesson.objective,
    practicePrompt: lesson.practicePrompt || "",
  })),
}));

writeFileSync(destination, `${JSON.stringify(catalog, null, 2)}\n`);
console.log(`Wrote ${catalog.length} courses and ${catalog.reduce((n, c) => n + c.lessons.length, 0)} lessons to ${destination}`);