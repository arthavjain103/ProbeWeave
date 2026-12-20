"""HTML report builder.

Assembles a simple HTML report from run results stored in PostgreSQL.
"""

from typing import Any


def build_html_report(
    project_name: str,
    run_id: int,
    run_created_at: str,
    total: int,
    passed: int,
    failed: int,
    avg_response_time_ms: float | None,
    max_response_time_ms: float | None,
    p95_response_time_ms: float | None,
    results: list[dict[str, Any]],
    spec_changes: dict[str, int] | None = None,
    regression_comparisons: list[dict[str, Any]] | None = None,
) -> str:
    """Build a complete HTML report string.

    Each result dict should have keys:
        endpoint, method, category, description, expected_status,
        actual_status, passed, response_time_ms, error_details,
        classification (optional: regression classification)
    """
    failed_count = failed
    passed_count = passed
    pass_rate = (passed_count / total * 100) if total else 0.0

    spec_changes = spec_changes or {"added": 0, "removed": 0, "changed": 0}
    regression_comparisons = regression_comparisons or []

    rows = _build_table_rows(results)
    regression_html = _build_regression_html(regression_comparisons)
    spec_change_html = _build_spec_change_html(spec_changes)

    # Spec change summary
    spec_change_html = ""
    if spec_changes and any(spec_changes.values()):
        spec_change_html = "<h2>Spec Changes</h2><ul>"
        if spec_changes.get("added", 0) > 0:
            spec_change_html += f"<li>Endpoints added: {spec_changes['added']}</li>"
        if spec_changes.get("removed", 0) > 0:
            spec_change_html += f"<li>Endpoints removed: {spec_changes['removed']}</li>"
        if spec_changes.get("changed", 0) > 0:
            spec_change_html += f"<li>Endpoints changed: {spec_changes['changed']}</li>"
        spec_change_html += "</ul>"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>API Sentinel — Run #{run_id} Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem; color: #1f2937; }}
  h1 {{ font-size: 1.5rem; margin-bottom: 0.5rem; }}
  h2 {{ font-size: 1.25rem; margin-top: 2rem; }}
  h3 {{ font-size: 1rem; margin-top: 1rem; }}
  .summary {{ display: flex; gap: 1rem; margin-bottom: 1.5rem; }}
  .card {{ border: 1px solid #e5e7eb; border-radius: 0.5rem; padding: 1rem; flex: 1; }}
  .card .value {{ font-size: 1.75rem; font-weight: 700; }}
  .card .label {{ font-size: 0.875rem; color: #6b7280; }}
  .pass {{ color: #15803d; }}
  .fail {{ color: #b91c1c; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
  th {{
      text-align: left;
      font-size: 0.875rem;
      color: #6b7280;
      border-bottom: 2px solid #e5e7eb;
      padding: 0.5rem;
  }}
  td {{
      font-size: 0.875rem;
      border-bottom: 1px solid #e5e7eb;
      padding: 0.5rem;
      vertical-align: top;
  }}
  tr:nth-child(even) {{ background: #f9fafb; }}
  .badge {{
      display: inline-block;
      padding: 0.125rem 0.5rem;
      border-radius: 9999px;
      font-size: 0.75rem;
      font-weight: 600;
  }}
  .badge-pass {{ background: #dcfce7; color: #15803d; }}
  .badge-fail {{ background: #fee2e2; color: #b91c1c; }}
  .error {{ color: #b91c1c; font-size: 0.8rem; max-width: 400px; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; }}
  a {{ color: #2563eb; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  ul {{ margin: 0.5rem 0; padding-left: 1.5rem; }}
  li {{ margin: 0.25rem 0; }}
</style>
</head>
<body>
  <h1>API Sentinel — Test Report</h1>
  <p><strong>Project:</strong> {project_name} &nbsp;|&nbsp;
     <strong>Run:</strong> #{run_id} &nbsp;|&nbsp;
     <strong>Time:</strong> {run_created_at}</p>

  <div class="summary">
    <div class="card">
      <div class="value">{total}</div>
      <div class="label">Total tests</div>
    </div>
    <div class="card">
      <div class="value pass">{passed_count}</div>
      <div class="label">Passed</div>
    </div>
    <div class="card">
      <div class="value fail">{failed_count}</div>
      <div class="label">Failed</div>
    </div>
    <div class="card">
      <div class="value">{pass_rate:.1f}%</div>
      <div class="label">Pass rate</div>
    </div>
    <div class="card">
      <div class="value">{_fmt(avg_response_time_ms)} ms</div>
      <div class="label">Avg response time</div>
    </div>
    <div class="card">
      <div class="value">{_fmt(max_response_time_ms)} ms</div>
      <div class="label">Max response time</div>
    </div>
    <div class="card">
      <div class="value">{_fmt(p95_response_time_ms)} ms</div>
      <div class="label">P95 response time</div>
    </div>
  </div>

  {spec_change_html}
  {regression_html}

  <table>
    <thead>
      <tr>
        <th>Endpoint</th>
        <th>Method</th>
        <th>Category</th>
        <th>Description</th>
        <th>Expected</th>
        <th>Actual</th>
        <th>Result</th>
        <th>Response time</th>
        <th>Error details</th>
      </tr>
    </thead>
    <tbody>
      {rows}
    </tbody>
  </table>

  <p style="margin-top: 2rem; font-size: 0.875rem; color: #6b7280;">
    Generated by API Sentinel &middot; <a href="/health">/health</a>
  </p>
</body>
</html>
"""
    return html


def _fmt(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}"


def _build_table_rows(results: list[dict[str, Any]]) -> str:
    rows = ""
    for r in results:
        status_class = "pass" if r.get("passed") else "fail"
        error = r.get("error_details") or ""
        badge_html = (
            f'<span class="badge badge-{status_class}">'
            f"{'PASS' if r.get('passed') else 'FAIL'}</span>"
        )
        rows += f"""
      <tr>
        <td><span class="mono">{r.get("method", "")} {r.get("endpoint", "")}</span></td>
        <td>{r.get("method", "")}</td>
        <td>{r.get("category", "")}</td>
        <td>{r.get("description", "")}</td>
        <td>{r.get("expected_status", "")}</td>
        <td>{r.get("actual_status", "—")}</td>
        <td>{badge_html}</td>
        <td>{_fmt(r.get("response_time_ms"))} ms</td>
        <td><span class="error">{error}</span></td>
      </tr>
        """
    return rows


def _build_regression_html(
    comparisons: list[dict[str, Any]],
) -> str:
    newly_failing = [
        c for c in comparisons if c.get("classification") == "newly failing"
    ]
    newly_fixed = [
        c for c in comparisons if c.get("classification") == "newly fixed"
    ]
    flaky = [c for c in comparisons if c.get("classification") == "flaky"]

    if not newly_failing and not newly_fixed and not flaky:
        return ""

    html = "<h2>Regression</h2>"
    if newly_failing:
        html += "<h3>Newly Failing</h3><ul>"
        for c in newly_failing:
            html += f"<li>{c['description']} (was passing, now failing)</li>"
        html += "</ul>"
    if newly_fixed:
        html += "<h3>Newly Fixed</h3><ul>"
        for c in newly_fixed:
            html += f"<li>{c['description']} (was failing, now passing)</li>"
        html += "</ul>"
    if flaky:
        html += "<h3>Flaky</h3><ul>"
        for c in flaky:
            html += f"<li>{c['description']} (flaky — flipped on retry)</li>"
        html += "</ul>"
    return html


def _build_spec_change_html(spec_changes: dict[str, int]) -> str:
    if not spec_changes or not any(spec_changes.values()):
        return ""
    html = "<h2>Spec Changes</h2><ul>"
    if spec_changes.get("added", 0) > 0:
        html += f"<li>Endpoints added: {spec_changes['added']}</li>"
    if spec_changes.get("removed", 0) > 0:
        html += f"<li>Endpoints removed: {spec_changes['removed']}</li>"
    if spec_changes.get("changed", 0) > 0:
        html += f"<li>Endpoints changed: {spec_changes['changed']}</li>"
    html += "</ul>"
    return html

