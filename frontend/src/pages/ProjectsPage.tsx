import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { Badge, Button, EmptyState, ErrorState, Input, Label, Modal, PageHeader, Select, Spinner } from "../components/ui";
import { useCreateProject, useProjects } from "../hooks/useProjects";
import { useProjectContext } from "../context/ProjectContext";
import { ApiError } from "../lib/api";
import { formatDate } from "../lib/format";

export function ProjectsPage() {
  const navigate = useNavigate();
  const { setSelectedProjectId } = useProjectContext();
  const [search, setSearch] = useState("");
  const [authorizedFilter, setAuthorizedFilter] = useState<string>("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const projectsQuery = useProjects({
    search: search || undefined,
    authorized: authorizedFilter === "" ? null : authorizedFilter === "true",
  });
  const createProject = useCreateProject();
  const projects = projectsQuery.data?.items ?? [];

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    try {
      const created = await createProject.mutateAsync({
        name: name.trim(),
        base_url: baseUrl.trim(),
        authorized,
      });
      setSelectedProjectId(created.id);
      setDialogOpen(false);
      setName("");
      setBaseUrl("");
      setAuthorized(false);
      navigate("/specs");
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Could not create the project. Please try again.",
      );
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Projects"
        description="Projects group specs, test runs, findings, and fix suggestions."
        actions={<Button onClick={() => setDialogOpen(true)}>New project</Button>}
      />

      <div className="flex flex-wrap items-end gap-3">
        <div className="w-64 space-y-1.5">
          <Label htmlFor="project-search">Search</Label>
          <Input
            id="project-search"
            placeholder="Filter by name…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="authorized-filter">Authorization</Label>
          <Select
            id="authorized-filter"
            value={authorizedFilter}
            onChange={(e) => setAuthorizedFilter(e.target.value)}
          >
            <option value="">All</option>
            <option value="true">Authorized</option>
            <option value="false">Not authorized</option>
          </Select>
        </div>
      </div>

      {projectsQuery.isLoading ? (
        <Spinner label="Loading projects" />
      ) : projectsQuery.isError ? (
        <ErrorState
          message="Could not load projects."
          onRetry={() => void projectsQuery.refetch()}
        />
      ) : projects.length === 0 ? (
        <EmptyState
          title="No projects yet"
          body="Create your first project to upload a spec and start testing."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-border text-xs tracking-wide text-ink-muted uppercase">
                <th className="px-4 py-2.5 font-medium">Name</th>
                <th className="px-4 py-2.5 font-medium">Base URL</th>
                <th className="px-4 py-2.5 font-medium">Authorization</th>
                <th className="px-4 py-2.5 font-medium">Created</th>
                <th className="px-4 py-2.5 font-medium" aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {projects.map((project) => (
                <tr key={project.id} className="border-b border-border last:border-0 hover:bg-background">
                  <td className="px-4 py-2.5 font-medium text-ink">{project.name}</td>
                  <td className="max-w-xs truncate px-4 py-2.5 font-mono text-xs text-ink-muted">
                    {project.base_url}
                  </td>
                  <td className="px-4 py-2.5">
                    {project.authorized ? (
                      <Badge tone="green">Authorized</Badge>
                    ) : (
                      <Badge tone="gray">Not authorized</Badge>
                    )}
                  </td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-ink-muted">
                    {formatDate(project.created_at)}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setSelectedProjectId(project.id);
                        navigate("/specs");
                      }}
                    >
                      Open
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={dialogOpen} title="New project" onClose={() => setDialogOpen(false)}>
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="project-name">Name</Label>
            <Input
              id="project-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="My API"
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="project-base-url">Base URL</Label>
            <Input
              id="project-base-url"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="http://localhost:8001"
              required
            />
            <p className="text-xs text-ink-faint">
              Must be on the backend host allowlist (localhost by default).
            </p>
          </div>
          <label className="flex items-center gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={authorized}
              onChange={(e) => setAuthorized(e.target.checked)}
              className="h-4 w-4 rounded border-border-strong accent-blue-600"
            />
            Authorize security scans for this project
          </label>
          {formError ? (
            <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {formError}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setDialogOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createProject.isPending}>
              {createProject.isPending ? "Creating…" : "Create project"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
