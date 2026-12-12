import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, formatDateTime, post, readSSE } from "../api";
import type { SSEEvent } from "../api";
import { useWorkspace } from "../context";
import type { EvidenceClaim, Page, ResearchRun } from "../types";
import { Badge, EmptyState, ErrorBox, Panel, statusTone } from "../ui";

interface EventLog {
  type: string;
  detail: string;
}

export default function Assistant() {
  const { activeProject } = useWorkspace();
  const [query, setQuery] = useState("");
  const [runId, setRunId] = useState("");
  const [status, setStatus] = useState("idle");
  const [answer, setAnswer] = useState("");
  const [plan, setPlan] = useState<Record<string, unknown> | null>(null);
  const [claims, setClaims] = useState<EvidenceClaim[]>([]);
  const [events, setEvents] = useState<EventLog[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [history, setHistory] = useState<ResearchRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<ResearchRun | null>(null);
  const abortRef = useRef<(() => void) | null>(null);

  const loadHistory = () => {
    if (!activeProject) return;
    api<Page<ResearchRun>>(`/api/v1/projects/${activeProject.id}/research-runs/`)
      .then((page) => setHistory(page.results))
      .catch(setError);
  };

  useEffect(() => {
    loadHistory();
    return () => abortRef.current?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProject?.id]);

  const applyEvent = (event: SSEEvent) => {
    const type = String(event.type || "message");
    if (type === "research_plan") {
      setPlan((event.plan as Record<string, unknown>) || null);
      setStatus("running");
      setEvents((current) => [...current, { type, detail: "Research plan created." }]);
    } else if (type === "agent_started") {
      setEvents((current) => [...current, { type, detail: `${String(event.agent)} started.` }]);
    } else if (type === "agent_completed") {
      const extra = event.status === "failed" ? `failed: ${String(event.error)}` : "completed";
      setEvents((current) => [
        ...current,
        { type, detail: `${String(event.agent)} ${extra}.` },
      ]);
    } else if (type === "evidence_extracted") {
      setClaims((event.claims as EvidenceClaim[]) || []);
      setEvents((current) => [
        ...current,
        { type, detail: `${String(event.count)} evidence claim(s) extracted.` },
      ]);
    } else if (type === "answer_chunk") {
      setAnswer((current) => current + String(event.content || ""));
    } else if (type === "research_completed") {
      setStatus("completed");
      const summary = (event.summary as Record<string, unknown>) || {};
      setWarnings((summary.warnings as string[]) || []);
      if (event.answer) setAnswer(String(event.answer));
      loadHistory();
    } else if (type === "research_failed") {
      setStatus("failed");
      setError(new Error(String(event.error || "Research run failed.")));
    } else if (type === "research_cancelled") {
      setStatus("cancelled");
    } else if (type === "research_started") {
      setStatus("running");
    }
  };

  const start = async (event: FormEvent) => {
    event.preventDefault();
    if (!activeProject || !query.trim()) return;
    setError(null);
    setAnswer("");
    setClaims([]);
    setEvents([]);
    setWarnings([]);
    setPlan(null);
    setStatus("starting");
    try {
      const response = await post<{
        run: ResearchRun;
        stream_url: string;
      }>(`/api/v1/projects/${activeProject.id}/research-runs/`, { query });
      setRunId(response.run.id);
      setStatus("running");
      abortRef.current?.();
      abortRef.current = readSSE(
        response.stream_url,
        applyEvent,
        (streamError) => {
          setError(streamError);
          setStatus("failed");
        },
      );
    } catch (caught) {
      setError(caught);
      setStatus("failed");
    }
  };

  const cancel = async () => {
    if (!runId) return;
    abortRef.current?.();
    try {
      await post(`/api/v1/research-runs/${runId}/cancel/`, {});
      setStatus("cancelled");
    } catch (caught) {
      setError(caught);
    }
  };

  const openRun = async (run: ResearchRun) => {
    setSelectedRun(run);
    setAnswer(run.result_summary?.answer || "");
    setPlan(run.plan || null);
    setWarnings(run.result_summary?.warnings || []);
    setStatus(run.status);
    setRunId(run.id);
    try {
      const evidence = await api<{ claims: EvidenceClaim[] }>(
        `/api/v1/research-runs/${run.id}/evidence/`,
      );
      setClaims(evidence.claims);
    } catch (caught) {
      setError(caught);
    }
  };

  if (!activeProject) {
    return <EmptyState title="Select a research project">Research runs answer only from a project&apos;s library.</EmptyState>;
  }

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Research intelligence</span>
          <h1>AI research runs</h1>
          <p>
            Multi-agent evidence synthesis over {activeProject.title}. Every claim is linked to a
            passage; unsupported claims are labelled.
          </p>
        </div>
      </header>

      <Panel title="Ask a research question">
        <form className="rp-form" onSubmit={start}>
          <textarea
            rows={3}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="How does hybrid retrieval affect multi-hop question answering compared with dense retrieval?"
          />
          <div className="rp-actions">
            <button type="submit" className="rp-button rp-button-primary" disabled={status === "running"}>
              Start research run
            </button>
            {status === "running" && (
              <button type="button" className="rp-button rp-button-danger" onClick={() => void cancel()}>
                Stop research
              </button>
            )}
            <Badge tone={statusTone(status)}>{status}</Badge>
          </div>
        </form>
        {error !== null && <ErrorBox error={error} />}
      </Panel>

      <div className="rp-two-col rp-two-col-wide">
        <Panel title="Research output">
          {plan && (
            <div className="rp-plan">
              <strong>Research plan</strong>
              <ol>
                {((plan.steps as string[]) || []).map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
              {Array.isArray(plan.queries) && (
                <p className="rp-muted">Queries: {(plan.queries as string[]).join(" · ")}</p>
              )}
            </div>
          )}
          {warnings.length > 0 && (
            <div className="rp-notice rp-notice-warn">
              {warnings.map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </div>
          )}
          {answer ? (
            <div className="rp-answer">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{answer}</ReactMarkdown>
            </div>
          ) : status === "running" ? (
            <p className="rp-muted">Retrieving passages and running agents…</p>
          ) : (
            <p className="rp-muted">The answer will appear here, with evidence below.</p>
          )}
        </Panel>

        <Panel title="Run progress">
          {events.length === 0 ? (
            <p className="rp-muted">No events yet.</p>
          ) : (
            <ol className="rp-event-log">
              {events.map((event, index) => (
                <li key={`${event.type}-${index}`}>
                  <Badge>{event.type}</Badge>
                  <span>{event.detail}</span>
                </li>
              ))}
            </ol>
          )}
        </Panel>
      </div>

      <Panel title="Evidence claims" subtitle="Automatic passage checks; human review is separate.">
        {claims.length === 0 ? (
          <p className="rp-muted">No evidence claims extracted yet.</p>
        ) : (
          <ul className="rp-claim-list">
            {claims.map((claim) => (
              <li key={claim.id}>
                <div className="rp-claim-head">
                  <Badge tone={statusTone(claim.status)}>{claim.status.replaceAll("_", " ")}</Badge>
                </div>
                <p>{claim.claim_text}</p>
                {claim.references.map((reference) => (
                  <blockquote key={reference.id}>
                    <small>
                      {reference.paper_title || "Source"} · p. {reference.page_number ?? "—"} ·{" "}
                      {reference.relationship_type}
                    </small>
                    <p>{reference.excerpt}</p>
                  </blockquote>
                ))}
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel title="Recent runs">
        {history.length === 0 ? (
          <p className="rp-muted">No runs yet.</p>
        ) : (
          <ul className="rp-list">
            {history.map((run) => (
              <li key={run.id}>
                <div>
                  <strong>{run.query}</strong>
                  <small>
                    <Badge tone={statusTone(run.status)}>{run.status}</Badge>{" "}
                    {formatDateTime(run.created_at)} · {run.evidence_count} claims
                  </small>
                </div>
                <button type="button" className="rp-button rp-button-small" onClick={() => void openRun(run)}>
                  Inspect
                </button>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      {selectedRun && (
        <p className="rp-muted">
          Inspecting run {selectedRun.id.slice(0, 8)} · status {selectedRun.status}
        </p>
      )}
    </div>
  );
}