/**
 * Papers stored by Recommendica Desktop: visual papers as `.rec` packages and
 * LaTeX papers as plain project folders on disk. The shell owns the files;
 * this adapter speaks the editor's `DocumentStore` interface over the bridge.
 */

import { normalizeDocument, normalizeSummary } from "../write/documents.ts";
import type { DocumentSummary, PaperDocument } from "../write/documents.ts";
import type { DocumentStore, StorePlace } from "../write/storage.ts";
import type { DesktopHost } from "./bridge.ts";

function parse(json: string): unknown {
  try {
    return JSON.parse(json);
  } catch {
    return null;
  }
}

const DESKTOP_PLACE: StorePlace = {
  savedWhere: "on this computer",
  note: "Papers are saved as files on this computer — no account, no upload. LaTeX papers are ordinary project folders that any TeX tool can open.",
  removal: "from your papers. Its files move to the Backups folder; a project folder you opened from disk is left where it is.",
  removeLabel: "Remove",
  missingTitle: "This paper is not in your library",
  missingBody: "It may have been removed. Removed papers are kept in the Backups folder of your Recommendica folder.",
  changedElsewhere: "This paper's files changed outside Recommendica. Reload to see the changes, or keep yours: saving here overwrites them.",
};

export class DesktopStore implements DocumentStore {
  readonly persistent = true;
  readonly place = DESKTOP_PLACE;
  private readonly listeners = new Set<(id: string) => void>();

  constructor(private readonly host: DesktopHost) {
    // Only changes made outside this page arrive here: an edit to main.tex in
    // another program, a restored version, or an import from the File menu.
    host.onDocumentChanged((id) => this.listeners.forEach((listener) => listener(id)));
  }

  async list(): Promise<DocumentSummary[]> {
    const value = parse(await this.host.listDocuments());
    if (!Array.isArray(value)) return [];
    return value.map(normalizeSummary).filter((summary): summary is DocumentSummary => summary !== null);
  }

  async get(id: string): Promise<PaperDocument | null> {
    return normalizeDocument(parse(await this.host.getDocument(id)));
  }

  async put(doc: PaperDocument): Promise<void> {
    const problem = await this.host.putDocument(JSON.stringify(doc));
    if (problem) throw new Error(problem);
  }

  async remove(id: string): Promise<void> {
    const problem = await this.host.removeDocument(id);
    if (problem) throw new Error(problem);
  }

  subscribe(listener: (id: string) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }
}
