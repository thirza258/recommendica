/**
 * Interface language.
 *
 * English ships inside the bundle and is always the fallback, key by key. The
 * other languages live in public/locales/<code>.json. Messages use
 * single-brace placeholders: "Between {min} and {max}".
 *
 * <html lang> is App's to set, per view: only some views are translated.
 *
 * The URL decides the language: "/" and "/courses/…" are English, "/<code>/"
 * and "/<code>/courses/…" the others (see src/languages.ts), so each language
 * has addresses search engines can index. The build writes an entry page for
 * each with that language's messages inlined (scripts/localize-html.mjs), so
 * its first render is already translated. A reader who chose a language and
 * opens an unprefixed translated page ("/", "/courses") is moved to its
 * prefixed address; English-only pages (/write) keep theirs. There is no
 * guessing from the browser's languages: the content at a URL is the same for
 * every visitor, crawlers included.
 *
 * Like theme.ts, this module has no JSX and touches the DOM only inside guarded
 * functions, so plain Node can import it.
 */

import { useSyncExternalStore } from "react";
import en from "../public/locales/en.json" with { type: "json" };
import { isTranslatedPath, languageFromPath, localizedPath, normalizeLanguage } from "./languages.ts";
import type { Language } from "./languages.ts";

export { LANGUAGE_NAMES, LANGUAGE_TAGS, LANGUAGES, normalizeLanguage } from "./languages.ts";
export type { Language } from "./languages.ts";

export const LANGUAGE_STORAGE_KEY = "recommendica.language";

/** Id of the <script type="application/json"> a localized entry page inlines. */
export const INLINE_MESSAGES_ID = "i18n-messages";

export interface Messages {
  [key: string]: string | Messages;
}

export type Vars = Record<string, string | number>;

export const ENGLISH: Messages = en;

/** The URL's language wins; then the reader's stored choice; then English. */
export function pickLanguage(pathLanguage: Language | null, stored: unknown): Language {
  return pathLanguage ?? normalizeLanguage(stored) ?? "en";
}

function lookup(messages: Messages, key: string): string | undefined {
  let node: string | Messages | undefined = messages;
  for (const part of key.split(".")) {
    if (!node || typeof node !== "object") return undefined;
    node = node[part];
  }
  return typeof node === "string" ? node : undefined;
}

/** Fills {name} placeholders; a placeholder with no value is left as written. */
export function interpolate(template: string, vars?: Vars): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    vars[name] === undefined ? match : String(vars[name]),
  );
}

/** The message for key in messages, else in English, else the key itself. */
export function translate(messages: Messages, key: string, vars?: Vars): string {
  return interpolate(lookup(messages, key) ?? lookup(ENGLISH, key) ?? key, vars);
}

interface State {
  /** The language the reader chose; shown by pickers even while it loads. */
  requested: Language;
  /** The language whose messages are on screen. */
  language: Language;
  messages: Messages;
}

let state: State = { requested: "en", language: "en", messages: ENGLISH };
let started = false;
const listeners = new Set<() => void>();
const loaded = new Map<Language, Messages>([["en", ENGLISH]]);

function notify(): void {
  for (const listener of listeners) listener();
}

function update(next: Partial<State>): void {
  state = { ...state, ...next };
  notify();
}

function isMessages(value: unknown): value is Messages {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function localesBase(): string {
  return import.meta.env?.BASE_URL ?? "/";
}

/**
 * Fetches one language's messages, or null when they cannot be had. The
 * site's SPA fallback answers a missing file with index.html and status 200,
 * so the content type is checked before parsing.
 */
async function loadMessages(language: Language): Promise<Messages | null> {
  const cached = loaded.get(language);
  if (cached) return cached;
  try {
    const response = await fetch(`${localesBase()}locales/${language}.json`);
    if (!response.ok || !(response.headers.get("content-type") ?? "").includes("json")) return null;
    const messages: unknown = await response.json();
    if (!isMessages(messages)) return null;
    loaded.set(language, messages);
    return messages;
  } catch {
    return null;
  }
}

/** Shows requested once its messages arrive; English if they never do. */
async function show(requested: Language): Promise<void> {
  const messages = await loadMessages(requested);
  // A later choice made while this one loaded takes precedence.
  if (state.requested !== requested) return;
  if (messages) update({ language: requested, messages });
  else update({ language: "en", messages: ENGLISH });
}

/** Takes the messages a localized entry page carries, so no fetch is needed. */
function readInlineMessages(): void {
  const element = document.getElementById(INLINE_MESSAGES_ID);
  const language = normalizeLanguage(element?.dataset.lang);
  if (!element || !language) return;
  try {
    const messages: unknown = JSON.parse(element.textContent ?? "");
    if (isMessages(messages)) loaded.set(language, messages);
  } catch {
    // Malformed: the messages are fetched instead.
  }
}

function readStored(): string | null {
  try {
    return window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
  } catch {
    return null;
  }
}

function store(language: Language): void {
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
  } catch {
    // Storage is unavailable (private mode, blocked site data): the choice
    // still applies, for this page load only.
  }
}

/**
 * Puts the language in the address when the page has a localized version:
 * the landing page ("/" ↔ "/id/") and the courses ("/courses/…" ↔
 * "/id/courses/…"), or any path already carrying a prefix. Other pages
 * (/write, /search) exist in English only and keep their URL.
 * Replaces the history entry, so Back does not walk through languages.
 */
function relocate(language: Language): void {
  const { pathname, search, hash } = window.location;
  if (!isTranslatedPath(pathname) && !languageFromPath(pathname)) return;
  const target = localizedPath(pathname, language);
  if (target !== pathname) window.history.replaceState(window.history.state, "", `${target}${search}${hash}`);
}

/**
 * Picks the language, shows it, and follows changes made in other tabs. Safe
 * to call more than once; call it before the first render so App reads the
 * final URL.
 */
export function initI18n(): void {
  if (started || typeof window === "undefined") return;
  started = true;
  readInlineMessages();
  const pathLanguage = languageFromPath(window.location.pathname);
  const requested = pickLanguage(pathLanguage, readStored());
  // A reader who chose a language and comes back to "/" lands on its page.
  if (!pathLanguage) relocate(requested);

  const ready = loaded.get(requested);
  state = ready
    ? { requested, language: requested, messages: ready }
    : { requested, language: "en", messages: ENGLISH };
  if (!ready) void show(requested);

  window.addEventListener("storage", (event) => {
    // A null key means another tab cleared the whole storage area. A page
    // whose URL names its language keeps it.
    if (event.key !== LANGUAGE_STORAGE_KEY && event.key !== null) return;
    if (languageFromPath(window.location.pathname)) return;
    const next = pickLanguage(null, readStored());
    if (next === state.requested) return;
    update({ requested: next });
    void show(next);
  });
}

export function setLanguage(next: Language): void {
  initI18n();
  store(next);
  relocate(next);
  if (next === state.requested) return;
  update({ requested: next });
  void show(next);
}

function subscribe(listener: () => void): () => void {
  initI18n();
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getSnapshot(): State {
  return state;
}

export function useTranslation(): {
  t: (key: string, vars?: Vars) => string;
  language: Language;
  requested: Language;
} {
  const current = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  return {
    t: (key, vars) => translate(current.messages, key, vars),
    language: current.language,
    requested: current.requested,
  };
}
