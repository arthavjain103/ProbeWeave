import { useState } from "react";

import { DiffView } from "../components/DiffView";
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
import { useApproveSuggestion, useRejectSuggestion, useSuggestions } from "../hooks/useSuggestions";
import { ApiError } from "../lib/api";
import { formatDate } from "../lib/format";

const PAGE_SIZE = 20;

type PendingAction = { id: number; kind: "approve" | "reject" } | null;

export function SuggestionsPage() {
  const { selectedProjectId } = useProjectContext();
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [pending, setPending] = useState<PendingAction>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const suggestionsQuery = useSuggestions(selectedProjectId, {
    status: statusFilter || null,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });
  const approve = useApproveSuggestion();
  const reject = useRejectSuggestion();
  const suggestions = suggestionsQuery.data?.items ?? [];
  const suggestionsTotal = suggestionsQuery.data?.total ?? 0;

  if (selectedProjectId === null) {
    return (
      <div className="space-y-5">
        <PageHeader title="Fix Suggestions" description="Review proposed fixes. Approval never applies a patch automatically." />
        <NoProjectSelected />
      </div>
    );
  }

  async function confirmAction() {
    if (!pending) return;
    setActionError(null);
    try {
      if (pending.kind === "approve") {
        await approve.mutateAsync(pending.id);
      } else {
        await reject.mutateAsync(pending.id);
      }
      setPending(null);
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : "Could not update this suggestion.",
      );
      setPending(null);
    }
  }

  const busy = approve.isPending || reject.isPending;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Fix Suggestions"
        description="Proposed fixes from Phase 5. Approve or reject — patches are only exported, never applied."
      />

      <div className="space-y-1.5">
        <Label htmlFor="suggestion-status">Status</Label>
        <Select
          id="suggestion-status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All</option>
          <option value="proposed">Proposed</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </Select>
      </div>

      {actionError ? (
        <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {actionError}
        </p>
      ) : null}

      {pending ? (
        <div role="alertdialog" aria-label="Confirm suggestion action" className="rounded-lg border border-border bg-surface p-4">
          <p className="text-sm text-ink">
            {pending.kind === "approve"
              ? "Approve this suggestion? It will be marked approved and can then be exported as a .patch file. Nothing is applied to your code."
              : "Reject this suggestion? This cannot be undone from the dashboard."}
          </p>
          <div className="mt-3 flex gap-2">
            <Button onClick={confirmAction} disabled={busy} variant={pending.kind === "reject" ? "danger" : "primary"}>
              {busy ? "Working…" : pending.kind === "approve" ? "Approve" : "Reject"}
            </Button>
            <Button variant="secondary" onClick={() => setPending(null)} disabled={busy}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}

      {suggestionsQuery.isLoading ? (
        <Spinner label="Loading suggestions" />
      ) : suggestionsQuery.isError ? (
        <ErrorState message="Could not load suggestions." onRetry={() => void suggestionsQuery.refetch()} />
      ) : suggestions.length === 0 ? (
        <EmptyState title="No fix suggestions" body="Suggestions appear here after a finding is triaged." />
      ) : (
        <div>
          <div className="space-y-3">
            {suggestions.map((suggestion) => (
              <div key={suggestion.id} className="rounded-lg border border-border bg-surface p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={statusTone(suggestion.status)}>{suggestion.status}</Badge>
                  <Badge tone="gray">{suggestion.suggestion_type}</Badge>
                  <span className="text-xs text-ink-muted">
                    #{suggestion.id} · {formatDate(suggestion.created_at)}
                    {suggestion.finding_id ? ` · finding #${suggestion.finding_id}` : ""}
                  </span>
                  <div className="ml-auto flex gap-2">
                    {suggestion.status === "proposed" ? (
                      <>
                        <Button
                          variant="secondary"
                          disabled={busy}
                          onClick={() => setPending({ id: suggestion.id, kind: "reject" })}
                        >
                          Reject
                        </Button>
                        <Button disabled={busy} onClick={() => setPending({ id: suggestion.id, kind: "approve" })}>
                          Approve
                        </Button>
                      </>
                    ) : null}
                    <Button
                      variant="ghost"
                      onClick={() =>
                        setExpandedId(expandedId === suggestion.id ? null : suggestion.id)
                      }
                    >
                      {expandedId === suggestion.id ? "Hide diff" : "View diff"}
                    </Button>
                  </div>
                </div>
                <p className="mt-2 text-sm whitespace-pre-wrap text-ink">{suggestion.explanation}</p>
                {expandedId === suggestion.id ? (
                  <div className="mt-3">
                    {suggestion.fix_diff ? (
                      <DiffView diff={suggestion.fix_diff} />
                    ) : (
                      <p className="text-sm text-ink-muted">No diff recorded for this suggestion.</p>
                    )}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={suggestionsTotal}
            onPageChange={setPage}
          />
        </div>
      )}
    </div>
  );
}
