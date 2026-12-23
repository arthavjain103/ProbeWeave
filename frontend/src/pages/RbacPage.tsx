import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { NoProjectSelected } from "../components/ProjectSelector";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Label,
  PageHeader,
  Spinner,
  statusTone,
} from "../components/ui";
import { useProjectContext } from "../context/ProjectContext";
import {
  useApproveRbacPlan,
  useCreateRbacPlan,
  useExecuteRbacPlan,
  useRbacPlan,
  useRbacPlans,
  useRejectRbacPlan,
  useUpdateRbacMatrix,
} from "../hooks/useRbac";
import { ApiError } from "../lib/api";
import { formatDate } from "../lib/format";
import type { RbacExecuteSummary, RbacMatrix } from "../lib/types";

const EXPECTED_OPTIONS = [
  { value: "allow", label: "Allow" },
  { value: "deny", label: "Deny" },
  { value: "own_only", label: "Own only" },
  { value: "unknown", label: "Unknown" },
];

const textareaClass =
  "w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-faint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40 focus-visible:border-accent";

function messageOf(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export function RbacPage() {
  const { selectedProject, selectedProjectId } = useProjectContext();
  const [description, setDescription] = useState("");
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [localMatrix, setLocalMatrix] = useState<RbacMatrix | null>(null);
  const [executeSummary, setExecuteSummary] = useState<RbacExecuteSummary | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const plansQuery = useRbacPlans(selectedProjectId);
  const planQuery = useRbacPlan(selectedPlanId);
  const createPlan = useCreateRbacPlan();
  const updateMatrix = useUpdateRbacMatrix();
  const approve = useApproveRbacPlan();
  const reject = useRejectRbacPlan();
  const execute = useExecuteRbacPlan();

  const plan = planQuery.data ?? null;
  const isProposed = plan?.status === "proposed";
  const busy =
    createPlan.isPending || updateMatrix.isPending || approve.isPending || reject.isPending || execute.isPending;

  // Sync the editable matrix copy when a different plan is loaded.
  useEffect(() => {
    if (plan) {
      setLocalMatrix(plan.matrix);
      setExecuteSummary(null);
    }
  }, [plan?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!selectedProject || selectedProjectId === null) {
    return (
      <div className="space-y-5">
        <PageHeader title="RBAC Testing" description="AI-proposed role-permission matrix with QA approval." />
        <NoProjectSelected />
      </div>
    );
  }
  const projectId: number = selectedProjectId;
  const plans = plansQuery.data?.items ?? [];

  async function handleGenerate() {
    setActionError(null);
    try {
      const created = await createPlan.mutateAsync({
        project_id: projectId,
        role_description: description.trim(),
      });
      setSelectedPlanId(created.id);
    } catch (err) {
      setActionError(
        messageOf(err, "Could not generate the proposed matrix. Ensure the LLM is enabled."),
      );
    }
  }

  function setExpected(entryIndex: number, role: string, value: string) {
    setLocalMatrix((current) => {
      if (!current) return current;
      const entries = current.entries.map((entry, i) =>
        i === entryIndex
          ? { ...entry, expected_by_role: { ...entry.expected_by_role, [role]: value } }
          : entry,
      );
      return { ...current, entries };
    });
  }

  async function handleSaveMatrix() {
    if (!plan || !localMatrix) return;
    setActionError(null);
    try {
      await updateMatrix.mutateAsync({ plan_id: plan.id, matrix: localMatrix });
    } catch (err) {
      setActionError(messageOf(err, "Could not save the matrix edits."));
    }
  }

  async function handleTransition(kind: "approve" | "reject") {
    if (!plan) return;
    setActionError(null);
    try {
      if (kind === "approve") await approve.mutateAsync(plan.id);
      else await reject.mutateAsync(plan.id);
    } catch (err) {
      setActionError(messageOf(err, "Could not update the plan status."));
    }
  }

  async function handleExecute() {
    if (!plan) return;
    setActionError(null);
    try {
      const summary = await execute.mutateAsync(plan.id);
      setExecuteSummary(summary);
    } catch (err) {
      setActionError(messageOf(err, "Execution failed. Check the project is authorized."));
    }
  }

  const roles = localMatrix?.roles ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="RBAC Testing"
        description={`AI-proposed role-permission matrix for ${selectedProject.name}. Nothing executes until you approve the plan.`}
      />

      <div className="rounded-lg border border-border bg-surface p-4">
        <div className="space-y-1.5">
          <Label htmlFor="rbac-description">Role description (natural language)</Label>
          <textarea
            id="rbac-description"
            className={textareaClass}
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Admin can create, update and delete users. Managers can view and update users but cannot delete them. Regular users can only view their own profiles."
          />
          <p className="text-xs text-ink-faint">
            Sent to the configured LLM provider — do not paste secrets or credentials here.
            Role credentials are configured separately as test identities whose names must
            match the role names (for example <span className="font-mono">admin</span>,{" "}
            <span className="font-mono">manager</span>, <span className="font-mono">user</span>).
          </p>
        </div>
        <div className="mt-3">
          <Button onClick={handleGenerate} disabled={busy || description.trim().length < 10}>
            {createPlan.isPending ? "Generating…" : "Generate proposed matrix"}
          </Button>
        </div>
      </div>

      {actionError ? (
        <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {actionError}
        </p>
      ) : null}

      {plansQuery.isLoading ? (
        <Spinner label="Loading RBAC plans" />
      ) : plansQuery.isError ? (
        <ErrorState message="Could not load RBAC plans." onRetry={() => void plansQuery.refetch()} />
      ) : plans.length === 0 ? (
        <EmptyState
          title="No RBAC plans yet"
          body="Describe your roles above to generate the first proposed matrix."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                <th className="px-4 py-2.5 font-medium">Plan</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Roles</th>
                <th className="px-4 py-2.5 font-medium">Endpoints</th>
                <th className="px-4 py-2.5 font-medium">Created</th>
              </tr>
            </thead>
            <tbody>
              {plans.map((item) => (
                <tr
                  key={item.id}
                  className={`cursor-pointer border-b border-border last:border-0 hover:bg-background ${
                    selectedPlanId === item.id ? "bg-accent-soft" : ""
                  }`}
                  onClick={() => setSelectedPlanId(item.id)}
                >
                  <td className="px-4 py-2.5 font-medium text-ink">#{item.id}</td>
                  <td className="px-4 py-2.5">
                    <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                  </td>
                  <td className="px-4 py-2.5 text-ink-muted">{item.matrix.roles.join(", ") || "—"}</td>
                  <td className="px-4 py-2.5 text-ink-muted">{item.matrix.entries.length}</td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">{formatDate(item.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selectedPlanId !== null ? (
        <div className="space-y-4">
          {planQuery.isLoading ? (
            <Spinner label="Loading plan" />
          ) : planQuery.isError || !plan ? (
            <ErrorState message="Could not load this plan." />
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="text-base font-semibold text-ink">Plan #{plan.id} matrix</h2>
                <Badge tone={statusTone(plan.status)}>{plan.status}</Badge>
                {plan.llm_model ? (
                  <span className="text-xs text-ink-faint">Proposed by {plan.llm_model}</span>
                ) : null}
                <div className="ml-auto flex flex-wrap gap-2">
                  {isProposed ? (
                    <>
                      <Button variant="secondary" onClick={handleSaveMatrix} disabled={busy}>
                        Save edits
                      </Button>
                      <Button variant="danger" onClick={() => handleTransition("reject")} disabled={busy}>
                        Reject plan
                      </Button>
                      <Button onClick={() => handleTransition("approve")} disabled={busy}>
                        Approve plan
                      </Button>
                    </>
                  ) : null}
                  {plan.status === "approved" ? (
                    <Button onClick={handleExecute} disabled={busy}>
                      {execute.isPending ? "Executing…" : "Execute approved plan"}
                    </Button>
                  ) : null}
                </div>
              </div>

              <p className="text-sm whitespace-pre-wrap text-ink-muted">{plan.role_description}</p>

              {localMatrix ? (
                <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                        <th className="px-4 py-2.5 font-medium">API</th>
                        {roles.map((role) => (
                          <th key={role} className="px-4 py-2.5 font-medium">
                            {role}
                          </th>
                        ))}
                        <th className="px-4 py-2.5 font-medium">Rationale</th>
                      </tr>
                    </thead>
                    <tbody>
                      {localMatrix.entries.map((entry, entryIndex) => (
                        <tr key={`${entry.method}-${entry.path}`} className="border-b border-border last:border-0">
                          <td className="px-4 py-2.5 font-mono text-xs whitespace-nowrap text-ink">
                            {entry.method} {entry.path}
                          </td>
                          {roles.map((role) => (
                            <td key={role} className="px-4 py-2.5">
                              {isProposed ? (
                                <select
                                  aria-label={`${entry.method} ${entry.path} expected for ${role}`}
                                  className="rounded-md border border-border-strong bg-surface px-2 py-1 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
                                  value={entry.expected_by_role[role] ?? "unknown"}
                                  onChange={(e) => setExpected(entryIndex, role, e.target.value)}
                                >
                                  {EXPECTED_OPTIONS.map((option) => (
                                    <option key={option.value} value={option.value}>
                                      {option.label}
                                    </option>
                                  ))}
                                </select>
                              ) : (
                                <span className="text-ink-muted">
                                  {(entry.expected_by_role[role] ?? "unknown").replace("_", " ")}
                                </span>
                              )}
                            </td>
                          ))}
                          <td className="max-w-xs px-4 py-2.5 text-xs text-ink-muted">
                            {entry.rationale || "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}

              {executeSummary ? (
                <div className="rounded-lg border border-border bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">Execution summary</h3>
                  <p className="mt-1 text-sm text-ink-muted">
                    {executeSummary.probes_sent} probes sent · {executeSummary.candidates} candidates ·{" "}
                    {executeSummary.confirmed} confirmed, {executeSummary.unconfirmed} unconfirmed,{" "}
                    {executeSummary.flaky} flaky. Skipped: {executeSummary.skipped_unknown} unknown,{" "}
                    {executeSummary.skipped_missing_identity} missing identity,{" "}
                    {executeSummary.skipped_non_get} non-GET,{" "}
                    {executeSummary.skipped_ownership_single} ownership (needs 2 identities).
                  </p>
                  <p className="mt-2 text-sm">
                    <Link to="/findings" className="text-accent hover:underline">
                      View findings →
                    </Link>
                  </p>
                </div>
              ) : null}
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
