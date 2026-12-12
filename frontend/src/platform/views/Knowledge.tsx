import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { api, formatDate, post } from "../api";
import { useWorkspace } from "../context";
import type { GapReport, GraphEdge, GraphNode, GraphResponse, Page } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Loading, Panel, Tabs } from "../ui";

type Row = Record<string, any>;

export default function Knowledge() {
  const { activeProject } = useWorkspace();
  const [tab, setTab] = useState("graph");
  if (!activeProject) {
    return <EmptyState title="Select a research project">The knowledge graph expands per project.</EmptyState>;
  }
  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Scientific connections</span>
          <h1>Knowledge graph &amp; gap radar</h1>
          <p>
            Explore evidence-backed relationships in {activeProject.title}. Graph views expand
            lazily, and every edge keeps its provenance.
          </p>
        </div>
      </header>
      <Tabs
        tabs={[
          { id: "graph", label: "Graph explorer" },
          { id: "gaps", label: "Gap radar" },
          { id: "trends", label: "Trends" },
        ]}
        active={tab}
        onChange={setTab}
      />
      {tab === "graph" && <GraphExplorer projectId={activeProject.id} />}
      {tab === "gaps" && <GapRadar projectId={activeProject.id} />}
      {tab === "trends" && <Trends projectId={activeProject.id} />}
    </div>
  );
}

function GraphExplorer({ projectId }: { projectId: string }) {
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [entityType, setEntityType] = useState("");
  const [relationType, setRelationType] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [busy, setBusy] = useState(false);

  const load = (params = "") => {
    setError(null);
    setBusy(true);
    api<GraphResponse>(`/api/v1/projects/${projectId}/graph/${params}`)
      .then(setGraph)
      .catch(setError)
      .finally(() => setBusy(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const rebuild = async () => {
    setBusy(true);
    try {
      await post(`/api/v1/projects/${projectId}/graph/`, {});
      load(buildQuery(entityType, relationType, yearFrom));
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  const expand = (node: GraphNode) => {
    setSelected(node);
    load(`?entity_id=${node.id}${relationType ? `&relation_type=${relationType}` : ""}`);
  };

  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    const nodes = graph?.nodes || [];
    nodes.forEach((node, index) => {
      const angle = (index / Math.max(1, nodes.length)) * Math.PI * 2 - Math.PI / 2;
      const radius = nodes.length <= 8 ? 150 : 210;
      map.set(node.id, {
        x: 360 + Math.cos(angle) * radius,
        y: 280 + Math.sin(angle) * radius,
      });
    });
    return map;
  }, [graph]);

  return (
    <div className="rp-stack">
      <Panel
        title="Graph explorer"
        actions={
          <div className="rp-actions">
            <button type="button" className="rp-button" onClick={() => void rebuild()} disabled={busy}>
              Rebuild graph
            </button>
            <button
              type="button"
              className="rp-button"
              onClick={() => load(buildQuery(entityType, relationType, yearFrom))}
            >
              Apply filters
            </button>
          </div>
        }
      >
        <div className="rp-filter-row">
          <Field label="Entity type">
            <select value={entityType} onChange={(event) => setEntityType(event.target.value)}>
              <option value="">All</option>
              {["paper", "author", "institution", "topic", "methodology", "dataset", "research_question"].map(
                (type) => (
                  <option key={type} value={type}>
                    {type.replaceAll("_", " ")}
                  </option>
                ),
              )}
            </select>
          </Field>
          <Field label="Relationship">
            <input
              value={relationType}
              onChange={(event) => setRelationType(event.target.value)}
              placeholder="cites, investigates…"
            />
          </Field>
          <Field label="Published from">
            <input
              type="number"
              value={yearFrom}
              onChange={(event) => setYearFrom(event.target.value)}
              placeholder="2020"
            />
          </Field>
        </div>
        {error !== null && <ErrorBox error={error} onRetry={() => load()} />}
        {busy && !graph && <Loading label="Loading graph…" />}
        {graph && (
          <>
            <svg className="rp-graph" viewBox="0 0 720 560" role="img" aria-label="Knowledge graph">
              {graph.edges.map((edge: GraphEdge) => {
                const source = positions.get(edge.source);
                const target = positions.get(edge.target);
                if (!source || !target) return null;
                return (
                  <g key={edge.id}>
                    <line
                      x1={source.x}
                      y1={source.y}
                      x2={target.x}
                      y2={target.y}
                      className="rp-graph-edge"
                    />
                    <text
                      x={(source.x + target.x) / 2}
                      y={(source.y + target.y) / 2}
                      className="rp-graph-edge-label"
                    >
                      {edge.type}
                    </text>
                  </g>
                );
              })}
              {graph.nodes.map((node) => {
                const point = positions.get(node.id);
                if (!point) return null;
                return (
                  <g
                    key={node.id}
                    transform={`translate(${point.x},${point.y})`}
                    className="rp-graph-node"
                    onClick={() => expand(node)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") expand(node);
                    }}
                  >
                    <circle r={selected?.id === node.id ? 18 : 13} />
                    <text y={30}>{node.name.slice(0, 42)}</text>
                  </g>
                );
              })}
            </svg>
            <p className="rp-muted">
              {graph.nodes.length} nodes, {graph.edges.length} relationships
              {graph.truncated ? " (truncated; expand a node for more)" : ""}. Click a node to
              expand its neighbourhood.
            </p>
          </>
        )}
      </Panel>

      {selected && (
        <Panel title={selected.name} subtitle={`${selected.type} · provenance retained`}>
          <dl className="rp-meta-grid">
            <div>
              <dt>Entity id</dt>
              <dd className="rp-mono">{selected.id}</dd>
            </div>
            <div>
              <dt>Provenance</dt>
              <dd>{JSON.stringify(selected.provenance)}</dd>
            </div>
            {Object.entries(selected.metadata || {}).map(([key, value]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{String(value)}</dd>
              </div>
            ))}
          </dl>
        </Panel>
      )}

      {graph?.note && <p className="rp-muted rp-note">{graph.note}</p>}
    </div>
  );
}

function buildQuery(entityType: string, relationType: string, yearFrom: string): string {
  const params = new URLSearchParams();
  if (entityType) params.set("entity_type", entityType);
  if (relationType) params.set("relation_type", relationType);
  if (yearFrom) params.set("year_from", yearFrom);
  return params.toString() ? `?${params.toString()}` : "";
}

function GapRadar({ projectId }: { projectId: string }) {
  const [domain, setDomain] = useState("");
  const [reports, setReports] = useState<GapReport[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const load = () => {
    api<Page<GapReport>>(`/api/v1/projects/${projectId}/gaps/`)
      .then((page) => setReports(page.results))
      .catch(setError);
  };
  useEffect(load, [projectId]);

  const generate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      await post(`/api/v1/projects/${projectId}/gaps/`, { domain });
      setDomain("");
      load();
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Generate a gap report" subtitle="Candidate gaps are hypotheses derived from reported limitations.">
        <form className="rp-inline-form" onSubmit={generate}>
          <input
            value={domain}
            onChange={(event) => setDomain(event.target.value)}
            placeholder="Research domain, e.g. retrieval augmented generation"
            required
          />
          <button type="submit" className="rp-button rp-button-primary" disabled={busy}>
            {busy ? "Analysing…" : "Analyse library"}
          </button>
        </form>
        {error !== null && <ErrorBox error={error} onRetry={load} />}
      </Panel>

      {reports.length === 0 ? (
        <EmptyState title="No gap reports yet">
          A report requires enough project evidence to compare limitations across studies.
        </EmptyState>
      ) : (
        reports.map((report) => (
          <Panel
            key={report.id}
            title={`Gap report: ${report.domain}`}
            subtitle={`${formatDate(report.created_at)} · ${report.status}`}
            actions={<Badge>{String((report.corpus as Row).papers || 0)} papers</Badge>}
          >
            {(report.candidate_gaps || []).length === 0 ? (
              <p className="rp-muted">
                No recurring limitation pattern met the minimum evidence threshold.
              </p>
            ) : (
              <ul className="rp-gap-list">
                {report.candidate_gaps.map((gap, index) => (
                  <li key={`${report.id}-${index}`}>
                    <div className="rp-chip-row">
                      <Badge tone="warn">{gap.label.replaceAll("_", " ")}</Badge>
                      <Badge>confidence: {gap.confidence}</Badge>
                    </div>
                    <strong>{gap.gap}</strong>
                    <p className="rp-muted">
                      Supporting studies: {gap.supporting_studies.join(", ")}
                    </p>
                    {gap.supporting_passages.slice(0, 2).map((passage, passageIndex) => (
                      <blockquote key={passageIndex}>
                        <small>
                          {passage.paper_title} · p. {passage.page_number ?? "—"}
                        </small>
                        <p>{passage.excerpt}</p>
                      </blockquote>
                    ))}
                    <details>
                      <summary>Suggested questions and alternative explanations</summary>
                      <ul>
                        {gap.suggested_research_questions.map((question) => (
                          <li key={question}>{question}</li>
                        ))}
                      </ul>
                      <ul>
                        {gap.alternative_explanations.map((explanation) => (
                          <li key={explanation}>{explanation}</li>
                        ))}
                      </ul>
                    </details>
                  </li>
                ))}
              </ul>
            )}
            <p className="rp-muted">{String(report.corpus.coverage_warning || "")}</p>
          </Panel>
        ))
      )}
    </div>
  );
}

function Trends({ projectId }: { projectId: string }) {
  const [data, setData] = useState<Row | null>(null);
  const [papers, setPapers] = useState<Row[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    Promise.all([
      api<Row>(`/api/v1/projects/${projectId}/trends/`),
      api<Row>(`/api/v1/projects/${projectId}/foundational-papers/`),
    ])
      .then(([trends, foundational]) => {
        setData(trends);
        setPapers(foundational.papers || []);
      })
      .catch(setError);
  }, [projectId]);

  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading label="Computing research trends…" />;
  const volume = (data.publication_volume_by_year as Row[]) || [];
  const maxVolume = Math.max(1, ...volume.map((item) => Number(item.papers)));
  return (
    <div className="rp-stack">
      <Panel title="Corpus coverage" subtitle="Counts describe this project's library, not the literature.">
        <p className="rp-muted">{String((data.corpus as Row).coverage_warning || "")}</p>
        <div className="rp-bar-chart">
          {volume.map((item) => (
            <div key={String(item.year)} className="rp-bar">
              <span style={{ height: `${(Number(item.papers) / maxVolume) * 100}%` }} />
              <small>{String(item.year)}</small>
            </div>
          ))}
        </div>
      </Panel>

      <div className="rp-two-col">
        <Panel title="Topics">
          <ul className="rp-list">
            {((data.topic_frequency as Row[]) || []).map((topic) => (
              <li key={String(topic.topic)}>
                <div>
                  <strong>{String(topic.topic)}</strong>
                </div>
                <span>{String(topic.count)}</span>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Methods">
          <ul className="rp-list">
            {((data.methodology_popularity as Row[]) || []).map((method) => (
              <li key={String(method.method)}>
                <div>
                  <strong>{String(method.method)}</strong>
                  <small>{String(method.passage_mentions)} mentions</small>
                </div>
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <Panel title="Emerging directions" subtitle="Signals and hypotheses, not established discoveries.">
        <ul className="rp-list">
          {((data.emerging_directions as Row[]) || []).map((direction) => (
            <li key={String(direction.topic)}>
              <div>
                <strong>{String(direction.topic)}</strong>
                <small>
                  recent {String(direction.recent_count)} vs earlier {String(direction.earlier_count)}
                </small>
              </div>
              <Badge tone="warn">{String(direction.signal).replaceAll("_", " ")}</Badge>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="Foundational-paper signals">
        <ul className="rp-list">
          {papers.map((paper) => (
            <li key={String(paper.paper_id)}>
              <div>
                <strong>{String(paper.title)}</strong>
                <small>
                  {String(paper.year ?? "")} · {String(paper.citation_count ?? 0)} citations · score{" "}
                  {String(paper.score)}
                </small>
                <pre className="rp-code-block">{JSON.stringify(paper.signals, null, 2)}</pre>
              </div>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}