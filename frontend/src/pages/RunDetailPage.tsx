import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";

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
import { useRunCompare, useRunDetail, useRunResults } from "../hooks/useRuns";
import { formatDate, formatMs } from "../lib/format";

const PAGE_SIZE = 50;

const CLASSIFICATIONS = [
  "",
  "still passing",
  "still failing",
  "newly failing",
  "newly fixed",
  "new",
  "removed",
  "flaky",
];

function classificationTone(value: string | null): "green" | "red" | "amber" | "blue" | "gray" {
  switch (value) {
    case "still passing":
    case "newly fixed":
      return "green";
    case "still failing":
    case "newly failing":
      return "red";
    case "flaky":
      return "amber";
    case "new":
      return "blue";
    default:
      return "gray";
  }
}

export function RunDetailPage() {
  const { runId } = useParams();
  const id = runId ? Number(runId) : undefined;
  const [passedFilter, setPassedFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [classificationFilter, setClassificationFilter] = useState("");
  const [page, setPage] = useState(1);
  const [expandedResultId, setExpandedResultId] = useState<number | null>(null);
  const [showCompare, setShowCompare] = useState(false);

  const runQuery = useRunDetail(id);
  const resultsQuery = useRunResults(id, {
    passed: passedFilter === "" ? null : passedFilter === "true",
    category: categoryFilter || null,
    classification: classificationFilter || null,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });
  const compareQuery = useRunCompare(id);

  const results = resultsQuery.data?.items ?? [];
  const resultsTotal = resultsQuery.data?.total ?? 0;

  if (runQuery.isLoading) {
    return <Spinner label="Loading run" />;
  }
  if (runQuery.isError || !runQuery.data) {
    return <ErrorState message="Run not found or could not be loaded." />;
  }
  const run = runQuery.data;

  return (
    <div className="space-y-5">
      <PageHeader
        title={`Run #${run.id}`}
        description={`${run.project_name} · started ${formatDate(run.created_at)}`}
        actions={
          <>
            <Badge tone={statusTone(run.status)}>{run.status}</Badge>
            <Button variant="secondary" onClick={() => setShowCompare((v) => !v)}>
              {showCompare ? "Hide comparison" : "Compare with previous run"}
            </Button>
            <a
              href={`/api/runs/${run.id}/report`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center justify-center rounded-md border border-border-strong bg-surface px-3 py-1.5 text-sm font-medium text-ink transition-colors hover:bg-background"
            >
              HTML report
            </a>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: "Pass rate", value: run.total > 0 ? `${run.pass_rate.toFixed(1)}%` : "—" },
          { label: "Tests", value: `${run.passed}/${run.total} passed · ${run.failed} failed` },
          { label: "Avg response", value: formatMs(run.avg_response_time_ms) },
          { label: "P95 response", value: formatMs(run.p95_response_time_ms) },
        ].map((stat) => (
          <div key={stat.label} className="rounded-lg border border-border bg-surface px-4 py-3">
            <p className="text-xs font-medium tracking-wide text-ink-muted uppercase">{stat.label}</p>
            <p className="mt-1 text-base font-semibold text-ink">{stat.value}</p>
          </div>
        ))}
      </div>

      {showCompare ? (
        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-ink">Regression comparison</h2>
          {compareQuery.isLoading ? (
            <Spinner label="Loading comparison" />
          ) : compareQuery.isError ? (
            <ErrorState message="Could not load the comparison." />
          ) : compareQuery.data && compareQuery.data.prev_run_id === null ? (
            <EmptyState title="No previous run" body="This is the first completed run for the project." />
          ) : compareQuery.data ? (
            <div className="overflow-x-auto rounded-lg border border-border bg-surface">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                    <th className="px-4 py-2.5 font-medium">Test</th>
                    <th className="px-4 py-2.5 font-medium">Category</th>
                    <th className="px-4 py-2.5 font-medium">Classification</th>
                  </tr>
                </thead>
                <tbody>
                  {compareQuery.data.comparisons.map((c) => (
                    <tr key={c.test_case_id} className="border-b border-border last:border-0">
                      <td className="px-4 py-2.5 text-ink">{c.description}</td>
                      <td className="px-4 py-2.5 text-ink-muted">{c.category}</td>
                      <td className="px-4 py-2.5">
                        <Badge tone={classificationTone(c.classification)}>{c.classification}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1.5">
          <Label htmlFor="result-passed">Result</Label>
          <Select
            id="result-passed"
            value={passedFilter}
            onChange={(e) => {
              setPassedFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All</option>
            <option value="true">Passed</option>
            <option value="false">Failed</option>
          </Select>
        </div>
        <div className="w-44 space-y-1.5">
          <Label htmlFor="result-category">Category</Label>
          <Select
            id="result-category"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All</option>
            <option value="positive">positive</option>
            <option value="negative">negative</option>
            <option value="boundary">boundary</option>
            <option value="response_check">response_check</option>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="result-classification">Classification</Label>
          <Select
            id="result-classification"
            value={classificationFilter}
            onChange={(e) => {
              setClassificationFilter(e.target.value);
              setPage(1);
            }}
          >
            {CLASSIFICATIONS.map((c) => (
              <option key={c || "all"} value={c}>
                {c || "All"}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {resultsQuery.isLoading ? (
        <Spinner label="Loading results" />
      ) : resultsQuery.isError ? (
        <ErrorState message="Could not load test results." onRetry={() => void resultsQuery.refetch()} />
      ) : results.length === 0 ? (
        <EmptyState title="No results match these filters" />
      ) : (
        <div>
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                  <th className="px-4 py-2.5 font-medium">Result</th>
                  <th className="px-4 py-2.5 font-medium">Test</th>
                  <th className="px-4 py-2.5 font-medium">Category</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Classification</th>
                  <th className="px-4 py-2.5 font-medium">Response</th>
                </tr>
              </thead>
              <tbody>
                {results.map((result) => (
                  <Fragment key={result.id}>
                    <tr
                      className="cursor-pointer border-b border-border hover:bg-background"
                      onClick={() =>
                        setExpandedResultId(expandedResultId === result.id ? null : result.id)
                      }
                    >
                      <td className="px-4 py-2.5">
                        {result.passed ? (
                          <Badge tone="green">Passed</Badge>
                        ) : (
                          <Badge tone="red">Failed</Badge>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-ink">
                        {result.description}
                        {result.endpoint ? (
                          <span className="block font-mono text-xs text-ink-faint">
                            {result.method} {result.endpoint}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-4 py-2.5 text-ink-muted">{result.category}</td>
                      <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">
                        expected {result.expected_status} · got {result.actual_status ?? "—"}
                      </td>
                      <td className="px-4 py-2.5">
                        {result.classification ? (
                          <Badge tone={classificationTone(result.classification)}>
                            {result.classification}
                          </Badge>
                        ) : (
                          <span className="text-ink-faint">—</span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">
                        {formatMs(result.response_time_ms)}
                      </td>
                    </tr>
                    {expandedResultId === result.id ? (
                      <tr key={`${result.id}-detail`} className="border-b border-border bg-background">
                        <td colSpan={6} className="px-4 py-3">
                          {result.error_details ? (
                            <p className="text-sm text-red-800">{result.error_details}</p>
                          ) : (
                            <p className="text-sm text-ink-muted">No error details.</p>
                          )}
                          {result.root_cause ? (
                            <p className="mt-2 text-sm whitespace-pre-wrap text-ink">{result.root_cause}</p>
                          ) : null}
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={resultsTotal}
            onPageChange={setPage}
          />
        </div>
      )}

      <p className="text-sm">
        <Link to="/runs" className="text-accent hover:underline">
          ← Back to all runs
        </Link>
      </p>
    </div>
  );
}
