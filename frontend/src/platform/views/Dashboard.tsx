import { useEffect, useState } from "react";
import { api, formatDate, formatDateTime } from "../api";
import { useWorkspace } from "../context";
import type { Dashboard } from "../types";
import { Badge, ErrorBox, Loading, Panel, Stat, statusTone } from "../ui";

export default function Dashboard() {
  const { projects, navigate } = useWorkspace();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = () => {
    setError(null);
    api<Dashboard>("/api/v1/dashboard/")
      .then(setData)
      .catch(setError);
  };

  useEffect(load, []);

  if (error) return <ErrorBox error={error} onRetry={load} />;
  if (!data) return <Loading label="Loading research overview…" />;

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Research workspace</span>
          <h1>Overview</h1>
          <p>Everything connected to the projects you can access.</p>
        </div>
        <div className="rp-actions">
          <button
            type="button"
            className="rp-button rp-button-primary"
            onClick={() => navigate("projects")}
          >
            New research project
          </button>
        </div>
      </header>

      <div className="rp-stat-grid">
        <Stat label="Active projects" value={data.projects.active} hint={`${data.projects.owned} owned`} />
        <Stat label="Archived" value={data.projects.archived} />
        <Stat label="Saved searches" value={data.saved_searches} />
        <Stat label="Unread alerts" value={data.unread_notifications} />
      </div>

      {projects.length === 0 && (
        <Panel title="Start with a research project">
          <p className="rp-muted">
            A project is the shared context for papers, notes, reviews, datasets, experiments,
            manuscripts and evidence. Create one to begin.
          </p>
          <button
            type="button"
            className="rp-button rp-button-primary"
            onClick={() => navigate("projects")}
          >
            Create your first project
          </button>
        </Panel>
      )}

      <div className="rp-two-col">
        <Panel title="Recently imported documents">
          {data.recent_documents.length === 0 ? (
            <p className="rp-muted">No documents yet. Import papers in the library.</p>
          ) : (
            <ul className="rp-list">
              {data.recent_documents.map((document) => (
                <li key={document.id}>
                  <div>
                    <strong>{document.title}</strong>
                    <small>
                      <Badge tone={statusTone(document.status)}>{document.status}</Badge>
                    </small>
                  </div>
                  <button
                    type="button"
                    className="rp-text-link"
                    onClick={() => navigate(`projects/${document.project_id}/literature`)}
                  >
                    Open project
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Recent manuscripts">
          {data.recent_manuscripts.length === 0 ? (
            <p className="rp-muted">No manuscripts yet.</p>
          ) : (
            <ul className="rp-list">
              {data.recent_manuscripts.map((manuscript) => (
                <li key={manuscript.id}>
                  <div>
                    <strong>{manuscript.title}</strong>
                    <small>
                      {manuscript.status} · {formatDate(manuscript.updated_at)}
                    </small>
                  </div>
                  <button
                    type="button"
                    className="rp-text-link"
                    onClick={() => navigate(`projects/${manuscript.project_id}/manuscripts`)}
                  >
                    Writing studio
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Recent research runs">
          {data.recent_research_runs.length === 0 ? (
            <p className="rp-muted">No AI research runs yet.</p>
          ) : (
            <ul className="rp-list">
              {data.recent_research_runs.map((run) => (
                <li key={run.id}>
                  <div>
                    <strong>{run.query}</strong>
                    <small>
                      <Badge tone={statusTone(run.status)}>{run.status}</Badge>
                    </small>
                  </div>
                  <button
                    type="button"
                    className="rp-text-link"
                    onClick={() => navigate(`projects/${run.project_id}/assistant`)}
                  >
                    Open run
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Upcoming tasks">
          {data.upcoming_tasks.length === 0 ? (
            <p className="rp-muted">No open tasks.</p>
          ) : (
            <ul className="rp-list">
              {data.upcoming_tasks.map((task) => (
                <li key={task.id}>
                  <div>
                    <strong>{task.title}</strong>
                    <small>
                      {task.status} · due {formatDate(task.due_date)}
                    </small>
                  </div>
                  <button
                    type="button"
                    className="rp-text-link"
                    onClick={() => navigate(`projects/${task.project_id}/tasks`)}
                  >
                    Open tasks
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {data.active_jobs.length > 0 && (
        <Panel title="Background jobs" subtitle="Long-running work is tracked by a job identifier.">
          <ul className="rp-list">
            {data.active_jobs.map((job) => (
              <li key={job.id}>
                <div>
                  <strong>{job.type.replaceAll("_", " ")}</strong>
                  <small>
                    {job.status} · {job.progress}%
                  </small>
                  <div className="rp-progress">
                    <span style={{ width: `${job.progress}%` }} />
                  </div>
                </div>
                <span className="rp-mono">{job.id.slice(0, 8)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <Panel title="Latest activity" subtitle={`Contract ${formatDateTime(new Date().toISOString())}`}>
        <p className="rp-muted">
          Open a project to filter its activity timeline, or use the command palette to jump
          directly to a tool.
        </p>
      </Panel>
    </div>
  );
}