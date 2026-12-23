import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiList, apiUpload, qs } from "../lib/api";
import type { SpecDetail, SpecSummary, SpecUploadResponse } from "../lib/types";

export function useSpecs(projectId: number | null) {
  return useQuery({
    queryKey: ["specs", projectId],
    queryFn: () => apiList<SpecSummary>(`/projects/${projectId}/specs`),
    enabled: projectId !== null,
  });
}

export function useSpecDetail(projectId: number | null, specId: number | null) {
  return useQuery({
    queryKey: ["spec", projectId, specId],
    queryFn: () => api<SpecDetail>(`/projects/${projectId}/specs/${specId}`),
    enabled: projectId !== null && specId !== null,
  });
}

export function useUploadSpec(projectId: number | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const formData = new FormData();
      formData.append("file", file);
      return apiUpload<SpecUploadResponse>(`/projects/${projectId}/specs`, formData);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["specs", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
  });
}

export function specListPath(limit?: number, offset?: number): string {
  return qs({ limit: limit ?? null, offset: offset ?? null });
}
