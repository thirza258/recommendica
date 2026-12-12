import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, getToken, post } from "../api";
import { useWorkspace } from "../context";
import type { Manuscript, Page } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Panel, statusTone } from "../ui";

type Row = Record<string, any>;

async function download(path: string, filename: string) {
  const token = getToken();
  const response = await fetch(path, {
    headers: token ? { Authorization: `Token ${token}` } : {},
  });
  if (!response.ok) throw new Error(`Export failed (${response.status})`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export default function Writing() {
  const { activeProject } = useWorkspace();
  const [manuscripts, setManuscripts] = useState<Manuscript[]>([]);
  const [selected, setSelected] = useState<Manuscript | null>(null);
  const [title, setTitle] = useState("Untitled manuscript");
  const [error, setError] = useState<unknown>(null);

  const load = () => {
    if (!activeProject) return;
    api<Page<Manuscript>>(`/api/v1/manuscripts/?project_id=${activeProject.id}`)
      .then((page) => {
        setManuscripts(page.results);
        if (!selected && page.results[0]) setSelected(page.results[0]);
      })
      .catch(setError);
  };
  useEffect(load, [activeProject?.id]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    if (!activeProject) return;
    try {
      const manuscript = await post<Manuscript>("/api/v1/manuscripts/", {
        project_id: activeProject.id,
        title,
      });
      setTitle("Untitled manuscript");
      setSelected(manuscript);
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  if (!activeProject) {
    return <EmptyState title="Select a research project">Manuscripts are project-scoped.</EmptyState>;
  }

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Production</span>
          <h1>Writing studio</h1>
          <p>Versioned manuscripts, evidence-linked claims, citation validation and export.</p>
        </div>
        <a className="rp-button" href="#write">
          Open classic Write editor
        </a>
      </header>

      <Panel title="Manuscripts">
        <form className="rp-inline-form" onSubmit={create}>
          <input value={title} onChange={(event) => setTitle(event.target.value)} required />
          <button type="submit" className="rp-button rp-button-primary">
            New manuscript
          </button>
        </form>
        {error !== null && <ErrorBox error={error} onRetry={load} />}
        {manuscripts.length === 0 ? (
          <p className="rp-muted">No manuscripts yet.</p>
        ) : (
          <ul className="rp-list">
            {manuscripts.map((manuscript) => (
              <li key={manuscript.id}>
                <button type="button" className="rp-text-link" onClick={() => setSelected(manuscript)}>
                  <strong>{manuscript.title}</strong>
                </button>
                <small>
                  <Badge tone={statusTone(manuscript.status)}>{manuscript.status}</Badge> v
                  {manuscript.current_version_detail?.version_number || 0} ·{" "}
                  {manuscript.claim_count} claims
                </small>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      {selected && <ManuscriptEditor key={selected.id} manuscript={selected} onSaved={load} />}
    </div>
  );
}

function ManuscriptEditor({ manuscript, onSaved }: { manuscript: Manuscript; onSaved: () => void }) {
  const [title, setTitle] = useState(manuscript.title);
  const [abstract, setAbstract] = useState(manuscript.abstract);
  const [keywords, setKeywords] = useState((manuscript.keywords || []).join(", "));
  const [plainText, setPlainText] = useState(manuscript.current_version_detail?.plain_text || "");
  const [latex, setLatex] = useState(manuscript.current_version_detail?.latex_content || "");
  const [mode, setMode] = useState<"visual" | "latex">("visual");
  const [baseVersion, setBaseVersion] = useState(
    manuscript.current_version_detail?.version_number || 1,
  );
  const [status, setStatus] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [validation, setValidation] = useState<Row | null>(null);
  const [claims, setClaims] = useState<Row[]>([]);
  const [citations, setCitations] = useState<Row[]>([]);
  const [claimText, setClaimText] = useState("");
  const [citationKey, setCitationKey] = useState("");
  const [paperId, setPaperId] = useState("");

  const loadClaims = () => {
    api<Page<Row>>(`/api/v1/manuscripts/${manuscript.id}/claims/`)
      .then((page) => setClaims(page.results))
      .catch(setError);
    api<Page<Row>>(`/api/v1/manuscripts/${manuscript.id}/citations/`)
      .then((page) => setCitations(page.results))
      .catch(setError);
  };
  useEffect(loadClaims, [manuscript.id]);

  const save = async (checkpoint: string) => {
    setError(null);
    setStatus("Saving…");
    try {
      const result = await post<{ created: boolean; current_version: number }>(
        `/api/v1/manuscripts/${manuscript.id}/versions/`,
        {
          plain_text: plainText,
          latex_content: latex,
          base_version: baseVersion,
          checkpoint_name: checkpoint,
          title,
          abstract,
          keywords: keywords.split(",").map((keyword) => keyword.trim()).filter(Boolean),
        },
      );
      setBaseVersion(result.current_version);
      setStatus(result.created ? `Saved version ${result.current_version}.` : "Draft autosaved.");
      onSaved();
    } catch (caught) {
      setStatus("");
      setError(caught);
    }
  };

  const validate = async () => {
    try {
      const result = await post<Row>(`/api/v1/manuscripts/${manuscript.id}/validate/`, {});
      setValidation(result);
    } catch (caught) {
      setError(caught);
    }
  };

  const addClaim = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post(`/api/v1/manuscripts/${manuscript.id}/claims/`, {
        claim_text: claimText,
      });
      setClaimText("");
      loadClaims();
    } catch (caught) {
      setError(caught);
    }
  };

  const addCitation = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post(`/api/v1/manuscripts/${manuscript.id}/citations/`, {
        citation_key: citationKey,
        paper_id: paperId || null,
        metadata: {},
      });
      setCitationKey("");
      setPaperId("");
      loadClaims();
    } catch (caught) {
      setError(caught);
    }
  };

  const verifyClaim = async (claim: Row) => {
    try {
      const result = await post<Row>(`/api/v1/manuscripts/claims/${claim.id}/verify/`, {});
      setStatus(`Claim marked ${String(result.status)}.`);
      loadClaims();
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel
        title="Manuscript"
        subtitle={`Version ${baseVersion} · base-version conflict protection is active`}
        actions={
          <div className="rp-actions">
            <button type="button" className="rp-button" onClick={() => void save("")}>
              Autosave
            </button>
            <button
              type="button"
              className="rp-button rp-button-primary"
              onClick={() => {
                const name = window.prompt("Checkpoint name", "Draft checkpoint") || "";
                void save(name);
              }}
            >
              Save checkpoint
            </button>
          </div>
        }
      >
        <div className="rp-form">
          <Field label="Title">
            <input value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
          <Field label="Abstract">
            <textarea rows={4} value={abstract} onChange={(event) => setAbstract(event.target.value)} />
          </Field>
          <Field label="Keywords" hint="Comma separated.">
            <input value={keywords} onChange={(event) => setKeywords(event.target.value)} />
          </Field>
          <div className="rp-segmented">
            <button
              type="button"
              className={mode === "visual" ? "is-active" : ""}
              onClick={() => setMode("visual")}
            >
              Visual text
            </button>
            <button
              type="button"
              className={mode === "latex" ? "is-active" : ""}
              onClick={() => setMode("latex")}
            >
              LaTeX
            </button>
          </div>
          {mode === "visual" ? (
            <textarea
              className="rp-manuscript-editor"
              rows={22}
              value={plainText}
              onChange={(event) => setPlainText(event.target.value)}
              placeholder="Write the manuscript. Use blank lines between sections."
            />
          ) : (
            <textarea
              className="rp-code rp-manuscript-editor"
              rows={22}
              value={latex}
              onChange={(event) => setLatex(event.target.value)}
              placeholder="\\documentclass{article}…"
            />
          )}
          {status && <div className="rp-notice">{status}</div>}
          {error !== null && <ErrorBox error={error} />}
        </div>
      </Panel>

      <Panel
        title="Validation"
        actions={
          <button type="button" className="rp-button" onClick={() => void validate()}>
            Run checks
          </button>
        }
      >
        {validation ? (
          <>
            <div className="rp-chip-row">
              <Badge tone={statusTone(String(validation.status))}>{String(validation.status)}</Badge>
              <Badge>{String(validation.counts?.words || 0)} words</Badge>
              <Badge>{String(validation.counts?.citations || 0)} citations</Badge>
              <Badge>{String(validation.counts?.claims || 0)} claims</Badge>
            </div>
            <ul className="rp-checklist">
              {((validation.checks as Row[]) || []).map((check) => (
                <li key={String(check.id)} className={`rp-check-${check.status}`}>
                  <Badge tone={check.status === "pass" ? "success" : check.status === "fail" ? "danger" : "warn"}>
                    {String(check.status)}
                  </Badge>
                  <div>
                    <strong>{String(check.label)}</strong>
                    <small>{String(check.detail)}</small>
                  </div>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="rp-muted">
            Checks cover sections, citations, DOI format, cross-references, numbering, word limits
            and evidence coverage.
          </p>
        )}
      </Panel>

      <div className="rp-two-col">
        <Panel title="Evidence-aware claims" subtitle="Attach evidence; verification is reviewable.">
          <form className="rp-form" onSubmit={addClaim}>
            <textarea
              rows={3}
              value={claimText}
              onChange={(event) => setClaimText(event.target.value)}
              placeholder="A factual sentence to check against the library."
              required
            />
            <button type="submit" className="rp-button">
              Add claim
            </button>
          </form>
          <ul className="rp-list">
            {claims.map((claim) => (
              <li key={String(claim.id)}>
                <div>
                  <strong>{String(claim.claim_text)}</strong>
                  <small>
                    <Badge tone={statusTone(String(claim.status))}>
                      {String(claim.status).replaceAll("_", " ")}
                    </Badge>
                  </small>
                  {(claim.evidence_links as Row[] | undefined)?.map((link) => (
                    <blockquote key={String(link.id)}>
                      <small>
                        p. {String(link.page_number ?? "—")} · {String(link.relationship_type)}
                      </small>
                      <p>{String(link.excerpt).slice(0, 400)}</p>
                    </blockquote>
                  ))}
                </div>
                <button type="button" className="rp-button rp-button-small" onClick={() => void verifyClaim(claim)}>
                  Verify
                </button>
              </li>
            ))}
          </ul>
        </Panel>

        <Panel title="Citations">
          <form className="rp-form" onSubmit={addCitation}>
            <Field label="Citation key">
              <input value={citationKey} onChange={(event) => setCitationKey(event.target.value)} required />
            </Field>
            <Field label="Paper id" hint="Copy from the library; leave blank for a manual reference.">
              <input value={paperId} onChange={(event) => setPaperId(event.target.value)} />
            </Field>
            <button type="submit" className="rp-button">
              Add citation
            </button>
          </form>
          <ul className="rp-list">
            {citations.map((citation) => (
              <li key={String(citation.id)}>
                <div>
                  <strong>{String(citation.citation_key)}</strong>
                  <small>{String(citation.metadata?.doi || "no DOI")}</small>
                </div>
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <Panel title="Export">
        <div className="rp-actions">
          {["pdf", "docx", "latex", "markdown", "html", "bibtex", "zip"].map((format) => (
            <button
              key={format}
              type="button"
              className="rp-button"
              onClick={() =>
                void download(
                  `/api/v1/manuscripts/${manuscript.id}/export/?format=${format}`,
                  `${manuscript.title.replaceAll(" ", "_")}.${format}`,
                ).catch(setError)
              }
            >
              {format.toUpperCase()}
            </button>
          ))}
        </div>
        <p className="rp-muted">
          PDF and DOCX are generated server-side; LaTeX/ZIP packages include the bibliography.
        </p>
      </Panel>
    </div>
  );
}