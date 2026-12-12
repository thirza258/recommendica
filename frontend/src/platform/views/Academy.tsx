import { useEffect, useState } from "react";
import { api, formatDate, post } from "../api";
import { useWorkspace } from "../context";
import type { AcademyCourse } from "../types";
import { Badge, EmptyState, ErrorBox, Loading } from "../ui";

const PRACTICAL_ROUTES: Record<string, { label: string; path: string }> = {
  "systematic-review": { label: "Open the review studio", path: "reviews" },
  "statistics-essentials": { label: "Open Statistics Lab", path: "labs" },
  "write-paper": { label: "Open Writing Studio", path: "writing" },
  "latex-essentials": { label: "Open Writing Studio", path: "writing" },
  "ai-in-research": { label: "Open Knowledge Graph", path: "knowledge" },
  "publish-research": { label: "Open Publication workspace", path: "publication" },
  "read-research": { label: "Open the library", path: "library" },
  "create-research": { label: "Open projects", path: "projects" },
  "research-step-by-step": { label: "Open projects", path: "projects" },
  "website-tutorial": { label: "Open academic search", path: "discovery" },
};

export default function Academy() {
  const { navigate, activeProject } = useWorkspace();
  const [courses, setCourses] = useState<AcademyCourse[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [openCourse, setOpenCourse] = useState("");
  const [notice, setNotice] = useState("");

  const load = () => {
    api<{ courses: AcademyCourse[]; note: string }>("/api/v1/academy/courses/")
      .then((data) => setCourses(data.courses))
      .catch(setError);
  };
  useEffect(load, []);

  const updateProgress = async (course: AcademyCourse, lessonId: string) => {
    const completed = new Set(course.progress?.completed_lessons || []);
    if (completed.has(lessonId)) completed.delete(lessonId);
    else completed.add(lessonId);
    try {
      const result = await post<{ certificate: boolean }>("/api/v1/academy/progress/", {
        course_id: course.id,
        completed_lessons: [...completed],
      });
      if (result.certificate) {
        setNotice(
          `Course completed. A completion certificate was recorded for “${course.title}”. It is not an accredited qualification.`,
        );
      }
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Learning</span>
          <h1>Research Academy</h1>
          <p>
            Ten stable courses, sixty lessons. Progress is stored server-side for signed-in
            researchers and practical lessons link into the real tools.
          </p>
        </div>
      </header>

      {!activeProject && (
        <div className="rp-notice">
          Practical exercises open project-based tools. Select or create a research project to use
          them end-to-end.
        </div>
      )}
      {error !== null && <ErrorBox error={error} onRetry={load} />}
      {notice && <div className="rp-notice">{notice}</div>}
      {courses.length === 0 && <Loading label="Loading the curriculum…" />}

      <div className="rp-course-grid">
        {courses.map((course) => {
          const completed = new Set(course.progress?.completed_lessons || []);
          const progress = course.lessons.length
            ? Math.round((completed.size / course.lessons.length) * 100)
            : 0;
          const route = PRACTICAL_ROUTES[course.id];
          return (
            <article key={course.id} className="rp-course-card">
              <div className="rp-course-top">
                <Badge>{course.category}</Badge>
                <span className="rp-muted">{course.lessons.length} lessons</span>
              </div>
              <h2>{course.title}</h2>
              <p>{course.description}</p>
              <div className="rp-progress">
                <span style={{ width: `${progress}%` }} />
              </div>
              <small>
                {completed.size}/{course.lessons.length} complete
                {course.progress?.certificate_issued_at
                  ? ` · certificate ${formatDate(course.progress.certificate_issued_at)}`
                  : ""}
              </small>
              <div className="rp-actions">
                <button
                  type="button"
                  className="rp-button rp-button-small"
                  onClick={() => setOpenCourse(openCourse === course.id ? "" : course.id)}
                >
                  {openCourse === course.id ? "Close lessons" : "Open lessons"}
                </button>
                {route && (
                  <button type="button" className="rp-button rp-button-small" onClick={() => navigate(route.path)}>
                    {route.label}
                  </button>
                )}
              </div>
              {openCourse === course.id && (
                <ul className="rp-lesson-list">
                  {course.lessons.map((lesson) => (
                    <li key={lesson.id}>
                      <label>
                        <input
                          type="checkbox"
                          checked={completed.has(lesson.id)}
                          onChange={() => void updateProgress(course, lesson.id)}
                        />
                        <span>
                          <strong>{lesson.title}</strong>
                          <small>
                            {lesson.minutes} min
                            {lesson.objectives?.[0] ? ` · ${lesson.objectives[0]}` : ""}
                          </small>
                          {lesson.practical_route && (
                            <small className="rp-muted">{lesson.practical_route}</small>
                          )}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          );
        })}
      </div>

      {courses.length === 0 && !error && (
        <EmptyState title="No courses">
          Run the <code>sync_academy</code> management command to load the curriculum.
        </EmptyState>
      )}
    </div>
  );
}