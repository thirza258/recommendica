import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, getToken, post, put } from "../api";
import { useWorkspace } from "../context";
import type { Page, Review, ReviewStudy } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Loading, Panel, Tabs, statusTone } from "../ui";

type Row = Record<string, any>;

export default function Reviews() {
  const { activeProject } = useWorkspace();
  const [reviews, setReviews] = useState<Review[]>([]);
  const [activeReview, setActiveReview] = useState<Review | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [reviewType, setReviewType] = useState("systematic_literature_review");

  const loadReviews = () => {
    if (!activeProject) return;
    api<Page<Review>>(`/api/v1/reviews/?project_id=${activeProject.id}`)
      .then((page) => {
        setReviews(page.results);
        if (!activeReview && page.results[0]) setActiveReview(page.results[0]);
      })
      .catch(setError);
  };

  useEffect(() => {
    setActiveReview(null);
    loadReviews();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProject?.id]);

  const createReview = async (event: FormEvent) => {
    event.preventDefault();
    if (!activeProject) return;
    try {
      const review = await post<Review>("/api/v1/reviews/", {
        project_id: activeProject.id,
        title,
        review_type: reviewType,
        protocol: { inclusion_criteria: [], exclusion_criteria: [] },
      });
      setShowCreate(false);
      setTitle("");
      setActiveReview(review);
      loadReviews();
    } catch (caught) {
      setError(caught);
    }
  };

  if (!activeProject) {
    return <EmptyState title="Select a research project">Systematic reviews belong to a project.</EmptyState>;
  }

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Research operations</span>
          <h1>Systematic review studio</h1>
          <p>Protocols, documented searches, blind screening, extraction, quality appraisal and PRISMA.</p>
        </div>
        <button type="button" className="rp-button rp-button-primary" onClick={() => setShowCreate((value) => !value)}>
          New review
        </button>
      </header>

      {showCreate && (
        <Panel title="Create review">
          <form className="rp-form rp-form-grid" onSubmit={createReview}>
            <Field label="Review title">
              <input required value={title} onChange={(event) => setTitle(event.target.value)} />
            </Field>
            <Field label="Review type">
              <select value={reviewType} onChange={(event) => setReviewType(event.target.value)}>
                <option value="systematic_literature_review">Systematic literature review</option>
                <option value="scoping_review">Scoping review</option>
                <option value="systematic_mapping">Systematic mapping study</option>
                <option value="narrative_review">Narrative review</option>
                <option value="rapid_review">Rapid review</option>
              </select>
            </Field>
            <button type="submit" className="rp-button rp-button-primary">
              Create
            </button>
          </form>
        </Panel>
      )}

      {error !== null && <ErrorBox error={error} />}

      <div className="rp-review-layout">
        <aside className="rp-review-list">
          <h2>Reviews</h2>
          {reviews.length === 0 && <p className="rp-muted">No reviews yet.</p>}
          {reviews.map((review) => (
            <button
              key={review.id}
              type="button"
              className={`rp-review-item ${activeReview?.id === review.id ? "is-active" : ""}`}
              onClick={() => setActiveReview(review)}
            >
              <strong>{review.title}</strong>
              <small>
                <Badge tone={statusTone(review.status)}>{review.status}</Badge> v
                {review.protocol_version}
              </small>
            </button>
          ))}
        </aside>
        <div className="rp-review-main">
          {activeReview ? (
            <ReviewWorkspace review={activeReview} onUpdated={loadReviews} />
          ) : (
            <EmptyState title="Select a review">Choose a review to open its workspace.</EmptyState>
          )}
        </div>
      </div>
    </div>
  );
}

function ReviewWorkspace({ review, onUpdated }: { review: Review; onUpdated: () => void }) {
  const [tab, setTab] = useState("protocol");
  const [detail, setDetail] = useState<Row | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = () => {
    api<Row>(`/api/v1/reviews/${review.id}/`)
      .then(setDetail)
      .catch(setError);
  };
  useEffect(load, [review.id]);

  return (
    <div className="rp-stack">
      <div className="rp-panel">
        <div className="rp-panel-head">
          <div>
            <h2>{review.title}</h2>
            <p>
              <Badge tone={statusTone(review.status)}>{review.status}</Badge> ·{" "}
              {review.review_type.replaceAll("_", " ")} · protocol v{review.protocol_version}
            </p>
          </div>
          <button type="button" className="rp-button" onClick={() => void onUpdated()}>
            Refresh
          </button>
        </div>
      </div>

      <Tabs
        tabs={[
          { id: "protocol", label: "Protocol" },
          { id: "search", label: "Search" },
          { id: "screening", label: "Screening" },
          { id: "extraction", label: "Extraction" },
          { id: "quality", label: "Quality" },
          { id: "prisma", label: "PRISMA" },
          { id: "synthesis", label: "Synthesis" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {error !== null && <ErrorBox error={error} />}
      {tab === "protocol" && <ProtocolEditor review={review} />}
      {tab === "search" && <SearchPanel review={review} />}
      {tab === "screening" && <Screening review={review} />}
      {tab === "extraction" && <Extraction review={review} />}
      {tab === "quality" && <Quality review={review} />}
      {tab === "prisma" && <Prisma review={review} counts={detail?.counts as Row | undefined} />}
      {tab === "synthesis" && <Synthesis review={review} />}
    </div>
  );
}

function ProtocolEditor({ review }: { review: Review }) {
  const [protocol, setProtocol] = useState(JSON.stringify(review.protocol, null, 2));
  const [message, setMessage] = useState("");
  const [error, setError] = useState<unknown>(null);
  const save = async () => {
    setError(null);
    try {
      const parsed = JSON.parse(protocol);
      const result = await put<{ version: number }>(`/api/v1/reviews/${review.id}/protocol/`, {
        protocol: parsed,
        change_note: "Updated in workspace",
      });
      setMessage(`Protocol saved as version ${result.version}. Previous versions are preserved.`);
    } catch (caught) {
      setError(caught);
    }
  };
  return (
    <Panel title="Protocol" subtitle="PICO, PICOC, SPIDER and PECO frameworks are supported as JSON fields.">
      <textarea
        className="rp-code"
        rows={18}
        value={protocol}
        onChange={(event) => setProtocol(event.target.value)}
      />
      {error !== null && <ErrorBox error={error} />}
      {message && <div className="rp-notice">{message}</div>}
      <div className="rp-actions">
        <button type="button" className="rp-button rp-button-primary" onClick={() => void save()}>
          Save protocol version
        </button>
      </div>
    </Panel>
  );
}

function SearchPanel({ review }: { review: Review }) {
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(25);
  const [result, setResult] = useState<Row | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const run = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await post<Row>(`/api/v1/reviews/${review.id}/searches/`, {
        query,
        limit,
      });
      setResult(response);
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel title="Documented search" subtitle="The exact query, provider, filters and result count are stored.">
      <form className="rp-form" onSubmit={run}>
        <Field label="Search query">
          <input value={query} onChange={(event) => setQuery(event.target.value)} required />
        </Field>
        <Field label="Results per provider">
          <input
            type="number"
            min={1}
            max={50}
            value={limit}
            onChange={(event) => setLimit(Number(event.target.value))}
          />
        </Field>
        <button type="submit" className="rp-button rp-button-primary" disabled={busy}>
          {busy ? "Searching…" : "Execute and record search"}
        </button>
      </form>
      {error !== null && <ErrorBox error={error} />}
      {result && (
        <div className="rp-notice">
          {String(result.results)} results, {String(result.unique_records)} unique records,{" "}
          {String(result.new_studies)} new studies added.
        </div>
      )}
    </Panel>
  );
}

function Screening({ review }: { review: Review }) {
  const [studies, setStudies] = useState<ReviewStudy[]>([]);
  const [conflicts, setConflicts] = useState<Row[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [stage, setStage] = useState("title_abstract");
  const [filter, setFilter] = useState("pending");

  const load = () => {
    api<Page<ReviewStudy>>(`/api/v1/reviews/${review.id}/studies/?page_size=100`)
      .then((page) => setStudies(page.results))
      .catch(setError);
    api<{ conflicts: Row[] }>(`/api/v1/reviews/${review.id}/conflicts/`)
      .then((data) => setConflicts(data.conflicts || []))
      .catch(() => setConflicts([]));
  };
  useEffect(load, [review.id]);

  const decide = async (study: ReviewStudy, decision: string, reason = "") => {
    try {
      await post(`/api/v1/reviews/${review.id}/screening/`, {
        study_id: study.id,
        stage,
        decision,
        reason,
      });
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  const visible = studies.filter((study) => {
    if (filter === "pending") {
      return stage === "full_text"
        ? study.final_decision === "pending" || study.final_decision === "include"
        : study.screening_status === "pending";
    }
    return true;
  });

  return (
    <Panel
      title="Screening"
      subtitle="AI suggestions are advisory; every decision is attributed to a human reviewer."
      actions={
        <div className="rp-actions">
          <select value={stage} onChange={(event) => setStage(event.target.value)}>
            <option value="title_abstract">Title &amp; abstract</option>
            <option value="full_text">Full text</option>
          </select>
          <select value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="pending">Pending</option>
            <option value="all">All</option>
          </select>
        </div>
      }
    >
      {error !== null && <ErrorBox error={error} />}
      {visible.length === 0 ? (
        <EmptyState title="No studies to screen">Run a documented search or add a study manually.</EmptyState>
      ) : (
        <ul className="rp-screening-list">
          {visible.map((study) => (
            <li key={study.id}>
              <div>
                <strong>{study.paper_detail.canonical_title}</strong>
                <small>
                  {study.paper_detail.authors.map((author) => author.name).join(", ")}
                  {study.paper_detail.publication_year ? ` · ${study.paper_detail.publication_year}` : ""}
                </small>
                <p className="rp-abstract">{study.paper_detail.abstract || "No abstract."}</p>
                <div className="rp-chip-row">
                  <Badge tone={statusTone(study.screening_status)}>
                    {study.screening_status}
                  </Badge>
                  <Badge tone={statusTone(study.final_decision)}>
                    final: {study.final_decision}
                  </Badge>
                  {study.ai_suggestion && typeof study.ai_suggestion === "object" && (
                    <Badge tone="neutral">
                      AI {String((study.ai_suggestion as Row).suggested_decision || "advice")}
                    </Badge>
                  )}
                </div>
                {study.ai_suggestion && typeof study.ai_suggestion === "object" && (
                  <p className="rp-muted">
                    {String((study.ai_suggestion as Row).explanation || "")}
                  </p>
                )}
              </div>
              <div className="rp-screening-actions">
                <button type="button" className="rp-button rp-button-small" onClick={() => void decide(study, "include")}>
                  Include
                </button>
                <button
                  type="button"
                  className="rp-button rp-button-small"
                  onClick={() => {
                    const reason = window.prompt("Exclusion reason (recorded for PRISMA):") || "";
                    void decide(study, "exclude", reason);
                  }}
                >
                  Exclude
                </button>
                <button type="button" className="rp-button rp-button-small" onClick={() => void decide(study, "maybe")}>
                  Maybe
                </button>
                <button
                  type="button"
                  className="rp-button rp-button-small"
                  onClick={() => void decide(study, "needs_discussion")}
                >
                  Discuss
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {conflicts.length > 0 && (
        <div className="rp-notice rp-notice-warn">
          <strong>{conflicts.length} reviewer disagreement(s) require adjudication.</strong>
          {conflicts.map((conflict) => (
            <div key={`${conflict.study_id}-${conflict.stage}`} className="rp-conflict">
              <p>
                <strong>{String(conflict.paper)}</strong> · {String(conflict.stage)}
              </p>
              <ul>
                {(conflict.decisions as Row[]).map((decision) => (
                  <li key={`${decision.reviewer}-${decision.decision}`}>
                    {String(decision.reviewer)}: {String(decision.decision)} —{" "}
                    {String(decision.reason || "no reason")}
                  </li>
                ))}
              </ul>
              <div className="rp-actions">
                <button
                  type="button"
                  className="rp-button rp-button-small"
                  onClick={async () => {
                    await post(`/api/v1/reviews/${review.id}/adjudicate/`, {
                      study_id: conflict.study_id,
                      stage: conflict.stage,
                      decision: "include",
                      reason: "Consensus after discussion",
                    });
                    load();
                  }}
                >
                  Adjudicate: include
                </button>
                <button
                  type="button"
                  className="rp-button rp-button-small"
                  onClick={async () => {
                    const reason = window.prompt("Consensus exclusion reason:") || "";
                    await post(`/api/v1/reviews/${review.id}/adjudicate/`, {
                      study_id: conflict.study_id,
                      stage: conflict.stage,
                      decision: "exclude",
                      reason,
                    });
                    load();
                  }}
                >
                  Adjudicate: exclude
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

function Quality({ review }: { review: Review }) {
  const [studies, setStudies] = useState<ReviewStudy[]>([]);
  const [studyId, setStudyId] = useState("");
  const [framework, setFramework] = useState("quantitative");
  const [results, setResults] = useState('{\n  "criterion": "answer"\n}');
  const [overall, setOverall] = useState("moderate");
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api<Page<ReviewStudy>>(`/api/v1/reviews/${review.id}/studies/?page_size=100`)
      .then((page) => {
        setStudies(page.results);
        if (page.results[0]) setStudyId(page.results[0].id);
      })
      .catch(setError);
  }, [review.id]);

  return (
    <Panel
      title="Quality and risk-of-bias assessment"
      subtitle="Use a framework that fits the study design; there is no universal score."
    >
      <form
        className="rp-form"
        onSubmit={async (event) => {
          event.preventDefault();
          setError(null);
          try {
            await post(`/api/v1/reviews/${review.id}/quality/`, {
              study_id: studyId,
              assessment_framework: framework,
              results: JSON.parse(results),
              overall_judgement: overall,
            });
            setNotice("Assessment recorded for this reviewer and framework.");
          } catch (caught) {
            setError(caught);
          }
        }}
      >
        <Field label="Study">
          <select value={studyId} onChange={(event) => setStudyId(event.target.value)}>
            {studies.map((study) => (
              <option key={study.id} value={study.id}>
                {study.paper_detail.canonical_title}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Assessment framework">
          <select value={framework} onChange={(event) => setFramework(event.target.value)}>
            <option value="qualitative">Qualitative</option>
            <option value="quantitative">Quantitative</option>
            <option value="mixed_methods">Mixed methods</option>
            <option value="rct">Randomised controlled trial</option>
            <option value="observational">Observational</option>
          </select>
        </Field>
        <Field label="Criterion results (JSON)">
          <textarea className="rp-code" rows={6} value={results} onChange={(event) => setResults(event.target.value)} />
        </Field>
        <Field label="Overall judgement">
          <input value={overall} onChange={(event) => setOverall(event.target.value)} />
        </Field>
        {error !== null && <ErrorBox error={error} />}
        {notice && <div className="rp-notice">{notice}</div>}
        <button type="submit" className="rp-button rp-button-primary">
          Save assessment
        </button>
      </form>
    </Panel>
  );
}

function Extraction({ review }: { review: Review }) {
  const [studies, setStudies] = useState<ReviewStudy[]>([]);
  const [studyId, setStudyId] = useState("");
  const [data, setData] = useState("{}");
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api<Page<ReviewStudy>>(`/api/v1/reviews/${review.id}/studies/?page_size=100`)
      .then((page) => {
        setStudies(page.results);
        if (page.results[0]) setStudyId(page.results[0].id);
      })
      .catch(setError);
  }, [review.id]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await post(`/api/v1/reviews/${review.id}/extractions/`, {
        study_id: studyId,
        extracted_data: JSON.parse(data),
        source_links: {},
      });
      setNotice("Extraction saved as a new version; previous values are preserved.");
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <Panel title="Data extraction" subtitle="Every extraction is versioned per reviewer.">
      <form className="rp-form" onSubmit={save}>
        <Field label="Study">
          <select value={studyId} onChange={(event) => setStudyId(event.target.value)}>
            {studies.map((study) => (
              <option key={study.id} value={study.id}>
                {study.paper_detail.canonical_title}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Extracted fields (JSON)" hint="Use explicit null / Not reported instead of inventing values.">
          <textarea className="rp-code" rows={12} value={data} onChange={(event) => setData(event.target.value)} />
        </Field>
        {error !== null && <ErrorBox error={error} />}
        {notice && <div className="rp-notice">{notice}</div>}
        <button type="submit" className="rp-button rp-button-primary">
          Save extraction
        </button>
      </form>
    </Panel>
  );
}

function Prisma({ review, counts }: { review: Review; counts?: Row }) {
  const [local, setLocal] = useState<Row | null>(counts || null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (counts) return;
    api<Row>(`/api/v1/reviews/${review.id}/prisma/`)
      .then(setLocal)
      .catch(setError);
  }, [review.id, counts]);

  const downloadSvg = async () => {
    try {
      const token = getToken();
      const response = await fetch(`/api/v1/reviews/${review.id}/prisma/?format=svg`, {
        headers: token ? { Authorization: `Token ${token}` } : {},
      });
      if (!response.ok) throw new Error("Could not generate PRISMA diagram.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `prisma-${review.id}.svg`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught);
    }
  };

  if (error) return <ErrorBox error={error} />;
  if (!local) return <Loading label="Deriving PRISMA counts…" />;
  const identification = (local.identification as Row) || {};
  const screening = (local.screening as Row) || {};
  return (
    <div className="rp-stack">
      <Panel
        title="PRISMA 2020 flow"
        subtitle="Derived from recorded searches and screening decisions; never entered by hand."
        actions={
          <button type="button" className="rp-button" onClick={() => void downloadSvg()}>
            Download SVG
          </button>
        }
      >
        <div className="rp-stat-grid">
          <div className="rp-stat">
            <span className="rp-stat-label">Records identified</span>
            <span className="rp-stat-value">{identification.records_identified ?? 0}</span>
          </div>
          <div className="rp-stat">
            <span className="rp-stat-label">Duplicates removed</span>
            <span className="rp-stat-value">{screening.duplicates_removed ?? 0}</span>
          </div>
          <div className="rp-stat">
            <span className="rp-stat-label">Records screened</span>
            <span className="rp-stat-value">{screening.records_screened ?? 0}</span>
          </div>
          <div className="rp-stat">
            <span className="rp-stat-label">Excluded at title/abstract</span>
            <span className="rp-stat-value">{screening.records_excluded ?? 0}</span>
          </div>
          <div className="rp-stat">
            <span className="rp-stat-label">Reports assessed</span>
            <span className="rp-stat-value">{screening.reports_assessed_for_eligibility ?? 0}</span>
          </div>
          <div className="rp-stat">
            <span className="rp-stat-label">Studies included</span>
            <span className="rp-stat-value">{screening.studies_included ?? 0}</span>
          </div>
        </div>
        <p className="rp-muted">{String(local.derivation_note || "")}</p>
      </Panel>
      <Panel title="Exclusion reasons">
        {Array.isArray(local.exclusion_reasons) && (local.exclusion_reasons as Row[]).length > 0 ? (
          <ul className="rp-list">
            {(local.exclusion_reasons as Row[]).map((reason) => (
              <li key={String(reason.reason)}>
                <div>
                  <strong>{String(reason.reason)}</strong>
                </div>
                <span>{String(reason.count)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="rp-muted">No exclusions recorded.</p>
        )}
      </Panel>
    </div>
  );
}

function Synthesis({ review }: { review: Review }) {
  const [data, setData] = useState<Row | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api<Row>(`/api/v1/reviews/${review.id}/synthesis/`)
      .then(setData)
      .catch(setError);
  }, [review.id]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading label="Loading synthesis…" />;
  const synthesis = (data.synthesis as Row) || {};
  return (
    <Panel title="Evidence synthesis" subtitle="Structured narrative synthesis, not a meta-analysis.">
      <p className="rp-muted">Included studies: {String(data.included_studies)}</p>
      <h3>Themes</h3>
      <ul className="rp-list">
        {(synthesis.themes as Row[] | undefined)?.map((theme) => (
          <li key={String(theme.theme)}>
            <div>
              <strong>{String(theme.theme)}</strong>
            </div>
            <span>{String(theme.mentions)}</span>
          </li>
        ))}
      </ul>
      <h3>Evidence table</h3>
      <pre className="rp-code-block">{JSON.stringify(synthesis.evidence_table, null, 2)}</pre>
    </Panel>
  );
}