import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, post } from "../api";
import { useWorkspace } from "../context";
import type { SearchResponse, SearchResult } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Loading, Modal, Panel } from "../ui";

const DEFAULT_PROVIDERS = ["arxiv", "openalex", "crossref", "semantic_scholar", "pubmed"];

export default function Discovery({ route }: { route: { query: URLSearchParams } }) {
  const { activeProject, navigate } = useWorkspace();
  const [providers, setProviders] = useState<Record<string, { available: boolean; reason: string }>>(
    {},
  );
  const [selectedProviders, setSelectedProviders] = useState<string[]>(DEFAULT_PROVIDERS);
  const [query, setQuery] = useState(route.query.get("q") || "");
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [openAccess, setOpenAccess] = useState(false);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [selected, setSelected] = useState<SearchResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saveTitle, setSaveTitle] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api<{ providers: Record<string, { available: boolean; reason: string }> }>(
      "/api/v1/discovery/providers/",
    )
      .then((data) => setProviders(data.providers))
      .catch(setError);
  }, []);

  const search = async (event: FormEvent) => {
    event.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      const response = await post<SearchResponse>("/api/v1/discovery/search/", {
        query,
        providers: selectedProviders,
        filters: {
          year_from: yearFrom || undefined,
          year_to: yearTo || undefined,
          open_access: openAccess || undefined,
        },
        limit: 20,
        project_id: activeProject?.id,
      });
      setResult(response);
      if (response.failed_providers.length) {
        setNotice(
          `Some providers failed (${response.failed_providers.join(", ")}); successful results are still shown.`,
        );
      }
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  const importResult = async (item: SearchResult) => {
    if (!activeProject) {
      setError(new Error("Select a research project before importing."));
      return;
    }
    const identifier = item.doi || item.arxiv_id || item.title;
    try {
      await post("/api/v1/discovery/papers/import/", {
        identifier,
        project_id: activeProject.id,
      });
      setNotice(`Imported “${item.title}” into ${activeProject.title}.`);
    } catch (caught) {
      setError(caught);
    }
  };

  const saveSearch = async () => {
    if (!saveTitle.trim()) return;
    await post("/api/v1/discovery/saved-searches/", {
      title: saveTitle,
      query,
      providers: selectedProviders,
      filters: { year_from: yearFrom || undefined, year_to: yearTo || undefined },
      project: activeProject?.id || null,
    });
    setSaveTitle("");
    setNotice("Search saved. Alerts will run on the configured schedule.");
  };

  const toggleProvider = (name: string) => {
    setSelectedProviders((current) =>
      current.includes(name) ? current.filter((item) => item !== name) : [...current, name],
    );
  };

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Discovery</span>
          <h1>Academic search</h1>
          <p>
            One interface across scholarly providers. Results are normalised, deduplicated and
            keep their provider provenance.
          </p>
        </div>
      </header>

      <Panel title="Search across providers">
        <form className="rp-form" onSubmit={search}>
          <div className="rp-search-row">
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="e.g. hybrid retrieval for multi-hop question answering"
              aria-label="Search query"
            />
            <button type="submit" className="rp-button rp-button-primary" disabled={busy}>
              {busy ? "Searching…" : "Search"}
            </button>
          </div>
          <div className="rp-filter-row">
            <Field label="Year from">
              <input
                type="number"
                value={yearFrom}
                onChange={(event) => setYearFrom(event.target.value)}
                placeholder="2018"
              />
            </Field>
            <Field label="Year to">
              <input
                type="number"
                value={yearTo}
                onChange={(event) => setYearTo(event.target.value)}
                placeholder="2026"
              />
            </Field>
            <label className="rp-check">
              <input
                type="checkbox"
                checked={openAccess}
                onChange={(event) => setOpenAccess(event.target.checked)}
              />
              Open access only
            </label>
          </div>
          <div className="rp-provider-row">
            {Object.entries(providers).map(([name, status]) => (
              <label
                key={name}
                className={`rp-provider ${status.available ? "" : "is-disabled"}`}
                title={status.reason || "Available"}
              >
                <input
                  type="checkbox"
                  checked={selectedProviders.includes(name)}
                  disabled={!status.available}
                  onChange={() => toggleProvider(name)}
                />
                {name.replaceAll("_", " ")}
              </label>
            ))}
          </div>
          <div className="rp-actions">
            <button type="button" className="rp-button" onClick={() => setSaveTitle(" ")}>
              Save this search
            </button>
            {!activeProject && (
              <span className="rp-muted">Select a project to import results into your library.</span>
            )}
          </div>
        </form>
        {error !== null && <ErrorBox error={error} />}
        {notice && <div className="rp-notice">{notice}</div>}
      </Panel>

      {saveTitle !== "" && (
        <Panel title="Save search">
          <div className="rp-inline-form">
            <input
              value={saveTitle.trim()}
              onChange={(event) => setSaveTitle(event.target.value)}
              placeholder="Search title for alerts"
            />
            <button type="button" className="rp-button rp-button-primary" onClick={() => void saveSearch()}>
              Save
            </button>
            <button type="button" className="rp-button" onClick={() => setSaveTitle("")}>
              Cancel
            </button>
          </div>
        </Panel>
      )}

      {busy && <Loading label="Searching scholarly providers…" />}

      {result && (
        <>
          <div className="rp-stat-grid">
            <div className="rp-stat">
              <span className="rp-stat-label">Results</span>
              <span className="rp-stat-value">{result.results.length}</span>
            </div>
            <div className="rp-stat">
              <span className="rp-stat-label">Duplicates consolidated</span>
              <span className="rp-stat-value">{result.duplicate_count}</span>
            </div>
            <div className="rp-stat">
              <span className="rp-stat-label">Providers responding</span>
              <span className="rp-stat-value">
                {Object.values(result.provider_status).filter((status) => status.ok).length}
              </span>
            </div>
          </div>

          <Panel title={`Results for “${result.query}”`}>
            {result.results.length === 0 ? (
              <EmptyState title="No results">
                Try broader terms or additional providers. Failed providers are reported above,
                not treated as empty results.
              </EmptyState>
            ) : (
              <ul className="rp-result-list">
                {result.results.map((item) => (
                  <li key={`${item.provider}-${item.provider_id || item.title}`}>
                    <div className="rp-result-main">
                      <button type="button" className="rp-result-title" onClick={() => setSelected(item)}>
                        {item.title}
                      </button>
                      <p className="rp-muted">
                        {(item.authors || []).slice(0, 5).map((author) => author.name).join(", ")}
                        {item.publication_year ? ` · ${item.publication_year}` : ""}
                        {item.venue ? ` · ${item.venue}` : ""}
                      </p>
                      {item.abstract && <p className="rp-abstract">{item.abstract.slice(0, 320)}…</p>}
                      <div className="rp-chip-row">
                        {(item.providers || item.sources?.map((source) => source.provider) || []).map(
                          (provider) => (
                            <Badge key={provider}>{provider}</Badge>
                          ),
                        )}
                        {item.open_access && <Badge tone="success">open access</Badge>}
                        {item.doi && <span className="rp-mono">{item.doi}</span>}
                        {item.ranking && (
                          <span className="rp-muted">relevance {item.ranking.relevance}</span>
                        )}
                      </div>
                    </div>
                    <div className="rp-result-actions">
                      <button
                        type="button"
                        className="rp-button rp-button-small"
                        onClick={() => void importResult(item)}
                        disabled={!activeProject}
                      >
                        Add to library
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Provider status" subtitle="A failure is reported per provider, never hidden.">
            <ul className="rp-list">
              {Object.entries(result.provider_status).map(([name, status]) => (
                <li key={name}>
                  <div>
                    <strong>{name.replaceAll("_", " ")}</strong>
                    <small>
                      {status.ok
                        ? `${status.count} result(s)`
                        : status.error || "Unavailable"}
                      {status.rate_limited ? " · rate limited" : ""}
                    </small>
                  </div>
                  <Badge tone={status.ok ? "success" : "danger"}>
                    {status.ok ? "ok" : "failed"}
                  </Badge>
                </li>
              ))}
            </ul>
          </Panel>
        </>
      )}

      {selected && (
        <Modal title={selected.title} onClose={() => setSelected(null)} wide>
          <div className="rp-stack">
            <p className="rp-muted">
              {(selected.authors || []).map((author) => author.name).join(", ")}
              {selected.publication_year ? ` · ${selected.publication_year}` : ""}
            </p>
            <p>{selected.abstract || "No abstract supplied by the provider."}</p>
            <dl className="rp-meta-grid">
              <div>
                <dt>DOI</dt>
                <dd>{selected.doi || "—"}</dd>
              </div>
              <div>
                <dt>arXiv</dt>
                <dd>{selected.arxiv_id || "—"}</dd>
              </div>
              <div>
                <dt>Venue</dt>
                <dd>{selected.venue || "—"}</dd>
              </div>
              <div>
                <dt>Citations</dt>
                <dd>{selected.citation_count ?? "unavailable"}</dd>
              </div>
              <div>
                <dt>Metadata</dt>
                <dd>{selected.metadata_status || "provider record"}</dd>
              </div>
              <div>
                <dt>Sources</dt>
                <dd>
                  {(selected.sources || []).map((source) => source.provider).join(", ") || "—"}
                </dd>
              </div>
            </dl>
            <div className="rp-actions">
              <button
                type="button"
                className="rp-button rp-button-primary"
                onClick={() => void importResult(selected)}
                disabled={!activeProject}
              >
                Import into library
              </button>
              {selected.doi && (
                <button
                  type="button"
                  className="rp-button"
                  onClick={() => {
                    void navigator.clipboard?.writeText(selected.doi || "");
                    setNotice("DOI copied.");
                  }}
                >
                  Copy DOI
                </button>
              )}
              {selected.sources?.[0]?.url && (
                <a className="rp-button" href={selected.sources[0].url} target="_blank" rel="noreferrer">
                  Open source record
                </a>
              )}
            </div>
            {activeProject && (
              <button type="button" className="rp-text-link" onClick={() => navigate("library")}>
                Open the library for {activeProject.title} →
              </button>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}