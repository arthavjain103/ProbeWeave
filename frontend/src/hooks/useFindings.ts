import { useQuery } from "@tanstack/react-query";

import { api, apiList, qs } from "../lib/api";
import type { Finding, FindingDetail } from "../lib/types";

export interface FindingFilters {
  status?: string | null;
  severity?: string | null;
  category?: string | null;
  limit?: number;
  offset?: number;
}

export function useFindings(projectId: number | null, filters: FindingFilters = {}) {
  const query = qs({
    project_id: projectId,
    status: filters.status ?? null,
    severity: filters.severity ?? null,
    category: filters.category ?? null,
    limit: filters.limit ?? null,
    offset: filters.offset ?? null,
  });
  return useQuery({
    queryKey: ["findings", projectId, filters],
    queryFn: () => apiList<Finding>(`/security/findings${query}`),
    enabled: projectId !== null,
  });
}

export function useFindingDetail(findingId: number | null) {
  return useQuery({
    queryKey: ["finding", findingId],
    queryFn: () => api<FindingDetail>(`/security/findings/${findingId}`),
    enabled: findingId !== null,
  });
}
