import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactElement } from "react";
import ThemeToggle from "../components/ThemeToggle";
import { api, clearToken, getToken, post } from "./api";
import AuthPanel from "./AuthPanel";
import { WorkspaceContext } from "./context";
import type { WorkspaceContextValue } from "./context";
import type { NotificationRecord, Page, Project, User } from "./types";
import Dashboard from "./views/Dashboard";
import Projects from "./views/Projects";
import Discovery from "./views/Discovery";
import Library from "./views/Library";
import Assistant from "./views/Assistant";
import Reviews from "./views/Reviews";
import Knowledge from "./views/Knowledge";
import Labs from "./views/Labs";
import Writing from "./views/Writing";
import Publication from "./views/Publication";
import Academy from "./views/Academy";
import Notifications from "./views/Notifications";
import Settings from "./views/Settings";
import "./workspace.css";

const PROJECT_STORAGE_KEY = "recommendica.active_project";

interface Route {
  view: string;
  projectId: string;
  tab: string;
  id: string;
  query: URLSearchParams;
}

function parseRoute(hash: string): Route {
  const raw = hash.replace(/^#workspace\/?/, "");
  const [path, search = ""] = raw.split("?");
  const segments = path.split("/").filter(Boolean);
  const view = segments[0] || "dashboard";
  let projectId = "";
  let tab = "";
  let id = "";
  if (view === "projects") {
    projectId = segments[1] || "";
    tab = segments[2] || "overview";
    id = segments[3] || "";
  }
  return { view, projectId, tab, id, query: new URLSearchParams(search) };
}

const NAV: Array<{
  group: string;
  items: Array<{ id: string; label: string; icon: string }>;
}> = [
  {
    group: "Workspace",
    items: [
      { id: "dashboard", label: "Overview", icon: "◫" },
      { id: "projects", label: "Research projects", icon: "▣" },
      { id: "notifications", label: "Notifications", icon: "◔" },
    ],
  },
  {
    group: "Discovery",
    items: [
      { id: "discovery", label: "Academic search", icon: "⌕" },
      { id: "knowledge", label: "Knowledge graph", icon: "◇" },
      { id: "library", label: "Research library", icon: "▤" },
    ],
  },
  {
    group: "Intelligence",
    items: [
      { id: "assistant", label: "AI research runs", icon: "✦" },
      { id: "reviews", label: "Literature reviews", icon: "☰" },
    ],
  },
  {
    group: "Operations",
    items: [
      { id: "labs", label: "Data & experiments", icon: "▥" },
      { id: "writing", label: "Writing studio", icon: "✎" },
      { id: "publication", label: "Publications", icon: "◈" },
    ],
  },
  {
    group: "Learning",
    items: [
      { id: "academy", label: "Research Academy", icon: "◉" },
      { id: "settings", label: "Settings", icon: "⚙" },
    ],
  },
];

const VIEW_COMPONENTS: Record<string, (props: { route: Route }) => ReactElement> = {
  dashboard: Dashboard,
  projects: Projects,
  discovery: Discovery,
  library: Library,
  assistant: Assistant,
  reviews: Reviews,
  knowledge: Knowledge,
  labs: Labs,
  writing: Writing,
  publication: Publication,
  academy: Academy,
  notifications: Notifications,
  settings: Settings,
};

export default function Workspace() {
  const [hash, setHash] = useState(() => window.location.hash || "#workspace");
  const [user, setUser] = useState<User | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectId] = useState(
    () => window.localStorage.getItem(PROJECT_STORAGE_KEY) || "",
  );
  const [loading, setLoading] = useState(Boolean(getToken()));
  const [fatal, setFatal] = useState("");
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [inviteNotice, setInviteNotice] = useState("");
  const invitationHandled = useRef(false);
  const paletteInput = useRef<HTMLInputElement | null>(null);

  const route = useMemo(() => parseRoute(hash), [hash]);

  const navigate = (path: string) => {
    const next = `#workspace/${path}`;
    if (window.location.hash !== next) window.location.hash = next;
    else setHash(next);
    setSidebarOpen(false);
    setPaletteOpen(false);
  };

  const loadSession = async () => {
    if (!getToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [me, projectPage, notifications] = await Promise.all([
        api<User>("/api/v1/auth/me/"),
        api<Page<Project>>("/api/v1/projects/?archived=0&page_size=200"),
        api<Page<NotificationRecord>>("/api/v1/notifications/?unread=1"),
      ]);
      setUser(me);
      setProjects(projectPage.results);
      setUnread(notifications.count);
      const stored = window.localStorage.getItem(PROJECT_STORAGE_KEY) || "";
      const chosen =
        projectPage.results.find((project) => project.id === stored) ||
        projectPage.results.find((project) => project.id === activeProjectId) ||
        projectPage.results[0] ||
        null;
      if (chosen && chosen.id !== activeProjectId) {
        setActiveProjectId(chosen.id);
        window.localStorage.setItem(PROJECT_STORAGE_KEY, chosen.id);
      }
      setFatal("");
    } catch (error) {
      setUser(null);
      setFatal(error instanceof Error ? error.message : String(error));
    } finally {
      setLoading(false);
    }
  };

  const refreshProjects = async () => {
    const page = await api<Page<Project>>("/api/v1/projects/?archived=0&page_size=200");
    setProjects(page.results);
    if (!page.results.some((project) => project.id === activeProjectId)) {
      const next = page.results[0]?.id || "";
      setActiveProjectId(next);
      if (next) window.localStorage.setItem(PROJECT_STORAGE_KEY, next);
    }
  };

  const setActiveProject = (projectId: string) => {
    setActiveProjectId(projectId);
    window.localStorage.setItem(PROJECT_STORAGE_KEY, projectId);
  };

  const logout = async () => {
    try {
      await api("/api/v1/auth/logout/", { method: "POST" });
    } catch {
      // The local token is cleared regardless.
    }
    clearToken();
    setUser(null);
    setProjects([]);
  };

  useEffect(() => {
    if (!user || invitationHandled.current) return;
    const hash = window.location.hash;
    if (!hash.includes("invitation")) return;
    invitationHandled.current = true;
    const queryIndex = hash.indexOf("?");
    const token = new URLSearchParams(
      queryIndex >= 0 ? hash.slice(queryIndex + 1) : "",
    ).get("token");
    if (!token) return;
    void (async () => {
      try {
        const result = await post<{ project_id: string; title: string; role: string }>(
          `/api/v1/invitations/${token}/accept/`,
          {},
        );
        setInviteNotice(
          `Joined “${result.title}” as ${result.role}. The project is now in your workspace.`,
        );
        setActiveProject(result.project_id);
        await refreshProjects();
        navigate(`projects/${result.project_id}/overview`);
        window.history.replaceState(null, "", `#workspace/projects/${result.project_id}/overview`);
        setHash(window.location.hash);
      } catch (caught) {
        setInviteNotice(
          `Could not accept the invitation: ${
            caught instanceof Error ? caught.message : String(caught)
          }`,
        );
        window.history.replaceState(null, "", "#workspace");
        setHash("#workspace");
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  useEffect(() => {
    const sync = () => setHash(window.location.hash || "#workspace");
    window.addEventListener("hashchange", sync);
    const unauthorized = () => {
      clearToken();
      setUser(null);
      setFatal("Your session expired. Please log in again.");
    };
    window.addEventListener("recommendica:unauthorized", unauthorized);
    return () => {
      window.removeEventListener("hashchange", sync);
      window.removeEventListener("recommendica:unauthorized", unauthorized);
    };
  }, []);

  useEffect(() => {
    void loadSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen(true);
        setTimeout(() => paletteInput.current?.focus(), 20);
      }
      if (event.key === "Escape") setPaletteOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const activeProject =
    projects.find((project) => project.id === (route.projectId || activeProjectId)) || null;

  const context: WorkspaceContextValue | null = user
    ? {
        user,
        projects,
        activeProject,
        setActiveProject,
        navigate,
        refreshProjects,
        logout,
      }
    : null;

  if (loading && !user) {
    return (
      <div className="rp-auth-shell rp-auth-loading">
        <span className="rp-spinner" aria-hidden="true" />
        <p>Opening your research workspace…</p>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        {fatal && (
          <div className="rp-auth-fatal" role="alert">
            {fatal}
          </div>
        )}
        <AuthPanel onAuthenticated={() => void loadSession()} />
      </>
    );
  }

  if (!context) return null;

  const View = VIEW_COMPONENTS[route.view] || Dashboard;
  const paletteItems = [
    ...NAV.flatMap((group) =>
      group.items.map((item) => ({
        label: item.label,
        group: group.group,
        action: () => navigate(item.id),
      })),
    ),
    ...projects.map((project) => ({
      label: project.title,
      group: "Projects",
      action: () => {
        setActiveProject(project.id);
        navigate(`projects/${project.id}/overview`);
      },
    })),
  ].filter((item) => item.label.toLowerCase().includes(paletteQuery.toLowerCase()));

  return (
    <WorkspaceContext.Provider value={context}>
      <div className={`rp-shell ${sidebarOpen ? "rp-sidebar-open" : ""}`}>
        <aside className="rp-sidebar" aria-label="Workspace navigation">
          <a href="#workspace" className="rp-brand rp-brand-small" onClick={() => navigate("dashboard")}>
            <span className="rp-brand-mark">R</span>
            <span>Recommendica</span>
          </a>

          <label className="rp-project-select">
            <span>Active research project</span>
            <select
              value={activeProjectId}
              onChange={(event) => {
                setActiveProject(event.target.value);
                navigate(`projects/${event.target.value}/overview`);
              }}
            >
              {projects.length === 0 && <option value="">No projects yet</option>}
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.title}
                </option>
              ))}
            </select>
          </label>

          <nav className="rp-nav">
            {NAV.map((group) => (
              <div key={group.group} className="rp-nav-group">
                <span className="rp-nav-label">{group.group}</span>
                {group.items.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`rp-nav-item ${route.view === item.id ? "is-active" : ""}`}
                    onClick={() => navigate(item.id)}
                  >
                    <span className="rp-nav-icon" aria-hidden="true">
                      {item.icon}
                    </span>
                    <span>{item.label}</span>
                    {item.id === "notifications" && unread > 0 && (
                      <span className="rp-nav-count">{unread}</span>
                    )}
                  </button>
                ))}
              </div>
            ))}
          </nav>

          <div className="rp-sidebar-footer">
            <a className="rp-nav-item" href="#search">
              <span className="rp-nav-icon" aria-hidden="true">⌕</span>
              <span>Legacy paper search</span>
            </a>
            <a className="rp-nav-item" href="#write">
              <span className="rp-nav-icon" aria-hidden="true">✎</span>
              <span>Classic Write editor</span>
            </a>
          </div>
        </aside>

        <div className="rp-main">
          <header className="rp-topbar">
            <button
              type="button"
              className="rp-icon-button rp-menu-button"
              onClick={() => setSidebarOpen((open) => !open)}
              aria-label="Toggle navigation"
            >
              ☰
            </button>
            <button
              type="button"
              className="rp-command-trigger"
              onClick={() => {
                setPaletteOpen(true);
                setTimeout(() => paletteInput.current?.focus(), 20);
              }}
            >
              <span>Search projects, tools and commands</span>
              <kbd>{navigator.platform.includes("Mac") ? "⌘" : "Ctrl"} K</kbd>
            </button>
            <div className="rp-topbar-actions">
              <ThemeToggle />
              <span className="rp-user-chip" title={user.email}>
                {user.display_name || user.email}
              </span>
              <button type="button" className="rp-button rp-button-small" onClick={() => void logout()}>
                Log out
              </button>
            </div>
          </header>

          <main className="rp-content">
            {inviteNotice && <div className="rp-notice">{inviteNotice}</div>}
            <View route={route} />
          </main>
        </div>

        {paletteOpen && (
          <div className="rp-modal-backdrop" role="presentation" onClick={() => setPaletteOpen(false)}>
            <div
              className="rp-palette"
              role="dialog"
              aria-modal="true"
              aria-label="Command palette"
              onClick={(event) => event.stopPropagation()}
            >
              <input
                ref={paletteInput}
                value={paletteQuery}
                onChange={(event) => setPaletteQuery(event.target.value)}
                placeholder="Jump to a tool, project or command…"
                onKeyDown={(event) => {
                  if (event.key === "Enter" && paletteItems[0]) paletteItems[0].action();
                  if (event.key === "Escape") setPaletteOpen(false);
                }}
              />
              <ul>
                {paletteItems.slice(0, 12).map((item) => (
                  <li key={`${item.group}-${item.label}`}>
                    <button type="button" onClick={item.action}>
                      <span>{item.label}</span>
                      <small>{item.group}</small>
                    </button>
                  </li>
                ))}
                {paletteItems.length === 0 && <li className="rp-palette-empty">No matches.</li>}
              </ul>
            </div>
          </div>
        )}
      </div>
    </WorkspaceContext.Provider>
  );
}