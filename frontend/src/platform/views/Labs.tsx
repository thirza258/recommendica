import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, formatDate, post, upload } from "../api";
import { useWorkspace } from "../context";
import type { Dataset, Page } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Panel, Tabs, statusTone } from "../ui";

type Row = Record<string, any>;

const ANALYSES = [
  "descriptive",
  "frequency",
  "correlation",
  "ttest",
  "anova",
  "chi_square",
  "nonparametric",
  "normality",
  "confidence_interval",
  "linear_regression",
  "logistic_regression",
  "power",
];

export default function Labs() {
  const { activeProject } = useWorkspace();
  const [tab, setTab] = useState("data");
  if (!activeProject) {
    return <EmptyState title="Select a research project">Datasets and experiments are project-scoped.</EmptyState>;
  }
  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Research operations</span>
          <h1>Data &amp; experiment lab</h1>
          <p>Import datasets, validate statistical assumptions, preserve reproducibility records.</p>
        </div>
      </header>
      <Tabs
        tabs={[
          { id: "data", label: "Data Lab" },
          { id: "statistics", label: "Statistics Lab" },
          { id: "experiments", label: "Experiment Lab" },
        ]}
        active={tab}
        onChange={setTab}
      />
      {tab === "data" && <DataLab projectId={activeProject.id} />}
      {tab === "statistics" && <StatisticsLab projectId={activeProject.id} />}
      {tab === "experiments" && <ExperimentLab projectId={activeProject.id} />}
    </div>
  );
}

function DataLab({ projectId }: { projectId: string }) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selected, setSelected] = useState<Dataset | null>(null);
  const [preview, setPreview] = useState<Row | null>(null);
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = () => {
    api<Page<Dataset>>(`/api/v1/datasets/?project_id=${projectId}`)
      .then((page) => {
        setDatasets(page.results);
        if (!selected && page.results[0]) setSelected(page.results[0]);
      })
      .catch(setError);
  };
  useEffect(load, [projectId]);

  useEffect(() => {
    if (!selected) return;
    api<Row>(`/api/v1/datasets/${selected.id}/preview/`)
      .then(setPreview)
      .catch(setError);
  }, [selected?.id]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const dataset = await post<Dataset>("/api/v1/datasets/", {
        project_id: projectId,
        name,
      });
      setName("");
      setSelected(dataset);
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  const uploadVersion = async () => {
    if (!selected || !file) return;
    const form = new FormData();
    form.set("file", file);
    try {
      await upload(`/api/v1/datasets/${selected.id}/versions/`, form);
      setFile(null);
      load();
      const refreshed = await api<Dataset>(`/api/v1/datasets/${selected.id}/`);
      setSelected(refreshed);
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Datasets">
        <form className="rp-inline-form" onSubmit={create}>
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Dataset name" required />
          <button type="submit" className="rp-button rp-button-primary">
            Create dataset
          </button>
        </form>
        {error !== null && <ErrorBox error={error} onRetry={load} />}
        <ul className="rp-list">
          {datasets.map((dataset) => (
            <li key={dataset.id}>
              <button type="button" className="rp-text-link" onClick={() => setSelected(dataset)}>
                <strong>{dataset.name}</strong>
              </button>
              <small>{dataset.versions.length} version(s)</small>
            </li>
          ))}
        </ul>
      </Panel>

      {selected && (
        <Panel
          title={`${selected.name} · preview`}
          subtitle={
            selected.versions[0]
              ? `v${selected.versions[0].version} · ${selected.versions[0].row_count ?? "?"} rows · ${selected.versions[0].column_count ?? "?"} columns`
              : "No version uploaded yet"
          }
          actions={
            <div className="rp-actions">
              <input
                type="file"
                accept=".csv,.json,.parquet"
                onChange={(event) => setFile(event.target.files?.[0] || null)}
              />
              <button type="button" className="rp-button" onClick={() => void uploadVersion()} disabled={!file}>
                Upload version
              </button>
            </div>
          }
        >
          {preview ? (
            <>
              <div className="rp-table-wrap">
                <table className="rp-table">
                  <thead>
                    <tr>
                      {(preview.preview?.columns as string[] || []).map((column) => (
                        <th key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {((preview.preview?.rows as Row[]) || []).slice(0, 30).map((row, index) => (
                      <tr key={index}>
                        {((preview.preview?.columns as string[]) || []).map((column) => (
                          <td key={column}>{String(row[column] ?? "")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="rp-stat-grid">
                <div className="rp-stat">
                  <span className="rp-stat-label">Rows</span>
                  <span className="rp-stat-value">{preview.profile?.rows ?? 0}</span>
                </div>
                <div className="rp-stat">
                  <span className="rp-stat-label">Missing cells</span>
                  <span className="rp-stat-value">{preview.profile?.missing_cells ?? 0}</span>
                </div>
                <div className="rp-stat">
                  <span className="rp-stat-label">Duplicate rows</span>
                  <span className="rp-stat-value">{preview.profile?.duplicate_rows ?? 0}</span>
                </div>
              </div>
              <details>
                <summary>Column profile</summary>
                <pre className="rp-code-block">
                  {JSON.stringify(preview.profile?.columns_profile, null, 2)}
                </pre>
              </details>
            </>
          ) : (
            <p className="rp-muted">Upload a CSV, JSON or Parquet version to inspect it.</p>
          )}
        </Panel>
      )}
    </div>
  );
}

function StatisticsLab({ projectId }: { projectId: string }) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [versionId, setVersionId] = useState("");
  const [analysisType, setAnalysisType] = useState("ttest");
  const [variables, setVariables] = useState('{\n  "value_column": "score",\n  "group_column": "group"\n}');
  const [configuration, setConfiguration] = useState('{\n  "groups": []\n}');
  const [result, setResult] = useState<Row | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Page<Dataset>>(`/api/v1/datasets/?project_id=${projectId}`)
      .then((page) => {
        setDatasets(page.results);
        const version = page.results[0]?.versions?.[0]?.id;
        if (version) setVersionId(version);
      })
      .catch(setError);
  }, [projectId]);

  const run = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await post<Row>("/api/v1/analyses/", {
        dataset_version_id: versionId,
        analysis_type: analysisType,
        variables: JSON.parse(variables),
        configuration: JSON.parse(configuration),
      });
      setResult(response);
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Statistical analysis" subtitle="The server validates assumptions before presenting a result.">
        <form className="rp-form" onSubmit={run}>
          <Field label="Dataset version">
            <select value={versionId} onChange={(event) => setVersionId(event.target.value)}>
              {datasets.flatMap((dataset) =>
                dataset.versions.map((version) => (
                  <option key={version.id} value={version.id}>
                    {dataset.name} · v{version.version}
                  </option>
                )),
              )}
            </select>
          </Field>
          <Field label="Analysis">
            <select value={analysisType} onChange={(event) => setAnalysisType(event.target.value)}>
              {ANALYSES.map((analysis) => (
                <option key={analysis}>{analysis}</option>
              ))}
            </select>
          </Field>
          <Field label="Variables (JSON)">
            <textarea className="rp-code" rows={5} value={variables} onChange={(event) => setVariables(event.target.value)} />
          </Field>
          <Field label="Configuration (JSON)">
            <textarea className="rp-code" rows={4} value={configuration} onChange={(event) => setConfiguration(event.target.value)} />
          </Field>
          {error !== null && <ErrorBox error={error} />}
          <button type="submit" className="rp-button rp-button-primary" disabled={busy || !versionId}>
            {busy ? "Running…" : "Run analysis"}
          </button>
        </form>
      </Panel>

      {result && (
        <Panel title="Result" subtitle="Reproducibility metadata and interpretation limits are recorded.">
          <div className="rp-chip-row">
            <Badge tone={statusTone("completed")}>{String(result.analysis_type)}</Badge>
            <Badge>dataset v{String(result.dataset?.version ?? "")}</Badge>
          </div>
          <h3>Results</h3>
          <pre className="rp-code-block">{JSON.stringify(result.results, null, 2)}</pre>
          <h3>Assumptions</h3>
          <pre className="rp-code-block">{JSON.stringify(result.assumptions, null, 2)}</pre>
          {Array.isArray(result.warnings) && result.warnings.length > 0 && (
            <div className="rp-notice rp-notice-warn">
              {(result.warnings as string[]).map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </div>
          )}
          <p className="rp-muted">{String(result.interpretation_limits || "")}</p>
        </Panel>
      )}
    </div>
  );
}

function ExperimentLab({ projectId }: { projectId: string }) {
  const [experiments, setExperiments] = useState<Row[]>([]);
  const [selected, setSelected] = useState<Row | null>(null);
  const [name, setName] = useState("");
  const [runs, setRuns] = useState<Row[]>([]);
  const [parameters, setParameters] = useState('{"retriever": "hybrid"}');
  const [metrics, setMetrics] = useState('{"accuracy": 0.8}');
  const [error, setError] = useState<unknown>(null);

  const load = () => {
    api<Page<Row>>(`/api/v1/experiments/?project_id=${projectId}`)
      .then((page) => {
        setExperiments(page.results);
        if (!selected && page.results[0]) setSelected(page.results[0]);
      })
      .catch(setError);
  };
  useEffect(load, [projectId]);

  useEffect(() => {
    if (!selected) return;
    api<Page<Row>>(`/api/v1/experiments/${selected.id}/runs/`)
      .then((page) => setRuns(page.results))
      .catch(setError);
  }, [selected?.id]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const experiment = await post<Row>("/api/v1/experiments/", {
        project_id: projectId,
        name,
        configuration: {},
      });
      setName("");
      setSelected(experiment);
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  const addRun = async (event: FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    try {
      await post(`/api/v1/experiments/${selected.id}/runs/`, {
        parameters: JSON.parse(parameters),
        metrics: JSON.parse(metrics),
        random_seed: 42,
      });
      const page = await api<Page<Row>>(`/api/v1/experiments/${selected.id}/runs/`);
      setRuns(page.results);
      load();
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <Panel title="Experiments">
        <form className="rp-inline-form" onSubmit={create}>
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Experiment name" required />
          <button type="submit" className="rp-button rp-button-primary">
            Create experiment
          </button>
        </form>
        {error !== null && <ErrorBox error={error} onRetry={load} />}
        <ul className="rp-list">
          {experiments.map((experiment) => (
            <li key={String(experiment.id)}>
              <button type="button" className="rp-text-link" onClick={() => setSelected(experiment)}>
                <strong>{String(experiment.name)}</strong>
              </button>
              <Badge tone={statusTone(String(experiment.status))}>{String(experiment.status)}</Badge>
            </li>
          ))}
        </ul>
      </Panel>

      {selected && (
        <>
          <Panel title={`Record a run · ${String(selected.name)}`}>
            <form className="rp-form" onSubmit={addRun}>
              <Field label="Parameters (JSON)">
                <textarea className="rp-code" rows={4} value={parameters} onChange={(event) => setParameters(event.target.value)} />
              </Field>
              <Field label="Metrics (JSON)">
                <textarea className="rp-code" rows={4} value={metrics} onChange={(event) => setMetrics(event.target.value)} />
              </Field>
              <button type="submit" className="rp-button rp-button-primary">
                Record run
              </button>
            </form>
          </Panel>
          <Panel title="Runs" subtitle="Parameters, seeds and metrics are immutable records.">
            <div className="rp-table-wrap">
              <table className="rp-table">
                <thead>
                  <tr>
                    <th>Run</th>
                    <th>Status</th>
                    <th>Seed</th>
                    <th>Parameters</th>
                    <th>Metrics</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((run) => (
                    <tr key={String(run.id)}>
                      <td className="rp-mono">{String(run.id).slice(0, 8)}</td>
                      <td>
                        <Badge tone={statusTone(String(run.status))}>{String(run.status)}</Badge>
                      </td>
                      <td>{String(run.random_seed ?? "—")}</td>
                      <td className="rp-mono">{JSON.stringify(run.parameters)}</td>
                      <td className="rp-mono">{JSON.stringify(run.metrics)}</td>
                      <td>{formatDate(String(run.created_at))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="rp-notice">
              Notebook execution is disabled unless the deployment configures an isolated
              container runtime. Arbitrary code is never run in the Django process.
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}