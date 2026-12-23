import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useProjects } from "../hooks/useProjects";
import type { Project } from "../lib/types";

const STORAGE_KEY = "sentinel.selectedProjectId";

interface ProjectContextValue {
  projects: Project[];
  selectedProject: Project | null;
  selectedProjectId: number | null;
  setSelectedProjectId: (id: number | null) => void;
  isLoading: boolean;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const projectsQuery = useProjects();
  const [storedId, setStoredId] = useState<number | null>(() => {
    const raw = localStorage.getItem(STORAGE_KEY);
    const parsed = raw ? Number(raw) : NaN;
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  });

  const projects = useMemo(() => projectsQuery.data?.items ?? [], [projectsQuery.data]);

  const selectedProject = useMemo(() => {
    if (storedId !== null) {
      const match = projects.find((p) => p.id === storedId);
      if (match) return match;
    }
    return projects[0] ?? null;
  }, [projects, storedId]);

  // Keep storage in sync with the resolved selection (e.g. first project).
  useEffect(() => {
    if (selectedProject) {
      localStorage.setItem(STORAGE_KEY, String(selectedProject.id));
    }
  }, [selectedProject]);

  const value = useMemo<ProjectContextValue>(
    () => ({
      projects,
      selectedProject,
      selectedProjectId: selectedProject?.id ?? null,
      setSelectedProjectId: setStoredId,
      isLoading: projectsQuery.isLoading,
    }),
    [projects, selectedProject, projectsQuery.isLoading],
  );

  return <ProjectContext.Provider value={value}>{children}</ProjectContext.Provider>;
}

export function useProjectContext(): ProjectContextValue {
  const ctx = useContext(ProjectContext);
  if (!ctx) throw new Error("useProjectContext must be used within ProjectProvider");
  return ctx;
}
