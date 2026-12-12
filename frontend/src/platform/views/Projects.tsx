import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, del, formatDate, patch, post } from "../api";
import { useWorkspace } from "../context";
import type { Page, Project, ProjectDashboard } from "../types";
import { Badge, EmptyState, ErrorBox, Field, Loading, Panel, statusTone } from "../ui";

const TABS = [
  ["overview", "Overview"],
  ["questions", "Research questions"],
  ["literature", "Literature"],
  ["notes", "Notes"],
  ["assistant", "AI assistant"],
  ["reviews", "Literature reviews"],
  ["methodology", "Methodology"],
  ["datasets", "Datasets"],
  ["experiments", "Experiments"],
  ["manuscripts", "Manuscripts"],
  ["tasks", "Tasks"],
  ["activity", "Activity"],
  ["settings", "Settings"],
] as const;

const STATUSES = [
  "planning",
  "literature_review",
  "methodology",
  "data_collection",
  "analysis",
  "writing",
  "revision",
  "completed",
];

interface ProjectFormState {
  title: string;
  description: string;
  research_domain: string;
  objectives: string;
  keywords: string;
}

const EMPTY_FORM: ProjectFormState = {
  title: "",
  description: "",
  research_domain: "",
  objectives: "",
  keywords: "",
};

export default function Projects({ route }: { route: { projectId: string; tab: string } }) {
  const { activeProject, projects, refreshProjects, setActiveProject, navigate } = useWorkspace();
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState<ProjectFormState>(EMPTY_FORM);
  const [error, setError] = useState<unknown>(null);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      const project = await post<Project>("/api/v1/projects/", {
        ...form,
        keywords: form.keywords
          .split(",")
          .map((keyword) => keyword.trim())
          .filter(Boolean),
      });
      setCreating(false);
      setForm(EMPTY_FORM);
      await refreshProjects();
      setActiveProject(project.id);
      navigate(`projects/${project.id}/overview`);
    } catch (caught) {
      setError(caught);
    }
  };

  if (route.projectId) {
    const project =
      projects.find((item) => item.id === route.projectId) ||
      (activeProject?.id === route.projectId ? activeProject : null);
    if (!project) return <Loading label="Opening project…" />;
    return <ProjectDetail project={project} tab={route.tab} />;
  }

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Workspace</span>
          <h1>Research projects</h1>
          <p>Every paper, review, dataset, experiment and manuscript belongs to a project.</p>
        </div>
        <button
          type="button"
          className="rp-button rp-button-primary"
          onClick={() => setCreating((open) => !open)}
        >
          {creating ? "Cancel" : "New project"}
        </button>
      </header>

      {creating && (
        <Panel title="Create a research project">
          <form className="rp-form rp-form-grid" onSubmit={create}>
            <Field label="Title">
              <input
                required
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
                placeholder="Evaluating hybrid retrieval for multi-hop QA"
              />
            </Field>
            <Field label="Research domain">
              <input
                value={form.research_domain}
                onChange={(event) => setForm({ ...form, research_domain: event.target.value })}
                placeholder="Computer science"
              />
            </Field>
            <Field label="Description">
              <textarea
                rows={3}
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
                placeholder="What is this project investigating?"
              />
            </Field>
            <Field label="Objectives">
              <textarea
                rows={3}
                value={form.objectives}
                onChange={(event) => setForm({ ...form, objectives: event.target.value })}
              />
            </Field>
            <Field label="Keywords" hint="Comma separated.">
              <input
                value={form.keywords}
                onChange={(event) => setForm({ ...form, keywords: event.target.value })}
                placeholder="retrieval, RAG, evaluation"
              />
            </Field>
            {error !== null && <ErrorBox error={error} />}
            <div className="rp-actions">
              <button type="submit" className="rp-button rp-button-primary">
                Create project
              </button>
            </div>
          </form>
        </Panel>
      )}

      {projects.length === 0 ? (
        <EmptyState title="No projects yet">
          Create a project to connect discovery, the library, evidence, reviews, data and writing.
        </EmptyState>
      ) : (
        <div className="rp-card-grid">
          {projects.map((project) => (
            <button
              key={project.id}
              type="button"
              className="rp-project-card"
              onClick={() => {
                setActiveProject(project.id);
                navigate(`projects/${project.id}/overview`);
              }}
            >
              <div className="rp-project-card-top">
                <Badge tone={statusTone(project.status)}>{project.status.replaceAll("_", " ")}</Badge>
                <span className="rp-muted">{project.role}</span>
              </div>
              <strong>{project.title}</strong>
              <p>{project.description || "No description yet."}</p>
              <small>
                {project.member_count + 1} collaborator(s) · updated {formatDate(project.updated_at)}
              </small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function ProjectDetail({ project, tab }: { project: Project; tab: string }) {
  const { navigate, setActiveProject, refreshProjects } = useWorkspace();
  const [local, setLocal] = useState(project);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => setLocal(project), [project]);

  useEffect(() => {
    setActiveProject(project.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id]);

  const saveProject = async (changes: Record<string, unknown>) => {
    try {
      const updated = await patch<Project>(`/api/v1/projects/${project.id}/`, changes);
      setLocal(updated);
      await refreshProjects();
    } catch (caught) {
      setError(caught);
    }
  };

  const tabContent = (() => {
    switch (tab) {
      case "overview":
        return <ProjectOverview project={project} />;
      case "questions":
        return <Questions project={project} />;
      case "literature":
        return <Literature project={project} />;
      case "notes":
        return <Notes project={project} />;
      case "assistant":
        return <AssistantTab project={project} />;
      case "reviews":
        return <ReviewsTab project={project} />;
      case "methodology":
        return <Methodology project={local} onSave={saveProject} />;
      case "datasets":
        return <DatasetsTab project={project} />;
      case "experiments":
        return <ExperimentsTab project={project} />;
      case "manuscripts":
        return <ManuscriptsTab project={project} />;
      case "tasks":
        return <Tasks project={project} />;
      case "activity":
        return <Activity project={project} />;
      case "settings":
        return (
          <ProjectSettings
            project={local}
            onSave={saveProject}
            onArchived={async () => {
              await refreshProjects();
              navigate("projects");
            }}
          />
        );
      default:
        return <ProjectOverview project={project} />;
    }
  })();

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">{local.research_domain || "Research project"}</span>
          <h1>{local.title}</h1>
          <p>{local.description || "No description yet."}</p>
        </div>
        <div className="rp-actions">
          <Badge tone={statusTone(local.status)}>{local.status.replaceAll("_", " ")}</Badge>
          <button type="button" className="rp-button" onClick={() => navigate("projects")}>
            All projects
          </button>
        </div>
      </header>

      <div className="rp-tabs rp-tabs-scroll" role="tablist">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`rp-tab ${tab === id ? "is-active" : ""}`}
            onClick={() => navigate(`projects/${project.id}/${id}`)}
          >
            {label}
          </button>
        ))}
      </div>

      {error !== null && <ErrorBox error={error} />}
      {tabContent}
    </div>
  );
}

function ProjectOverview({ project }: { project: Project }) {
  const [data, setData] = useState<ProjectDashboard | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api<ProjectDashboard>(`/api/v1/projects/${project.id}/dashboard/`)
      .then(setData)
      .catch(setError);
  }, [project.id]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading label="Loading project overview…" />;
  return (
    <div className="rp-stack">
      <div className="rp-stat-grid">
        {Object.entries(data.counts).map(([key, value]) => (
          <div className="rp-stat" key={key}>
            <span className="rp-stat-label">{key.replaceAll("_", " ")}</span>
            <span className="rp-stat-value">{value}</span>
          </div>
        ))}
      </div>
      <div className="rp-two-col">
        <Panel title="Upcoming milestones">
          {data.upcoming_milestones.length === 0 ? (
            <p className="rp-muted">No upcoming milestones.</p>
          ) : (
            <ul className="rp-list">
              {data.upcoming_milestones.map((milestone) => (
                <li key={milestone.id}>
                  <div>
                    <strong>{milestone.title}</strong>
                    <small>due {formatDate(milestone.due_date)}</small>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Recent activity">
          {data.recent_activity.length === 0 ? (
            <p className="rp-muted">No activity yet.</p>
          ) : (
            <ul className="rp-list">
              {data.recent_activity.map((activity) => (
                <li key={activity.id}>
                  <div>
                    <strong>{activity.action.replaceAll(".", " · ")}</strong>
                    <small>
                      {activity.actor_email || "System"} · {formatDate(activity.created_at)}
                    </small>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
      <Panel title="Storage" subtitle="Private documents are stored outside public URLs.">
        <p className="rp-muted">
          {(data.storage_bytes / 1024 / 1024).toFixed(2)} MB across {data.counts.documents} document(s).
        </p>
      </Panel>
    </div>
  );
}

type Row = Record<string, any>;

function useList<T>(path: string | null) {
  const [items, setItems] = useState<T[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const load = () => {
    if (!path) return;
    setLoading(true);
    setError(null);
    const url = path.includes("page_size")
      ? path
      : `${path}${path.includes("?") ? "&" : "?"}page_size=100`;
    api<Page<T>>(url)
      .then((page) => setItems(page.results))
      .catch(setError)
      .finally(() => setLoading(false));
  };
  useEffect(load, [path]);
  return { items, setItems, error, loading, reload: load };
}

function Questions({ project }: { project: Project }) {
  const { items, error, reload } = useList<Row>(`/api/v1/projects/${project.id}/questions/`);
  const [question, setQuestion] = useState("");
  const create = async (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim()) return;
    await post(`/api/v1/projects/${project.id}/questions/`, { question });
    setQuestion("");
    reload();
  };
  return (
    <Panel title="Research questions" subtitle="Primary questions, sub-questions and hypotheses.">
      {error !== null && <ErrorBox error={error} />}
      <form className="rp-inline-form" onSubmit={create}>
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="What is the effect of hybrid retrieval on multi-hop accuracy?"
        />
        <button type="submit" className="rp-button rp-button-primary">
          Add question
        </button>
      </form>
      <ul className="rp-list">
        {items.map((item) => (
          <li key={item.id}>
            <div>
              <strong>{item.question}</strong>
              <small>
                <Badge>{item.status}</Badge> {item.question_type}
              </small>
              {item.hypothesis && <p className="rp-muted">{item.hypothesis}</p>}
            </div>
            <select
              value={item.status}
              onChange={async (event) => {
                await patch(`/api/v1/projects/${project.id}/questions/${item.id}/`, {
                  status: event.target.value,
                });
                reload();
              }}
            >
              {["open", "active", "answered", "abandoned"].map((status) => (
                <option key={status}>{status}</option>
              ))}
            </select>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Notes({ project }: { project: Project }) {
  const { items, error, reload } = useList<Row>(`/api/v1/projects/${project.id}/notes/`);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const create = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    await post(`/api/v1/projects/${project.id}/notes/`, { title, content });
    setTitle("");
    setContent("");
    reload();
  };
  return (
    <Panel title="Research notes">
      {error !== null && <ErrorBox error={error} />}
      <form className="rp-form" onSubmit={create}>
        <Field label="Note title">
          <input value={title} onChange={(event) => setTitle(event.target.value)} required />
        </Field>
        <Field label="Note">
          <textarea rows={4} value={content} onChange={(event) => setContent(event.target.value)} />
        </Field>
        <button type="submit" className="rp-button rp-button-primary">
          Save note
        </button>
      </form>
      <div className="rp-note-grid">
        {items.map((note) => (
          <article key={note.id} className="rp-note">
            <strong>{note.title}</strong>
            <p>{note.content || "No content."}</p>
            <small>{formatDate(note.updated_at)}</small>
          </article>
        ))}
      </div>
    </Panel>
  );
}

function Tasks({ project }: { project: Project }) {
  const { items, error, reload } = useList<Row>(`/api/v1/projects/${project.id}/tasks/`);
  const [title, setTitle] = useState("");
  const create = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    await post(`/api/v1/projects/${project.id}/tasks/`, { title });
    setTitle("");
    reload();
  };
  const nextStatus: Record<string, string> = {
    todo: "in_progress",
    in_progress: "review",
    review: "done",
    done: "todo",
  };
  return (
    <Panel title="Tasks" subtitle="Kanban, list and calendar views use the same task records.">
      {error !== null && <ErrorBox error={error} />}
      <form className="rp-inline-form" onSubmit={create}>
        <input
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Add a task"
        />
        <button type="submit" className="rp-button rp-button-primary">
          Add task
        </button>
      </form>
      <div className="rp-board">
        {["todo", "in_progress", "review", "done"].map((status) => (
          <div key={status} className="rp-board-column">
            <h3>{status.replaceAll("_", " ")}</h3>
            {items
              .filter((item) => item.status === status)
              .map((task) => (
                <button
                  type="button"
                  key={task.id}
                  className="rp-task-card"
                  onClick={async () => {
                    await patch(`/api/v1/projects/${project.id}/tasks/${task.id}/`, {
                      status: nextStatus[task.status] || "todo",
                    });
                    reload();
                  }}
                >
                  <strong>{task.title}</strong>
                  <small>
                    <Badge tone={statusTone(task.priority)}>{task.priority}</Badge>
                    {task.due_date ? ` · ${formatDate(task.due_date)}` : ""}
                  </small>
                </button>
              ))}
          </div>
        ))}
      </div>
    </Panel>
  );
}

function Activity({ project }: { project: Project }) {
  const { items, error } = useList<Row>(`/api/v1/projects/${project.id}/activity/`);
  if (error) return <ErrorBox error={error} />;
  return (
    <Panel title="Project timeline" subtitle="Append-only record of significant project events.">
      <ul className="rp-timeline">
        {items.map((activity) => (
          <li key={activity.id}>
            <span className="rp-timeline-dot" />
            <div>
              <strong>{activity.action.replaceAll(".", " · ")}</strong>
              <small>
                {activity.actor_email || "System"} · {formatDate(activity.created_at)}
              </small>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Literature({ project }: { project: Project }) {
  const { items, error } = useList<Row>(
    `/api/v1/library/documents/?project_id=${project.id}`,
  );
  const { navigate } = useWorkspace();
  return (
    <Panel
      title="Project literature"
      actions={
        <button type="button" className="rp-button" onClick={() => navigate("library")}>
          Open library
        </button>
      }
    >
      {error !== null && <ErrorBox error={error} />}
      {items.length === 0 ? (
        <EmptyState title="No documents in this project">
          Upload PDFs or import DOIs, BibTeX, RIS and CSL JSON in the Library.
        </EmptyState>
      ) : (
        <ul className="rp-list">
          {items.map((document) => (
            <li key={document.id}>
              <div>
                <strong>{document.original_filename}</strong>
                <small>
                  <Badge tone={statusTone(document.processing_status)}>
                    {document.processing_status}
                  </Badge>{" "}
                  {document.page_count || 0} pages · {document.passage_count} passages
                </small>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function AssistantTab({ project }: { project: Project }) {
  const { navigate } = useWorkspace();
  return (
    <Panel title="AI research assistant">
      <p className="rp-muted">
        Research runs answer only from this project&apos;s indexed passages, attach page-level
        evidence to claims, and label unsupported statements.
      </p>
      <button
        type="button"
        className="rp-button rp-button-primary"
        onClick={() => navigate("assistant")}
      >
        Open research runs for “{project.title}”
      </button>
    </Panel>
  );
}

function ReviewsTab({ project }: { project: Project }) {
  const { navigate } = useWorkspace();
  const { items, error } = useList<Row>(`/api/v1/reviews/?project_id=${project.id}`);
  return (
    <Panel
      title="Systematic literature reviews"
      actions={
        <button type="button" className="rp-button" onClick={() => navigate("reviews")}>
          Review studio
        </button>
      }
    >
      {error !== null && <ErrorBox error={error} />}
      {items.length === 0 ? (
        <p className="rp-muted">No reviews yet.</p>
      ) : (
        <ul className="rp-list">
          {items.map((review) => (
            <li key={review.id}>
              <div>
                <strong>{review.title}</strong>
                <small>
                  <Badge tone={statusTone(review.status)}>{review.status}</Badge>{" "}
                  {review.study_count} studies
                </small>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function Methodology({ project, onSave }: { project: Project; onSave: (changes: Record<string, unknown>) => void }) {
  const [methodology, setMethodology] = useState(project.methodology || "");
  const [objectives, setObjectives] = useState(project.objectives || "");
  return (
    <Panel title="Methodology and objectives">
      <form
        className="rp-form"
        onSubmit={(event) => {
          event.preventDefault();
          onSave({ methodology, objectives });
        }}
      >
        <Field label="Research objectives">
          <textarea rows={5} value={objectives} onChange={(event) => setObjectives(event.target.value)} />
        </Field>
        <Field label="Methodology">
          <textarea rows={10} value={methodology} onChange={(event) => setMethodology(event.target.value)} />
        </Field>
        <button type="submit" className="rp-button rp-button-primary">
          Save methodology
        </button>
      </form>
    </Panel>
  );
}

function DatasetsTab({ project }: { project: Project }) {
  const { navigate } = useWorkspace();
  const { items, error } = useList<Row>(`/api/v1/datasets/?project_id=${project.id}`);
  return (
    <Panel
      title="Project datasets"
      actions={
        <button type="button" className="rp-button" onClick={() => navigate("labs")}>
          Data Lab
        </button>
      }
    >
      {error !== null && <ErrorBox error={error} />}
      {items.length === 0 ? (
        <p className="rp-muted">No datasets uploaded yet.</p>
      ) : (
        <ul className="rp-list">
          {items.map((dataset) => (
            <li key={dataset.id}>
              <div>
                <strong>{dataset.name}</strong>
                <small>{dataset.versions?.length || 0} version(s)</small>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ExperimentsTab({ project }: { project: Project }) {
  const { navigate } = useWorkspace();
  const { items, error } = useList<Row>(`/api/v1/experiments/?project_id=${project.id}`);
  return (
    <Panel
      title="Experiments"
      actions={
        <button type="button" className="rp-button" onClick={() => navigate("labs")}>
          Experiment Lab
        </button>
      }
    >
      {error !== null && <ErrorBox error={error} />}
      {items.length === 0 ? (
        <p className="rp-muted">No experiments yet.</p>
      ) : (
        <ul className="rp-list">
          {items.map((experiment) => (
            <li key={experiment.id}>
              <div>
                <strong>{experiment.name}</strong>
                <small>
                  <Badge tone={statusTone(experiment.status)}>{experiment.status}</Badge>{" "}
                  {experiment.runs?.length || 0} run(s)
                </small>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ManuscriptsTab({ project }: { project: Project }) {
  const { navigate } = useWorkspace();
  const { items, error } = useList<Row>(`/api/v1/manuscripts/?project_id=${project.id}`);
  return (
    <Panel
      title="Manuscripts"
      actions={
        <button type="button" className="rp-button" onClick={() => navigate("writing")}>
          Writing studio
        </button>
      }
    >
      {error !== null && <ErrorBox error={error} />}
      {items.length === 0 ? (
        <p className="rp-muted">No manuscripts yet.</p>
      ) : (
        <ul className="rp-list">
          {items.map((manuscript) => (
            <li key={manuscript.id}>
              <div>
                <strong>{manuscript.title}</strong>
                <small>
                  <Badge tone={statusTone(manuscript.status)}>{manuscript.status}</Badge> ·{" "}
                  {manuscript.claim_count} claims
                </small>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ProjectSettings({
  project,
  onSave,
  onArchived,
}: {
  project: Project;
  onSave: (changes: Record<string, unknown>) => void;
  onArchived: () => Promise<void>;
}) {
  const { navigate } = useWorkspace();
  const [title, setTitle] = useState(project.title);
  const [description, setDescription] = useState(project.description);
  const [status, setStatus] = useState(project.status);
  const [visibility, setVisibility] = useState(project.visibility);
  const [members, setMembers] = useState<Row[]>([]);
  const [email, setEmail] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("viewer");
  const [error, setError] = useState<unknown>(null);
  const [memberNotice, setMemberNotice] = useState("");

  const loadMembers = () => {
    api<Page<Row>>(`/api/v1/projects/${project.id}/members/`)
      .then((page) => setMembers(page.results))
      .catch(setError);
  };
  useEffect(loadMembers, [project.id]);

  return (
    <div className="rp-stack">
      <Panel title="Project settings">
        <form
          className="rp-form rp-form-grid"
          onSubmit={(event) => {
            event.preventDefault();
            onSave({ title, description, status, visibility });
          }}
        >
          <Field label="Title">
            <input value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
          <Field label="Description">
            <textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} />
          </Field>
          <Field label="Status">
            <select value={status} onChange={(event) => setStatus(event.target.value)}>
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {value.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Visibility">
            <select value={visibility} onChange={(event) => setVisibility(event.target.value)}>
              <option value="private">Private</option>
              <option value="team">Organisation</option>
              <option value="public">Public read-only</option>
            </select>
          </Field>
          <button type="submit" className="rp-button rp-button-primary">
            Save settings
          </button>
        </form>
      </Panel>

      <Panel title="Collaborators">
        {error !== null && <ErrorBox error={error} />}
        <form
          className="rp-inline-form"
          onSubmit={async (event) => {
            event.preventDefault();
            try {
              await post(`/api/v1/projects/${project.id}/members/`, {
                email,
                role: "viewer",
              });
              setEmail("");
              loadMembers();
            } catch (caught) {
              setError(caught);
            }
          }}
        >
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="Existing account email"
          />
          <button type="submit" className="rp-button">
            Add member
          </button>
        </form>
        <form
          className="rp-inline-form"
          onSubmit={async (event) => {
            event.preventDefault();
            try {
              await post(`/api/v1/projects/${project.id}/invitations/`, {
                email: inviteEmail,
                role: inviteRole,
              });
              setInviteEmail("");
              setMemberNotice(
                "Invitation sent. The link expires in seven days and only works for that email address.",
              );
            } catch (caught) {
              setError(caught);
            }
          }}
        >
          <input
            type="email"
            value={inviteEmail}
            onChange={(event) => setInviteEmail(event.target.value)}
            placeholder="Invite by email (may not have an account yet)"
            required
          />
          <select value={inviteRole} onChange={(event) => setInviteRole(event.target.value)}>
            {["viewer", "reviewer", "editor"].map((role) => (
              <option key={role}>{role}</option>
            ))}
          </select>
          <button type="submit" className="rp-button">
            Send invitation
          </button>
        </form>
        {memberNotice && <div className="rp-notice">{memberNotice}</div>}
        <ul className="rp-list">
          {members.map((member) => (
            <li key={member.id}>
              <div>
                <strong>{member.user_email}</strong>
                <small>{member.role}</small>
              </div>
              {member.role !== "owner" && (
                <select
                  value={member.role}
                  onChange={async (event) => {
                    await patch(`/api/v1/projects/${project.id}/members/${member.user}/`, {
                      role: event.target.value,
                    });
                    loadMembers();
                  }}
                >
                  {["editor", "reviewer", "viewer"].map((role) => (
                    <option key={role}>{role}</option>
                  ))}
                </select>
              )}
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="Lifecycle">
        <div className="rp-actions">
          <button
            type="button"
            className="rp-button"
            onClick={async () => {
              await post(`/api/v1/projects/${project.id}/archive/`, {});
              await onArchived();
            }}
          >
            Archive project
          </button>
          <button
            type="button"
            className="rp-button"
            onClick={async () => {
              await post(`/api/v1/projects/${project.id}/duplicate/`, {});
              await onArchived();
            }}
          >
            Duplicate project
          </button>
          <button
            type="button"
            className="rp-button rp-button-danger"
            onClick={async () => {
              if (!window.confirm("Delete this project and its private research data?")) return;
              await del(`/api/v1/projects/${project.id}/`);
              await onArchived();
            }}
          >
            Delete project
          </button>
          <button type="button" className="rp-text-link" onClick={() => navigate("projects")}>
            Back to project list
          </button>
        </div>
      </Panel>
    </div>
  );
}