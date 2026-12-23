import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { NoProjectSelected } from "../components/ProjectSelector";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Label,
  PageHeader,
  Pagination,
  Select,
  Spinner,
  statusTone,
} from "../components/ui";
import { useProjectContext } from "../context/ProjectContext";
import { useProjectRuns, useRegressRun, useStartRun } from "../hooks/useRuns";
import { ApiError } from "../lib/api";
import { formatDate, formatMs } from "../lib/format";

const PAGE_SIZE = 20;

export function RunsPage() {
  const { selectedProject, selectedProjectId } = useProjectContext();
  const navigate = useNavigate();
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [allowNonGet, setAllowNonGet] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const runsQuery = useProjectRuns(selectedProjectId, {
    status: statusFilter || null,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });
  const startRun = useStartRun();
  const regressRun = useRegressRun();

  if (!selectedProject || selectedProjectId === null) {
    return (
      <div className="space-y-5">
        <PageHeader title="Test Runs" description="Execute generated tests against the target API." />
        <NoProjectSelected />
      </div>
    );
  }
  const projectId: number = selectedProjectId;
  const runs = runsQuery.data?.items ?? [];
  const runsTotal = runsQuery.data?.total ?? 0;

  async function handleStart() {
    setActionError(null);
    try {
      const result = await startRun.mutateAsync({
        project_id: projectId,
        allow_non_get: allowNonGet,
      });
      navigate(`/runs/${result.run_id}`);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Could not start the run.");
    }
  }

  async function handleRegress() {
    setActionError(null);
    try {
      const result = await regressRun.mutateAsync(projectId);
      navigate(`/runs/${result.run_id}`);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Could not start the regression run.");
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Test Runs"
        description={`Runs for ${selectedProject.name}.`}
        actions={
          <>
            <label className="flex items-center gap-2 text-sm text-ink-muted">
              <input
                type="checkbox"
                checked={allowNonGet}
                onChange={(e) => setAllowNonGet(e.target.checked)}
                className="h-4 w-4 rounded border-border-strong accent-blue-600"
              />
              Allow non-GET
            </label>
            <Button variant="secondary" onClick={handleRegress} disabled={regressRun.isPending}>
              {regressRun.isPending ? "Starting…" : "Regression run"}
            </Button>
            <Button onClick={handleStart} disabled={startRun.isPending}>
              {startRun.isPending ? "Starting…" : "Start run"}
            </Button>
          </>
        }
      />

      {actionError ? (
        <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {actionError}
        </p>
      ) : null}

      <div className="space-y-1.5">
        <Label htmlFor="run-status-filter">Status</Label>
        <Select
          id="run-status-filter"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All</option>
          <option value="running">Running</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
        </Select>
      </div>

      {runsQuery.isLoading ? (
        <Spinner label="Loading runs" />
      ) : runsQuery.isError ? (
        <ErrorState message="Could not load runs." onRetry={() => void runsQuery.refetch()} />
      ) : runs.length === 0 ? (
        <EmptyState
          title="No runs yet"
          body="Upload a spec first, then start a run to execute the generated tests."
        />
      ) : (
        <div>
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                  <th className="px-4 py-2.5 font-medium">Run</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Pass rate</th>
                  <th className="px-4 py-2.5 font-medium">Tests</th>
                  <th className="px-4 py-2.5 font-medium">Avg</th>
                  <th className="px-4 py-2.5 font-medium">P95</th>
                  <th className="px-4 py-2.5 font-medium">Created</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr
                    key={run.id}
                    className="cursor-pointer border-b border-border last:border-0 hover:bg-background"
                    onClick={() => navigate(`/runs/${run.id}`)}
                  >
                    <td className="px-4 py-2.5 font-medium text-accent">#{run.id}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone={statusTone(run.status)}>{run.status}</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-ink">{run.total > 0 ? `${run.pass_rate.toFixed(1)}%` : "—"}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">
                      {run.passed}/{run.total} passed · {run.failed} failed
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">{formatMs(run.avg_response_time_ms)}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">{formatMs(run.p95_response_time_ms)}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">{formatDate(run.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pageSize={PAGE_SIZE} total={runsTotal} onPageChange={setPage} />
        </div>
      )}
    </div>
  );
}
