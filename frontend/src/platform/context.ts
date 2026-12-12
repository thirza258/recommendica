import { createContext, useContext } from "react";
import type { Project, User } from "./types";

export interface WorkspaceContextValue {
  user: User;
  projects: Project[];
  activeProject: Project | null;
  setActiveProject: (projectId: string) => void;
  navigate: (path: string) => void;
  refreshProjects: () => Promise<void>;
  logout: () => void;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function useWorkspace(): WorkspaceContextValue {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("WorkspaceContext is missing");
  return value;
}