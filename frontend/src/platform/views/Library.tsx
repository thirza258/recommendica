import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api, del, formatDate, getToken, post, upload } from "../api";
import { useWorkspace } from "../context";
import type { DocumentRecord, LibraryRecord, Page } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Modal, Panel, Tabs, statusTone } from "../ui";

type Tab = "papers" | "documents" | "reader";

export default function Library() {
  const { activeProject } = useWorkspace();
  const [tab, setTab] = useState<Tab>("papers");
  const [items, setItems] = useState<LibraryRecord[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const [activeDocument, setActiveDocument] = useState<DocumentRecord | null>(null);
  const [showImport, setShowImport] = useState(false);
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Array<Record<string, unknown>>>([]);

  const load = async () => {
    setError(null);
    try {
      const [library, docs] = await Promise.all([
        api<Page<LibraryRecord>>(
          activeProject
            ? `/api/v1/library/?project_id=${activeProject.id}`
            : "/api/v1/library/",
        ),
        api<Page<DocumentRecord>>(
          activeProject
            ? `/api/v1/library/documents/?project_id=${activeProject.id}`
            : "/api/v1/library/documents/",
        ),
      ]);
      setItems(library.results);
      setDocuments(docs.results);
    } catch (caught) {
      setError(caught);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProject?.id]);

  const searchLibrary = async (event: FormEvent) => {
    event.preventDefault();
    if (!query.trim()) return;
    const params = new URLSearchParams({ q: query });
    if (activeProject) params.set("project_id", activeProject.id);
    try {
      const result = await api<{ results: Array<Record<string, unknown>> }>(
        `/api/v1/library/search/?${params.toString()}`,
      );
      setSearchResults(result.results);
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Research library</span>
          <h1>Papers and documents</h1>
          <p>
            {activeProject
              ? `Collections and documents for ${activeProject.title}.`
              : "All accessible library records."}
          </p>
        </div>
        <div className="rp-actions">
          <button type="button" className="rp-button rp-button-primary" onClick={() => setShowImport(true)}>
            Import references
          </button>
        </div>
      </header>

      <Tabs
        tabs={[
          { id: "papers", label: "Library", count: items.length },
          { id: "documents", label: "Documents", count: documents.length },
          { id: "reader", label: "Reader" },
        ]}
        active={tab}
        onChange={(id) => setTab(id as Tab)}
      />

      {error !== null && <ErrorBox error={error} onRetry={load} />}
      {notice && <div className="rp-notice">{notice}</div>}

      {tab === "papers" && (
        <>
          <Panel title="Search within the library">
            <form className="rp-inline-form" onSubmit={searchLibrary}>
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search indexed passages"
              />
              <button type="submit" className="rp-button">
                Search
              </button>
            </form>
            {searchResults.length > 0 && (
              <ul className="rp-list">
                {searchResults.map((result) => (
                  <li key={String(result.id)}>
                    <div>
                      <strong>{String(result.paper_title || result.document_title || "Passage")}</strong>
                      <small>
                        page {String(result.page_number ?? "—")} · score{" "}
                        {String(result.score ?? "—")}
                      </small>
                      <p className="rp-excerpt">{String(result.text || "")}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Library records">
            {items.length === 0 ? (
              <EmptyState title="The library is empty">
                Import a DOI or BibTeX file, or upload a PDF in the Documents tab.
              </EmptyState>
            ) : (
              <ul className="rp-list">
                {items.map((item) => (
                  <li key={item.id}>
                    <div>
                      <strong>{item.paper_detail.canonical_title}</strong>
                      <small>
                        {item.paper_detail.authors.map((author) => author.name).join(", ")}
                        {item.paper_detail.publication_year
                          ? ` · ${item.paper_detail.publication_year}`
                          : ""}
                      </small>
                      <div className="rp-chip-row">
                        {item.paper_detail.doi && (
                          <span className="rp-mono">{item.paper_detail.doi}</span>
                        )}
                        {item.paper_detail.open_access && <Badge tone="success">open access</Badge>}
                        <Badge>{item.paper_detail.metadata_status}</Badge>
                      </div>
                    </div>
                    {item.document_detail && (
                      <button
                        type="button"
                        className="rp-button rp-button-small"
                        onClick={() => {
                          setActiveDocument(item.document_detail);
                          setTab("reader");
                        }}
                      >
                        Read
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </>
      )}

      {tab === "documents" && (
        <Panel
          title="Documents"
          actions={
            <button type="button" className="rp-button" onClick={() => setShowImport(true)}>
              Upload file
            </button>
          }
        >
          {documents.length === 0 ? (
            <EmptyState title="No documents">
              Upload a PDF or text file; ingestion runs as a background job with retry support.
            </EmptyState>
          ) : (
            <ul className="rp-list">
              {documents.map((document) => (
                <li key={document.id}>
                  <div>
                    <strong>{document.original_filename}</strong>
                    <small>
                      <Badge tone={statusTone(document.processing_status)}>
                        {document.processing_status}
                      </Badge>{" "}
                      {document.page_count || 0} pages · {document.passage_count} passages ·{" "}
                      {formatDate(document.created_at)}
                    </small>
                    {document.processing_error && (
                      <p className="rp-error-inline">{document.processing_error}</p>
                    )}
                  </div>
                  <div className="rp-actions">
                    <button
                      type="button"
                      className="rp-button rp-button-small"
                      onClick={() => {
                        setActiveDocument(document);
                        setTab("reader");
                      }}
                    >
                      Open
                    </button>
                    {["failed", "cancelled"].includes(document.processing_status) && (
                      <button
                        type="button"
                        className="rp-button rp-button-small"
                        onClick={async () => {
                          await post(`/api/v1/library/documents/${document.id}/retry/`, {});
                          setNotice("Ingestion restarted.");
                          void load();
                        }}
                      >
                        Retry
                      </button>
                    )}
                    <button
                      type="button"
                      className="rp-button rp-button-small rp-button-danger"
                      onClick={async () => {
                        if (!window.confirm("Delete this document and its private file?")) return;
                        await del(`/api/v1/library/documents/${document.id}/`);
                        void load();
                      }}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      )}

      {tab === "reader" && (
        <Reader
          document={activeDocument}
          onSelect={setActiveDocument}
          documents={documents}
        />
      )}

      {showImport && (
        <ImportModal
          projectId={activeProject?.id || ""}
          onClose={() => setShowImport(false)}
          onDone={() => {
            setShowImport(false);
            setNotice("Import started. New library records will appear shortly.");
            void load();
          }}
        />
      )}
    </div>
  );
}

function ImportModal({
  projectId,
  onClose,
  onDone,
}: {
  projectId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [mode, setMode] = useState<"doi" | "bibtex" | "file">("doi");
  const [value, setValue] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "doi") {
        await post("/api/v1/library/import/", {
          format: "doi",
          doi: value,
          project_id: projectId || undefined,
        });
      } else if (mode === "bibtex") {
        await post("/api/v1/library/import/", {
          format: "bibtex",
          content: value,
          project_id: projectId || undefined,
        });
      } else if (file) {
        const form = new FormData();
        form.set("file", file);
        if (projectId) form.set("project_id", projectId);
        await upload("/api/v1/library/import/file/", form);
      } else {
        throw new Error("Choose a metadata file first.");
      }
      onDone();
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Import references" onClose={onClose} wide>
      <div className="rp-stack">
        <div className="rp-segmented">
          {(["doi", "bibtex", "file"] as const).map((option) => (
            <button
              key={option}
              type="button"
              className={mode === option ? "is-active" : ""}
              onClick={() => setMode(option)}
            >
              {option === "doi" ? "DOI" : option === "bibtex" ? "BibTeX / RIS" : "File"}
            </button>
          ))}
        </div>
        <form className="rp-form" onSubmit={submit}>
          {mode === "doi" && (
            <Field label="DOI or arXiv identifier">
              <input
                value={value}
                onChange={(event) => setValue(event.target.value)}
                placeholder="10.1234/example.2024 or 2401.00001"
                required
              />
            </Field>
          )}
          {mode === "bibtex" && (
            <Field label="BibTeX or RIS text">
              <textarea
                rows={10}
                value={value}
                onChange={(event) => setValue(event.target.value)}
                placeholder="@article{key, title={...}, author={...}, year={2024}}"
                required
              />
            </Field>
          )}
          {mode === "file" && (
            <>
              <Field label="Metadata file" hint="BibTeX, RIS, CSL JSON or CSV.">
                <input
                  type="file"
                  accept=".bib,.bibtex,.ris,.json,.csv"
                  onChange={(event) => setFile(event.target.files?.[0] || null)}
                />
              </Field>
              <Field label="Or upload the paper file" hint="PDF, text, Markdown or LaTeX. Ingestion runs in the background.">
                <input
                  type="file"
                  accept=".pdf,.txt,.md,.tex,.bib,.ris,.json,.csv"
                  onChange={async (event) => {
                    const chosen = event.target.files?.[0];
                    if (!chosen) return;
                    if (!projectId) {
                      setError(new Error("Select a research project before uploading a paper."));
                      return;
                    }
                    const form = new FormData();
                    form.set("file", chosen);
                    form.set("project_id", projectId);
                    try {
                      await upload("/api/v1/library/documents/", form);
                      onDone();
                    } catch (caught) {
                      setError(caught);
                    }
                  }}
                />
              </Field>
            </>
          )}
          {error !== null && <ErrorBox error={error} />}
          <div className="rp-actions">
            <button type="submit" className="rp-button rp-button-primary" disabled={busy}>
              {busy ? "Importing…" : "Import"}
            </button>
            <button type="button" className="rp-button" onClick={onClose}>
              Cancel
            </button>
          </div>
        </form>
      </div>
    </Modal>
  );
}

function Reader({
  document,
  documents,
  onSelect,
}: {
  document: DocumentRecord | null;
  documents: DocumentRecord[];
  onSelect: (document: DocumentRecord) => void;
}) {
  const { activeProject } = useWorkspace();
  const [pages, setPages] = useState<Array<{ id: string; page_number: number; text: string }>>([]);
  const [pageNumber, setPageNumber] = useState(1);
  const [annotations, setAnnotations] = useState<Array<Record<string, unknown>>>([]);
  const [selection, setSelection] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [pdfUrl, setPdfUrl] = useState("");
  const blobRef = useRef<string | null>(null);

  useEffect(() => {
    if (!document) return;
    setError(null);
    api<Page<{ id: string; page_number: number; text: string }>>(
      `/api/v1/library/documents/${document.id}/pages/?page_size=100`,
    )
      .then((page) => setPages(page.results))
      .catch(setError);
    api<Page<Record<string, unknown>>>(
      `/api/v1/library/documents/${document.id}/annotations/`,
    )
      .then((page) => setAnnotations(page.results))
      .catch(setError);

    // Exact match only, and the bytes are re-typed below: a blob: URL runs on
    // this site's origin, so the frame must never get anything a browser
    // would render as a page.
    if (document.mime_type === "application/pdf") {
      const token = getToken();
      fetch(`/api/v1/library/documents/${document.id}/download/`, {
        headers: token ? { Authorization: `Token ${token}` } : {},
      })
        .then((response) => {
          if (!response.ok) throw new Error("Could not load the PDF.");
          return response.blob();
        })
        .then((blob) => blob.arrayBuffer())
        .then((bytes) => {
          if (blobRef.current) URL.revokeObjectURL(blobRef.current);
          // Typed here, not from the response: whatever the server sent, the
          // frame shows it with the PDF viewer or not at all.
          blobRef.current = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
          setPdfUrl(blobRef.current);
        })
        .catch(setError);
    } else {
      setPdfUrl("");
    }
    return () => {
      if (blobRef.current) {
        URL.revokeObjectURL(blobRef.current);
        blobRef.current = null;
      }
    };
  }, [document?.id]);

  useEffect(() => {
    const page = pages.find((item) => item.page_number === pageNumber);
    if (!page && pages[0]) setPageNumber(pages[0].page_number);
  }, [pages, pageNumber]);

  if (!document) {
    return (
      <Panel title="Document reader">
        {documents.length === 0 ? (
          <EmptyState title="No document selected">
            Upload a paper and open it from the Documents tab.
          </EmptyState>
        ) : (
          <ul className="rp-list">
            {documents.map((item) => (
              <li key={item.id}>
                <div>
                  <strong>{item.original_filename}</strong>
                  <small>{item.processing_status}</small>
                </div>
                <button type="button" className="rp-button rp-button-small" onClick={() => onSelect(item)}>
                  Open
                </button>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    );
  }

  const currentPage = pages.find((page) => page.page_number === pageNumber);

  return (
    <div className="rp-reader">
      <Panel
        title={document.original_filename}
        subtitle={`${document.page_count || 0} pages · ${document.processing_status}`}
        actions={
          <select value={document.id} onChange={(event) => {
            const next = documents.find((item) => item.id === event.target.value);
            if (next) onSelect(next);
          }}>
            {documents.map((item) => (
              <option key={item.id} value={item.id}>
                {item.original_filename}
              </option>
            ))}
          </select>
        }
      >
        {error !== null && <ErrorBox error={error} />}
        {pdfUrl ? (
          <iframe title="PDF document" src={pdfUrl} className="rp-pdf-frame" />
        ) : (
          <div className="rp-page-text">
            <div className="rp-page-nav">
              <button
                type="button"
                className="rp-button rp-button-small"
                disabled={pageNumber <= 1}
                onClick={() => setPageNumber((value) => Math.max(1, value - 1))}
              >
                Previous
              </button>
              <span>Page {pageNumber}</span>
              <button
                type="button"
                className="rp-button rp-button-small"
                disabled={pageNumber >= pages.length}
                onClick={() => setPageNumber((value) => Math.min(pages.length, value + 1))}
              >
                Next
              </button>
            </div>
            <pre
              onMouseUp={() =>
                setSelection(window.getSelection()?.toString().slice(0, 2000) || "")
              }
            >
              {currentPage?.text || "No extracted text for this page yet."}
            </pre>
          </div>
        )}
      </Panel>

      <Panel title="Annotations">
        {selection && (
          <div className="rp-annotation-form">
            <p className="rp-excerpt">“{selection}”</p>
            <textarea
              rows={3}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Why does this passage matter?"
            />
            <button
              type="button"
              className="rp-button rp-button-primary"
              onClick={async () => {
                try {
                  await post(`/api/v1/library/documents/${document.id}/annotations/`, {
                    page_number: pageNumber,
                    selected_text: selection,
                    annotation_type: "highlight",
                    content: note,
                    color: "yellow",
                  });
                  setSelection("");
                  setNote("");
                  const page = await api<Page<Record<string, unknown>>>(
                    `/api/v1/library/documents/${document.id}/annotations/`,
                  );
                  setAnnotations(page.results);
                } catch (caught) {
                  setError(caught);
                }
              }}
            >
              Save annotation
            </button>
          </div>
        )}
        {annotations.length === 0 ? (
          <p className="rp-muted">Select text in the page to create a highlight.</p>
        ) : (
          <ul className="rp-list">
            {annotations.map((annotation) => (
              <li key={String(annotation.id)}>
                <div>
                  <strong>p. {String(annotation.page_number ?? "—")}</strong>
                  <p className="rp-excerpt">{String(annotation.selected_text || "")}</p>
                  {annotation.content ? <small>{String(annotation.content)}</small> : null}
                </div>
                <button
                  type="button"
                  className="rp-icon-button"
                  aria-label="Delete annotation"
                  onClick={async () => {
                    await del(`/api/v1/library/annotations/${annotation.id}/`);
                    setAnnotations((current) =>
                      current.filter((item) => item.id !== annotation.id),
                    );
                  }}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
        {activeProject && (
          <p className="rp-muted">
            Annotations are private to you and linked to this document version.
          </p>
        )}
      </Panel>
    </div>
  );
}