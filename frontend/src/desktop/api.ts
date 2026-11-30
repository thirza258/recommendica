/**
 * `window.recommendicaDesktop`: what the Python shell can ask of the page.
 *
 * Calls that take a `requestId` (always the first argument) work
 * asynchronously and answer through
 * `DesktopHost.deliver(requestId, json)` with `{ ok: true, value }` or
 * `{ ok: false, error }`, because Qt's runJavaScript cannot await a promise.
 */

import { documentHref, documentIdFromRoute, WRITE_HOME_HREF } from "../write/routes.ts";
import type { PaperDocument } from "../write/documents.ts";
import { dispatchDesktopCommand } from "../write/desktopCommands.ts";
import type { DesktopCommand } from "../write/desktopCommands.ts";
import { setPendingNotice } from "../write/pendingNotice.ts";
import type { DesktopHost } from "./bridge.ts";
import type { DesktopStore } from "./desktopStore.ts";

interface StagedFile {
  /** Path inside the import (a folder's relative path, or the file name). */
  path: string;
  /** Where the shell serves the file's bytes for this import only. */
  url: string;
  type: string;
}

export interface DesktopApi {
  currentDocumentId(): string;
  open(id: string): void;
  home(): void;
  /** Runs a command in the open editor; false when no editor handled it. */
  command(json: string): boolean;
  flush(requestId: string): void;
  visualContent(requestId: string, id: string): void;
  latexProject(requestId: string, id: string): void;
  importStaged(requestId: string, manifestJson: string): void;
  roundTrip(requestId: string, id: string): void;
}

declare global {
  interface Window {
    recommendicaDesktop?: DesktopApi;
  }
}

/** The paper as the visual editor and the desktop's engine see it. */
function visualValue(doc: PaperDocument, notice: string) {
  return { title: doc.title, settings: doc.settings, content: doc.content, bib: doc.bib, preamble: doc.latexPreamble ?? "", notice };
}

async function requireDocument(store: DesktopStore, id: string): Promise<PaperDocument> {
  const doc = await store.get(id);
  if (!doc) throw new Error("That paper is no longer in your library.");
  return doc;
}

export function installDesktopApi(host: DesktopHost, store: DesktopStore): void {
  const answer = (requestId: string, task: () => Promise<unknown>) => {
    task().then(
      (value) => host.deliver(requestId, JSON.stringify({ ok: true, value })),
      (error: unknown) => host.deliver(requestId, JSON.stringify({ ok: false, error: error instanceof Error ? error.message : String(error) })),
    );
  };

  window.recommendicaDesktop = {
    currentDocumentId: () => documentIdFromRoute(window.location.hash) ?? "",
    open: (id) => {
      window.location.hash = documentHref(id).replace(/^#/, "");
    },
    home: () => {
      window.location.hash = WRITE_HOME_HREF.replace(/^#/, "");
    },
    command: (json) => {
      const command = JSON.parse(json) as DesktopCommand;
      return dispatchDesktopCommand(command);
    },
    flush: (requestId) =>
      answer(
        requestId,
        () =>
          new Promise<boolean>((resolve) => {
            // Nothing to save when no editor is open.
            const handled = dispatchDesktopCommand({ type: "flush", done: () => resolve(true) });
            if (!handled) resolve(false);
          }),
      ),
    // The paper as the visual editor sees it. LaTeX papers go through the
    // same lossless conversion as the editor's own mode switch, unsaved.
    visualContent: (requestId, id) =>
      answer(requestId, async () => {
        const doc = await requireDocument(store, id);
        if (doc.kind === "visual") return visualValue(doc, "");
        const [{ switchToVisual }, check] = await Promise.all([import("../write/modeSwitch.ts"), import("../write/visual/contentCheck.ts")]);
        const result = await switchToVisual(doc, { validBlock: check.validBlock });
        return visualValue(result.document, result.notice);
      }),
    // The paper as a LaTeX project: main.tex, other files, and figures.
    latexProject: (requestId, id) =>
      answer(requestId, async () => {
        let doc = await requireDocument(store, id);
        let notice = "";
        if (doc.kind === "visual") {
          const { switchToLatex } = await import("../write/modeSwitch.ts");
          const result = await switchToLatex(doc);
          doc = result.document;
          notice = result.notice;
        }
        return { title: doc.title, settings: doc.settings, source: doc.source, files: doc.files, assets: doc.assets, notice };
      }),
    // PRD §17: the paper's visual model before and after a full LaTeX round
    // trip. Cached conversions are dropped so both directions really run.
    roundTrip: (requestId, id) =>
      answer(requestId, async () => {
        const doc = await requireDocument(store, id);
        const [{ switchToLatex, switchToVisual }, check] = await Promise.all([import("../write/modeSwitch.ts"), import("../write/visual/contentCheck.ts")]);
        const toVisual = (from: PaperDocument) => switchToVisual({ ...from, kind: "latex", content: null, sync: undefined }, { validBlock: check.validBlock });
        const first = doc.kind === "visual" ? { document: doc, notice: "" } : await toVisual(doc);
        const latex = await switchToLatex({ ...first.document, kind: "visual", sync: undefined });
        const second = await toVisual(latex.document);
        return {
          title: doc.title,
          before: visualValue(first.document, first.notice),
          after: visualValue(second.document, second.notice),
          latex: latex.document.source,
          notices: [first.notice, latex.notice, second.notice].filter(Boolean),
        };
      }),
    // Files chosen in the native File > Import dialog, run through the same
    // importer as the Write home page, then opened.
    importStaged: (requestId, manifestJson) =>
      answer(requestId, async () => {
        const manifest = JSON.parse(manifestJson) as StagedFile[];
        const uploads = await Promise.all(
          manifest.map(async (entry) => {
            const response = await fetch(entry.url);
            if (!response.ok) throw new Error(`“${entry.path}” could not be read.`);
            const blob = await response.blob();
            const name = entry.path.split("/").pop() || entry.path;
            return { path: entry.path, file: new File([blob], name, { type: entry.type || blob.type }) };
          }),
        );
        const importing = await import("../write/importing/index.ts");
        const outcome = await importing.importUploads(uploads);
        await store.put(outcome.doc);
        setPendingNotice(outcome.doc.id, outcome.notice);
        window.location.hash = documentHref(outcome.doc.id).replace(/^#/, "");
        return { id: outcome.doc.id, title: outcome.doc.title, notice: outcome.notice };
      }),
  };
}
