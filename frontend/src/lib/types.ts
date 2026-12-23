export interface Session {
  authenticated: boolean;
  csrf_token: string | null;
}

export interface Project {
  id: number;
  name: string;
  base_url: string;
  authorized: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface ProjectDetail extends Project {
  specs_count: number;
  runs_count: number;
  confirmed_findings_count: number;
  suggestions_count: number;
}

export interface SpecSummary {
  id: number;
  project_id: number;
  filename: string;
  version: number;
  parent_spec_id: number | null;
  created_at: string | null;
  is_latest: boolean;
  endpoints_count: number;
  test_cases_count: number;
}

export interface SpecDiffSummary {
  added: number;
  removed: number;
  changed: number;
}

export interface SpecDetail extends SpecSummary {
  endpoints: { method: string; path: string }[];
  diff: SpecDiffSummary | null;
}

export interface SpecUploadResponse {
  spec_id: number;
  project_id: number;
  version: number;
  endpoints_parsed: number;
  test_cases_generated: number;
  test_cases_reused: number;
  diff: SpecDiffSummary;
  source_format: string; // "openapi" | "postman"
}

export interface RunHistoryItem {
  id: number;
  status: string;
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
  avg_response_time_ms: number | null;
  max_response_time_ms: number | null;
  p95_response_time_ms: number | null;
  created_at: string;
}

export interface RunDetail {
  id: number;
  project_id: number;
  project_name: string;
  status: string;
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
  avg_response_time_ms: number | null;
  max_response_time_ms: number | null;
  p95_response_time_ms: number | null;
  created_at: string;
  updated_at: string | null;
}

export interface RunResultItem {
  id: number;
  test_case_id: number;
  category: string;
  description: string;
  method: string;
  endpoint: string;
  classification: string | null;
  passed: boolean;
  expected_status: number;
  actual_status: number | null;
  response_time_ms: number | null;
  error_details: string | null;
  root_cause: string | null;
}

export interface RunCompare {
  run_id: number;
  prev_run_id: number | null;
  comparisons: {
    test_case_id: number;
    description: string;
    category: string;
    classification: string;
    prev_passed: boolean | null;
    curr_passed: boolean;
    prev_response_time_ms: number | null;
    curr_response_time_ms: number | null;
  }[];
}

export interface Finding {
  id: number;
  category: string;
  severity: string;
  endpoint: string;
  method: string;
  status: string;
  fingerprint: string;
  created_at: string;
  suggestion_status: string | null;
}

export interface FindingDetail extends Finding {
  evidence: unknown;
  reproduction_steps: string | null;
  root_cause: string | null;
  run_id: number | null;
  project_id: number | null;
}

export interface Suggestion {
  id: number;
  project_id: number;
  finding_id: number | null;
  suggestion_type: string;
  explanation: string;
  fix_diff: string | null;
  status: string;
  patch_path: string | null;
  code_context_hash: string | null;
  created_at: string;
}

export interface RbacMatrixEntry {
  method: string;
  path: string;
  expected_by_role: Record<string, string>;
  rationale?: string;
}

export interface RbacMatrix {
  roles: string[];
  entries: RbacMatrixEntry[];
}

export interface RbacPlan {
  id: number;
  project_id: number;
  spec_id: number | null;
  role_description: string;
  matrix: RbacMatrix;
  status: string; // proposed | approved | rejected | executed
  llm_model: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface RbacExecuteSummary {
  plan_id: number;
  run_id: number;
  probes_sent: number;
  skipped_unknown: number;
  skipped_missing_identity: number;
  skipped_non_get: number;
  skipped_ownership_single: number;
  candidates: number;
  confirmed: number;
  unconfirmed: number;
  flaky: number;
}

export interface ListResult<T> {
  items: T[];
  total: number;
}
