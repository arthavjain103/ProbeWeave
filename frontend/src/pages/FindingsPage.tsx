import { useState } from "react";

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
  severityTone,
  statusTone,
} from "../components/ui";
import { useProjectContext } from "../context/ProjectContext";
import { useFindingDetail, useFindings } from "../hooks/useFindings";
import { formatDate } from "../lib/format";

const PAGE_SIZE = 20;

export function FindingsPage() {
  const { selectedProjectId } = useProjectContext();
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const findingsQuery = useFindings(selectedProjectId, {
    status: statusFilter || null,
    severity: severityFilter || null,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });
  const detailQuery = useFindingDetail(selectedId);
  const findings = findingsQuery.data?.items ?? [];
  const findingsTotal = findingsQuery.data?.total ?? 0;

  if (selectedProjectId === null) {
    return (
      <div className="space-y-5">
        <PageHeader title="Security Findings" description="Replay-verified findings. Confirmed issues appear first." />
        <NoProjectSelected />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Security Findings"
        description="Confirmed findings first, followed by unconfirmed and flaky results. Evidence is redacted."
      />

      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1.5">
          <Label htmlFor="finding-status">Status</Label>
          <Select
            id="finding-status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All</option>
            <option value="confirmed">Confirmed</option>
            <option value="unconfirmed">Unconfirmed</option>
            <option value="flaky">Flaky</option>
            <option value="candidate">Candidate</option>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="finding-severity">Severity</Label>
          <Select
            id="finding-severity"
            value={severityFilter}
            onChange={(e) => {
              setSeverityFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </Select>
        </div>
      </div>

      {findingsQuery.isLoading ? (
        <Spinner label="Loading findings" />
      ) : findingsQuery.isError ? (
        <ErrorState message="Could not load findings." onRetry={() => void findingsQuery.refetch()} />
      ) : findings.length === 0 ? (
        <EmptyState title="No findings" body="Run a security scan to populate this list." />
      ) : (
        <div>
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                  <th className="px-4 py-2.5 font-medium">Severity</th>
                  <th className="px-4 py-2.5 font-medium">Category</th>
                  <th className="px-4 py-2.5 font-medium">Endpoint</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Found</th>
                </tr>
              </thead>
              <tbody>
                {findings.map((finding) => (
                  <tr
                    key={finding.id}
                    className={`cursor-pointer border-b border-border last:border-0 hover:bg-background ${
                      selectedId === finding.id ? "bg-accent-soft" : ""
                    }`}
                    onClick={() => setSelectedId(selectedId === finding.id ? null : finding.id)}
                  >
                    <td className="px-4 py-2.5">
                      <Badge tone={severityTone(finding.severity)}>{finding.severity}</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-ink">{finding.category}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-ink-muted">
                      {finding.method} {finding.endpoint}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={statusTone(finding.status)}>{finding.status}</Badge>
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">
                      {formatDate(finding.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pageSize={PAGE_SIZE} total={findingsTotal} onPageChange={setPage} />
        </div>
      )}

      {selectedId !== null ? (
        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Finding details</h2>
            <Button variant="ghost" onClick={() => setSelectedId(null)}>
              Close
            </Button>
          </div>
          {detailQuery.isLoading ? (
            <Spinner label="Loading finding" />
          ) : detailQuery.isError || !detailQuery.data ? (
            <ErrorState message="Could not load this finding." />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Badge tone={severityTone(detailQuery.data.severity)}>{detailQuery.data.severity}</Badge>
                <Badge tone={statusTone(detailQuery.data.status)}>{detailQuery.data.status}</Badge>
                <span className="font-mono text-xs text-ink-muted">
                  {detailQuery.data.method} {detailQuery.data.endpoint}
                </span>
              </div>
              <div>
                <h3 className="mb-1 text-xs font-medium tracking-wide text-ink-muted uppercase">
                  Reproduction steps
                </h3>
                <p className="text-sm whitespace-pre-wrap text-ink">
                  {detailQuery.data.reproduction_steps ?? "Not recorded."}
                </p>
              </div>
              {detailQuery.data.root_cause ? (
                <div>
                  <h3 className="mb-1 text-xs font-medium tracking-wide text-ink-muted uppercase">
                    Root cause
                  </h3>
                  <p className="text-sm whitespace-pre-wrap text-ink">{detailQuery.data.root_cause}</p>
                </div>
              ) : null}
              <div>
                <h3 className="mb-1 text-xs font-medium tracking-wide text-ink-muted uppercase">
                  Evidence (redacted)
                </h3>
                <pre className="max-h-96 overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-relaxed text-ink">
                  {typeof detailQuery.data.evidence === "string"
                    ? detailQuery.data.evidence
                    : JSON.stringify(detailQuery.data.evidence, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
