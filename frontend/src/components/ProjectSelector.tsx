import { useProjectContext } from "../context/ProjectContext";
import { Select } from "./ui";

export function ProjectSelector({ label = "Project" }: { label?: string }) {
  const { projects, selectedProjectId, setSelectedProjectId, isLoading } = useProjectContext();

  return (
    <div className="flex items-center gap-2">
      <label htmlFor="project-selector" className="text-xs font-medium tracking-wide text-ink-muted uppercase">
        {label}
      </label>
      <Select
        id="project-selector"
        value={selectedProjectId ?? ""}
        disabled={isLoading || projects.length === 0}
        onChange={(e) => setSelectedProjectId(e.target.value ? Number(e.target.value) : null)}
        className="max-w-64"
      >
        {projects.length === 0 ? (
          <option value="">No projects</option>
        ) : (
          projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))
        )}
      </Select>
    </div>
  );
}

export function NoProjectSelected() {
  return (
    <div className="rounded-lg border border-dashed border-border-strong bg-surface px-6 py-10 text-center">
      <p className="text-sm font-medium text-ink">No project selected</p>
      <p className="mt-1 text-sm text-ink-muted">
        Create a project first, then come back here.
      </p>
    </div>
  );
}
