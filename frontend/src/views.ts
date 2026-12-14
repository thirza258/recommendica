import { isWriteRoute } from "./write/routes.ts";

/**
 * Top-level view routing. Kept apart from the course helpers so the main
 * bundle can route to the courses view without loading the curriculum.
 */
export type View = "landing" | "app" | "courses" | "write" | "legal" | "workspace";

/**
 * Document titles of the English-only views. The landing page and the
 * courses take theirs from the messages (meta.title, courses.*_doc_title).
 * The build writes these into each view's entry page too (src/entryPages.ts).
 */
export const VIEW_TITLES: Record<Exclude<View, "landing" | "courses">, string> = {
  app: "Search papers — Recommendica",
  write: "Write a paper — Recommendica",
  legal: "Privacy Policy & Terms of Service — Recommendica",
  workspace: "Research workspace — Recommendica",
};

export function viewFromHash(hash: string): View {
  const clean = hash.trim();
  const pathOnly = clean.split("?")[0];
  if (
    clean.startsWith("#/verify-email") ||
    clean.startsWith("/verify-email") ||
    clean.startsWith("#verify-email") ||
    clean.startsWith("#/reset-password") ||
    clean.startsWith("#reset-password") ||
    clean.startsWith("#/invitation") ||
    clean.startsWith("#invitation")
  ) {
    return "workspace";
  }
  if (
    clean === "#workspace" ||
    clean === "/workspace" ||
    clean.startsWith("#workspace/") ||
    clean.startsWith("/workspace/") ||
    pathOnly === "#workspace" ||
    pathOnly === "/workspace"
  ) {
    return "workspace";
  }
  if (
    clean === "#privacy" ||
    clean === "/privacy" ||
    clean === "#terms" ||
    clean === "/terms" ||
    clean === "#legal" ||
    clean === "/legal" ||
    pathOnly === "#privacy" ||
    pathOnly === "/privacy" ||
    pathOnly === "#terms" ||
    pathOnly === "/terms" ||
    pathOnly === "#legal" ||
    pathOnly === "/legal"
  ) {
    return "legal";
  }
  if (
    clean === "#search" ||
    clean === "/search" ||
    clean.startsWith("#search?") ||
    clean.startsWith("/search?") ||
    pathOnly === "#search" ||
    pathOnly === "/search"
  ) {
    return "app";
  }
  if (
    clean === "#courses" ||
    clean === "/courses" ||
    clean.startsWith("#courses/") ||
    clean.startsWith("/courses/") ||
    pathOnly === "#courses" ||
    pathOnly === "/courses" ||
    pathOnly.startsWith("#courses/") ||
    pathOnly.startsWith("/courses/")
  ) {
    return "courses";
  }
  if (isWriteRoute(clean)) return "write";
  return "landing";
}
