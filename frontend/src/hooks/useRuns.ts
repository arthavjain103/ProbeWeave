import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiList, qs } from "../lib/api";
import type { ListResult, RunCompare, RunDetail, RunHistoryItem, RunResultItem } from "../lib/types";

export interface RunFilters {
  status?: string | null;
  limit?: number;
  offset?: number;
}

export function useProjectRuns(projectId: number | null, filters: RunFilters = {}) {
  const query = qs({
    status: filters.status ?? null,
    limit: filters.limit ?? null,
    offset: filters.offset ?? null,
  });
  return useQuery({
    queryKey: ["runs", projectId, filters],
    queryFn: () => apiList<RunHistoryItem>(`/projects/${projectId}/runs${query}`),
    enabled: projectId !== null,
    refetchInterval: (query) => {
      const items = (query.state.data as ListResult<RunHistoryItem> | undefined)?.items ?? [];
      return items.some((r) => r.status === "running") ? 3000 : false;
    },
  });
}

export function useRunDetail(runId: number | undefined) {
  return useQuery({
    queryKey: ["run", runId],
    queryFn: () => api<RunDetail>(`/runs/${runId}`),
    enabled: runId !== undefined,
    refetchInterval: (query) => {
      const data = query.state.data as RunDetail | undefined;
      return data?.status === "running" ? 3000 : false;
    },
  });
}

export interface ResultFilters {
  passed?: boolean | null;
  category?: string | null;
  classification?: string | null;
  limit?: number;
  offset?: number;
}

export function useRunResults(runId: number | undefined, filters: ResultFilters = {}) {
  const query = qs({
    passed: filters.passed ?? null,
    category: filters.category ?? null,
    classification: filters.classification ?? null,
    limit: filters.limit ?? null,
    offset: filters.offset ?? null,
  });
  return useQuery({
    queryKey: ["run-results", runId, filters],
    queryFn: () => apiList<RunResultItem>(`/runs/${runId}/results${query}`),
    enabled: runId !== undefined,
  });
}

export function useRunCompare(runId: number | undefined) {
  return useQuery({
    queryKey: ["run-compare", runId],
    queryFn: () => api<RunCompare>(`/runs/${runId}/compare`),
    enabled: runId !== undefined,
  });
}

export function useStartRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { project_id: number; allow_non_get: boolean }) =>
      api<{ run_id: number; status: string }>("/runs", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}

export function useRegressRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (projectId: number) =>
      api<{ run_id: number; status: string }>("/runs/regress", {
        method: "POST",
        body: JSON.stringify({ project_id: projectId }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}
