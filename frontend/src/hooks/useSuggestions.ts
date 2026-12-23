import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiList, qs } from "../lib/api";
import type { Suggestion } from "../lib/types";

export interface SuggestionFilters {
  status?: string | null;
  limit?: number;
  offset?: number;
}

export function useSuggestions(projectId: number | null, filters: SuggestionFilters = {}) {
  const query = qs({
    status: filters.status ?? null,
    limit: filters.limit ?? null,
    offset: filters.offset ?? null,
  });
  return useQuery({
    queryKey: ["suggestions", projectId, filters],
    queryFn: () => apiList<Suggestion>(`/projects/${projectId}/suggestions${query}`),
    enabled: projectId !== null,
  });
}

export function useApproveSuggestion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      api<Suggestion>(`/projects/suggestions/${id}/approve`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["suggestions"] });
    },
  });
}

export function useRejectSuggestion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      api<Suggestion>(`/projects/suggestions/${id}/reject`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["suggestions"] });
    },
  });
}
