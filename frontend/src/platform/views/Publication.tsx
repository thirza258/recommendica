import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, formatDate, patch, post } from "../api";
import { useWorkspace } from "../context";
import type { Manuscript, Page, Venue } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Panel, Tabs, statusTone } from "../ui";

type Row = Record<string, any>;

export default function Publication() {
  const { activeProject } = useWorkspace();
  const [tab, setTab] = useState("venues");
  if (!activeProject) {
    return <EmptyState title="Select a research project">Publication workspace is project-scoped.</EmptyState>;
  }
  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Production</span>
          <h1>Publication &amp; peer review</h1>
          <p>Venue discovery with verified metadata, submission readiness, revisions and portfolio.</p>
        </div>
      </header>
      <Tabs
        tabs={[
          { id: "venues", label: "Venues" },
          { id: "submissions", label: "Submissions" },
          { id: "peer-review", label: "Peer review" },
          { id: "portfolio", label: "Portfolio" },
        ]}
        active={tab}
        onChange={setTab}
      />
      {tab === "venues" && <Venues projectId={activeProject.id} />}
      {tab === "submissions" && <Submissions projectId={activeProject.id} />}
      {tab === "peer-review" && <PeerReview projectId={activeProject.id} />}
      {tab === "portfolio" && <Portfolio />}
    </div>
  );
}

function Venues({ projectId }: { projectId: string }) {
  const [venues, setVenues] = useState<Venue[]>([]);
  const [manuscripts, setManuscripts] = useState<Manuscript[]>([]);
  const [manuscriptId, setManuscriptId] = useState("");
  const [recommendations, setRecommendations] = useState<Row[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<unknown>(null);

  const load = (search = "") => {
    api<Page<Venue>>(`/api/v1/venues/${search ? `?q=${encodeURIComponent(search)}` : ""}`)
      .then((page) => setVenues(page.results))
      .catch(setError);
  };
  useEffect(() => {
    load();
    api<Page<Manuscript>>(`/api/v1/manuscripts/?project_id=${projectId}`)
      .then((page) => {
        setManuscripts(page.results);
        if (page.results[0]) setManuscriptId(page.results[0].id);
      })
      .catch(setError);
  }, [projectId]);

  const recommend = async () => {
    if (!manuscriptId) return;
    try {
      const result = await post<{ recommendations: Row[] }>("/api/v1/venues/recommend/", {
        manuscript_id: manuscriptId,
      });
      setRecommendations(result.recommendations);
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel
        title="Match a manuscript to venues"
        subtitle="Scores estimate topical relevance, not acceptance probability."
        actions={
          <button type="button" className="rp-button rp-button-primary" onClick={() => void recommend()}>
            Recommend venues
          </button>
        }
      >
        <Field label="Manuscript">
          <select value={manuscriptId} onChange={(event) => setManuscriptId(event.target.value)}>
            {manuscripts.map((manuscript) => (
              <option key={manuscript.id} value={manuscript.id}>
                {manuscript.title}
              </option>
            ))}
          </select>
        </Field>
        {error !== null && <ErrorBox error={error} />}
        {recommendations.length > 0 && (
          <ul className="rp-list">
            {recommendations.map((recommendation) => {
              const venue = recommendation.venue as Venue;
              return (
                <li key={venue.id}>
                  <div>
                    <strong>{venue.name}</strong>
                    <small>
                      {venue.venue_type} · {venue.publisher || "publisher unavailable"} · match{" "}
                      {String(recommendation.match_score)}
                    </small>
                    <p className="rp-muted">{String(recommendation.scope_alignment)}</p>
                    {Array.isArray(recommendation.mismatched_requirements) &&
                      (recommendation.mismatched_requirements as string[]).map((item) => (
                        <Badge key={item} tone="warn">
                          {item}
                        </Badge>
                      ))}
                    <p className="rp-muted">{String(recommendation.disclaimer)}</p>
                    <small>
                      last verified:{" "}
                      {venue.last_verified_at ? formatDate(venue.last_verified_at) : "never"}
                    </small>
                  </div>
                  {venue.official_url && (
                    <a className="rp-button rp-button-small" href={venue.official_url} target="_blank" rel="noreferrer">
                      Official site
                    </a>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <Panel title="Venue catalogue">
        <form
          className="rp-inline-form"
          onSubmit={(event) => {
            event.preventDefault();
            load(query);
          }}
        >
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search venues by name, scope or publisher"
          />
          <button type="submit" className="rp-button">
            Search
          </button>
        </form>
        <ul className="rp-list">
          {venues.map((venue) => (
            <li key={venue.id}>
              <div>
                <strong>{venue.name}</strong>
                <small>
                  {venue.venue_type} ·{" "}
                  {venue.open_access === null
                    ? "open access unknown"
                    : venue.open_access
                      ? "open access"
                      : "subscription"}
                  {venue.publication_fee ? ` · fee: ${venue.publication_fee}` : ""}
                </small>
                <p className="rp-muted">{venue.scope}</p>
                <small>
                  source: {venue.source || "unavailable"} · last verified:{" "}
                  {venue.last_verified_at ? formatDate(venue.last_verified_at) : "never"}
                </small>
              </div>
              {venue.official_url && (
                <a className="rp-button rp-button-small" href={venue.official_url} target="_blank" rel="noreferrer">
                  Open
                </a>
              )}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

function Submissions({ projectId }: { projectId: string }) {
  const [manuscripts, setManuscripts] = useState<Manuscript[]>([]);
  const [submissions, setSubmissions] = useState<Row[]>([]);
  const [manuscriptId, setManuscriptId] = useState("");
  const [target, setTarget] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [readiness, setReadiness] = useState<Row | null>(null);

  const load = () => {
    api<Page<Row>>(`/api/v1/publications/submissions/`)
      .then((page) =>
        setSubmissions(page.results.filter((row) => String(row.manuscript).length > 0)),
      )
      .catch(setError);
    api<Page<Manuscript>>(`/api/v1/manuscripts/?project_id=${projectId}`)
      .then((page) => {
        setManuscripts(page.results);
        if (page.results[0]) setManuscriptId(page.results[0].id);
      })
      .catch(setError);
  };
  useEffect(load, [projectId]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post("/api/v1/submissions/", {
        manuscript_id: manuscriptId,
        target_name: target,
      });
      setTarget("");
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  const check = async () => {
    try {
      const result = await api<Row>(
        `/api/v1/manuscripts/${manuscriptId}/readiness/`,
      );
      setReadiness(result);
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Create a submission record" subtitle="Recommendica records preparation; it does not submit to publishers.">
        <form className="rp-form" onSubmit={create}>
          <Field label="Manuscript">
            <select value={manuscriptId} onChange={(event) => setManuscriptId(event.target.value)}>
              {manuscripts.map((manuscript) => (
                <option key={manuscript.id} value={manuscript.id}>
                  {manuscript.title}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Target venue">
            <input value={target} onChange={(event) => setTarget(event.target.value)} />
          </Field>
          <div className="rp-actions">
            <button type="submit" className="rp-button rp-button-primary">
              Create submission
            </button>
            <button type="button" className="rp-button" onClick={() => void check()}>
              Check readiness
            </button>
          </div>
        </form>
        {error !== null && <ErrorBox error={error} />}
        {readiness && (
          <div className="rp-notice">
            <strong>Readiness: {String(readiness.ready ? "ready" : "needs attention")}</strong>
            <ul>
              {((readiness.checks as Row[]) || []).map((item) => (
                <li key={String(item.key)}>
                  <Badge tone={item.status === "pass" ? "success" : "warn"}>{String(item.status)}</Badge>{" "}
                  {String(item.label)}
                </li>
              ))}
            </ul>
            <p>{String(readiness.disclaimer || "")}</p>
          </div>
        )}
      </Panel>

      <Panel title="Submission history">
        {submissions.length === 0 ? (
          <p className="rp-muted">No submissions recorded.</p>
        ) : (
          <ul className="rp-list">
            {submissions.map((submission) => (
              <li key={String(submission.id)}>
                <div>
                  <strong>{String(submission.target_name || submission.venue_detail?.name || "Target venue")}</strong>
                  <small>
                    <Badge tone={statusTone(String(submission.status))}>{String(submission.status)}</Badge>{" "}
                    {submission.submitted_at ? formatDate(String(submission.submitted_at)) : "not submitted"}
                  </small>
                </div>
                <select
                  value={String(submission.status)}
                  onChange={async (event) => {
                    await post(`/api/v1/submissions/${submission.id}/status/`, {
                      status: event.target.value,
                      note: "Updated in workspace",
                    });
                    load();
                  }}
                >
                  {[
                    "planning",
                    "preparing",
                    "ready_for_submission",
                    "submitted",
                    "under_review",
                    "revision_requested",
                    "accepted",
                    "rejected",
                    "withdrawn",
                    "published",
                  ].map((status) => (
                    <option key={status}>{status}</option>
                  ))}
                </select>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

function PeerReview({ projectId }: { projectId: string }) {
  const [manuscripts, setManuscripts] = useState<Manuscript[]>([]);
  const [manuscriptId, setManuscriptId] = useState("");
  const [comments, setComments] = useState<Row[]>([]);
  const [letter, setLetter] = useState("");
  const [text, setText] = useState("");
  const [reviewer, setReviewer] = useState("Reviewer 1");
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api<Page<Manuscript>>(`/api/v1/manuscripts/?project_id=${projectId}`)
      .then((page) => {
        setManuscripts(page.results);
        if (page.results[0]) setManuscriptId(page.results[0].id);
      })
      .catch(setError);
  }, [projectId]);

  const load = () => {
    if (!manuscriptId) return;
    api<Row>(`/api/v1/manuscripts/${manuscriptId}/peer-review/`)
      .then((data) => {
        setComments((data.comments as Row[]) || []);
        setLetter(String(data.letter || ""));
      })
      .catch(setError);
  };
  useEffect(load, [manuscriptId]);

  const importComments = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post(`/api/v1/manuscripts/${manuscriptId}/peer-review/`, {
        comments: text,
        reviewer_label: reviewer,
      });
      setText("");
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Peer review workspace">
        <Field label="Manuscript">
          <select value={manuscriptId} onChange={(event) => setManuscriptId(event.target.value)}>
            {manuscripts.map((manuscript) => (
              <option key={manuscript.id} value={manuscript.id}>
                {manuscript.title}
              </option>
            ))}
          </select>
        </Field>
        <form className="rp-form" onSubmit={importComments}>
          <Field label="Reviewer label">
            <input value={reviewer} onChange={(event) => setReviewer(event.target.value)} />
          </Field>
          <Field label="Reviewer comments" hint="Separate comments with a blank line.">
            <textarea rows={6} value={text} onChange={(event) => setText(event.target.value)} />
          </Field>
          <button type="submit" className="rp-button rp-button-primary">
            Import comments
          </button>
        </form>
        {error !== null && <ErrorBox error={error} />}
      </Panel>

      <Panel title="Comments and responses">
        {comments.length === 0 ? (
          <p className="rp-muted">No reviewer comments imported.</p>
        ) : (
          <ul className="rp-list">
            {comments.map((comment) => (
              <li key={String(comment.id)}>
                <div>
                  <strong>
                    {String(comment.reviewer_label)}
                    {comment.category ? ` · ${String(comment.category)}` : ""}
                  </strong>
                  <p>{String(comment.content)}</p>
                  <small>
                    <Badge tone={statusTone(String(comment.status))}>{String(comment.status)}</Badge>
                  </small>
                  {(comment.responses as Row[] | undefined)?.map((response) => (
                    <blockquote key={String(response.id)}>
                      <p>{String(response.response_text)}</p>
                    </blockquote>
                  ))}
                </div>
                <button
                  type="button"
                  className="rp-button rp-button-small"
                  onClick={async () => {
                    const response = window.prompt("Response to the reviewer:") || "";
                    if (!response) return;
                    await post(`/api/v1/peer-review/comments/${comment.id}/respond/`, {
                      response_text: response,
                      mark_addressed: true,
                    });
                    load();
                  }}
                >
                  Respond
                </button>
              </li>
            ))}
          </ul>
        )}
        {letter && (
          <details open>
            <summary>Response-to-reviewers letter</summary>
            <pre className="rp-code-block">{letter}</pre>
          </details>
        )}
      </Panel>
    </div>
  );
}

function Portfolio() {
  const [records, setRecords] = useState<Row[]>([]);
  const [title, setTitle] = useState("");
  const [doi, setDoi] = useState("");
  const [error, setError] = useState<unknown>(null);

  const load = () => {
    api<Page<Row>>("/api/v1/publications/portfolio/")
      .then((page) => setRecords(page.results))
      .catch(setError);
  };
  useEffect(load, []);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await post("/api/v1/publications/portfolio/", {
        title,
        doi,
        status: "submitted",
        record_type: "journal_article",
      });
      setTitle("");
      setDoi("");
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Publication portfolio">
        <form className="rp-form rp-form-grid" onSubmit={create}>
          <Field label="Title">
            <input value={title} onChange={(event) => setTitle(event.target.value)} required />
          </Field>
          <Field label="DOI">
            <input value={doi} onChange={(event) => setDoi(event.target.value)} />
          </Field>
          <button type="submit" className="rp-button rp-button-primary">
            Add record
          </button>
        </form>
        {error !== null && <ErrorBox error={error} />}
        <ul className="rp-list">
          {records.map((record) => (
            <li key={String(record.id)}>
              <div>
                <strong>{String(record.title)}</strong>
                <small>
                  {String(record.record_type).replaceAll("_", " ")} ·{" "}
                  <Badge tone={statusTone(String(record.status))}>{String(record.status)}</Badge>
                  {record.doi ? ` · ${String(record.doi)}` : ""}
                </small>
              </div>
              <button
                type="button"
                className="rp-button rp-button-small"
                onClick={async () => {
                  await patch(`/api/v1/publications/portfolio/${record.id}/`, {
                    status: "published",
                  });
                  load();
                }}
              >
                Mark published
              </button>
            </li>
          ))}
        </ul>
        <p className="rp-muted">
          Publication records are self-reported unless a provider explicitly verifies them. ORCID
          synchronization is available only when the deployment configures OAuth.
        </p>
      </Panel>
    </div>
  );
}