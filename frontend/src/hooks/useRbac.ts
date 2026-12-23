import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiList } from "../lib/api";
import type { RbacExecuteSummary, RbacMatrix, RbacPlan } from "../lib/types";

export function useRbacPlans(projectId: number | null) {
  return useQuery({
    queryKey: ["rbac-plans", projectId],
    queryFn: () => apiList<RbacPlan>(`/projects/${projectId}/rbac/plans`),
    enabled: projectId !== null,
  });
}

export function useRbacPlan(planId: number | null) {
  return useQuery({
    queryKey: ["rbac-plan", planId],
    queryFn: () => api<RbacPlan>(`/rbac/plans/${planId}`),
    enabled: planId !== null,
  });
}

export function useCreateRbacPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { project_id: number; role_description: string }) =>
      api<RbacPlan>(`/projects/${payload.project_id}/rbac/plans`, {
        method: "POST",
        body: JSON.stringify({ role_description: payload.role_description }),
      }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["rbac-plans", variables.project_id] });
    },
  });
}

export function useUpdateRbacMatrix() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { plan_id: number; matrix: RbacMatrix }) =>
      api<RbacPlan>(`/rbac/plans/${payload.plan_id}/matrix`, {
        method: "PUT",
        body: JSON.stringify({ matrix: payload.matrix }),
      }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["rbac-plan", variables.plan_id] });
      void queryClient.invalidateQueries({ queryKey: ["rbac-plans"] });
    },
  });
}

export function useApproveRbacPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (planId: number) =>
      api<RbacPlan>(`/rbac/plans/${planId}/approve`, { method: "POST" }),
    onSuccess: (_data, planId) => {
      void queryClient.invalidateQueries({ queryKey: ["rbac-plan", planId] });
      void queryClient.invalidateQueries({ queryKey: ["rbac-plans"] });
    },
  });
}

export function useRejectRbacPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (planId: number) =>
      api<RbacPlan>(`/rbac/plans/${planId}/reject`, { method: "POST" }),
    onSuccess: (_data, planId) => {
      void queryClient.invalidateQueries({ queryKey: ["rbac-plan", planId] });
      void queryClient.invalidateQueries({ queryKey: ["rbac-plans"] });
    },
  });
}

export function useExecuteRbacPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (planId: number) =>
      api<RbacExecuteSummary>(`/rbac/plans/${planId}/execute`, { method: "POST" }),
    onSuccess: (_data, planId) => {
      void queryClient.invalidateQueries({ queryKey: ["rbac-plan", planId] });
      void queryClient.invalidateQueries({ queryKey: ["rbac-plans"] });
      void queryClient.invalidateQueries({ queryKey: ["findings"] });
    },
  });
}
