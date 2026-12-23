import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiList, qs } from "../lib/api";
import type { Project, ProjectDetail } from "../lib/types";

export interface ProjectFilters {
  search?: string;
  authorized?: boolean | null;
  limit?: number;
  offset?: number;
}

export function useProjects(filters: ProjectFilters = {}) {
  const query = qs({
    search: filters.search ?? null,
    authorized: filters.authorized ?? null,
    limit: filters.limit ?? null,
    offset: filters.offset ?? null,
  });
  return useQuery({
    queryKey: ["projects", filters],
    queryFn: () => apiList<Project>(`/projects${query}`),
  });
}

export function useProjectDetail(projectId: number | null) {
  return useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api<ProjectDetail>(`/projects/${projectId}`),
    enabled: projectId !== null,
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { name: string; base_url: string; authorized: boolean }) =>
      api<Project>("/projects", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}
