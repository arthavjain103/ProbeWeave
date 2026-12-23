import { useState, type FormEvent } from "react";

import { NoProjectSelected } from "../components/ProjectSelector";
import { Badge, Button, EmptyState, ErrorState, PageHeader, Spinner } from "../components/ui";
import { useProjectContext } from "../context/ProjectContext";
import { useSpecDetail, useSpecs, useUploadSpec } from "../hooks/useSpecs";
import { ApiError } from "../lib/api";
import { formatDate } from "../lib/format";
import type { SpecUploadResponse } from "../lib/types";

export function SpecsPage() {
  const { selectedProject, selectedProjectId } = useProjectContext();
  const specsQuery = useSpecs(selectedProjectId);
  const upload = useUploadSpec(selectedProjectId);
  const [file, setFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadResult, setUploadResult] = useState<SpecUploadResponse | null>(null);
  const [expandedSpecId, setExpandedSpecId] = useState<number | null>(null);
  const detailQuery = useSpecDetail(selectedProjectId, expandedSpecId);
  const specs = specsQuery.data?.items ?? [];

  if (!selectedProject) {
    return (
      <div className="space-y-5">
        <PageHeader title="API Specs" description="Upload an OpenAPI spec or Postman collection to generate tests." />
        <NoProjectSelected />
      </div>
    );
  }

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setUploadError(null);
    setUploadResult(null);
    try {
      const result = await upload.mutateAsync(file);
      setUploadResult(result);
      setFile(null);
    } catch (err) {
      setUploadError(
        err instanceof ApiError
          ? err.message
          : "Upload failed. Check that the file is a valid OpenAPI 3.x document or Postman collection.",
      );
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="API Specs"
        description={`Specs for ${selectedProject.name}. Upload an OpenAPI spec or a Postman collection — endpoints are parsed and deterministic tests generated either way.`}
      />

      <div className="rounded-lg border border-border bg-surface p-4">
        <form onSubmit={handleUpload} className="flex flex-wrap items-end gap-3">
          <div className="space-y-1.5">
            <label htmlFor="spec-file" className="block text-xs font-medium tracking-wide text-ink-muted uppercase">
              OpenAPI file or Postman collection (.json / .yaml / .yml)
            </label>
            <input
              id="spec-file"
              type="file"
              accept=".json,.yaml,.yml,application/json,application/yaml,text/yaml"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block text-sm text-ink-muted file:mr-3 file:rounded-md file:border file:border-border-strong file:bg-surface file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-ink hover:file:bg-background"
            />
          </div>
          <Button type="submit" disabled={!file || upload.isPending}>
            {upload.isPending ? "Uploading…" : "Upload spec"}
          </Button>
        </form>
        {uploadError ? (
          <p role="alert" className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {uploadError}
          </p>
        ) : null}
        {uploadResult ? (
          <p role="status" className="mt-3 rounded-md border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
            {uploadResult.source_format === "postman" ? "Postman collection imported. " : ""}
            Version {uploadResult.version} uploaded: {uploadResult.endpoints_parsed} endpoints parsed,{" "}
            {uploadResult.test_cases_generated} tests generated, {uploadResult.test_cases_reused} reused
            (diff: +{uploadResult.diff.added} added, −{uploadResult.diff.removed} removed, ~
            {uploadResult.diff.changed} changed).
          </p>
        ) : null}
      </div>

      {specsQuery.isLoading ? (
        <Spinner label="Loading specs" />
      ) : specsQuery.isError ? (
        <ErrorState message="Could not load specs." onRetry={() => void specsQuery.refetch()} />
      ) : specs.length === 0 ? (
        <EmptyState title="No specs uploaded yet" body="Upload an OpenAPI file or Postman collection above to get started." />
      ) : (
        <div className="space-y-3">
          {specs.map((spec) => (
            <div key={spec.id} className="rounded-lg border border-border bg-surface">
              <div className="flex flex-wrap items-center gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{spec.filename}</p>
                  <p className="text-xs text-ink-muted">
                    Version {spec.version} · {spec.endpoints_count} endpoints · {spec.test_cases_count}{" "}
                    tests · {formatDate(spec.created_at)}
                  </p>
                </div>
                {spec.is_latest ? <Badge tone="blue">Latest</Badge> : null}
                <Button
                  variant="secondary"
                  className="ml-auto"
                  onClick={() => setExpandedSpecId(expandedSpecId === spec.id ? null : spec.id)}
                >
                  {expandedSpecId === spec.id ? "Hide details" : "View details"}
                </Button>
              </div>
              {expandedSpecId === spec.id ? (
                <div className="border-t border-border px-4 py-3">
                  {detailQuery.isLoading ? (
                    <Spinner label="Loading spec details" />
                  ) : detailQuery.isError ? (
                    <ErrorState message="Could not load spec details." />
                  ) : detailQuery.data ? (
                    <div className="space-y-3">
                      {detailQuery.data.diff ? (
                        <p className="text-sm text-ink-muted">
                          Changes vs previous version: +
                          {detailQuery.data.diff.added} added, −{detailQuery.data.diff.removed} removed, ~
                          {detailQuery.data.diff.changed} changed.
                        </p>
                      ) : (
                        <p className="text-sm text-ink-muted">First uploaded version — no previous version to diff against.</p>
                      )}
                      <div>
                        <p className="mb-1.5 text-xs font-medium tracking-wide text-ink-muted uppercase">Endpoints</p>
                        {detailQuery.data.endpoints.length === 0 ? (
                          <p className="text-sm text-ink-muted">No endpoints parsed.</p>
                        ) : (
                          <ul className="divide-y divide-border rounded-md border border-border">
                            {detailQuery.data.endpoints.map((ep) => (
                              <li key={`${ep.method}-${ep.path}`} className="flex items-center gap-3 px-3 py-2">
                                <Badge tone="gray">{ep.method.toUpperCase()}</Badge>
                                <span className="font-mono text-xs text-ink">{ep.path}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
