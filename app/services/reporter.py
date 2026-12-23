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
    findings: list[dict[str, Any]] | None = None,
    root_causes: dict[str, str] | None = None,
) -> str:
    """Build a complete HTML report string.

    Each result dict should have keys:
        endpoint, method, category, description, expected_status,
        actual_status, passed, response_time_ms, error_details,
        classification (optional: regression classification)

    Each finding dict should have keys:
        category, severity, endpoint, method, status,
        evidence, reproduction_steps

    root_causes maps an identifier (e.g. "test_0", "finding_<fingerprint>")
    to html-escaped root cause text.
    """
    failed_count = failed
    passed_count = passed
    pass_rate = (passed_count / total * 100) if total else 0.0

    spec_changes = spec_changes or {"added": 0, "removed": 0, "changed": 0}
    regression_comparisons = regression_comparisons or []
    findings = findings or []
    root_causes = root_causes or {}

    rows = _build_table_rows(results)
    regression_html = _build_regression_html(regression_comparisons)
    spec_change_html = _build_spec_change_html(spec_changes)
    security_html = _build_security_html(findings)
    root_cause_html = _build_root_cause_html(root_causes)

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
  .finding-table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
  .finding-table th {{
      text-align: left;
      font-size: 0.875rem;
      color: #6b7280;
      border-bottom: 2px solid #e5e7eb;
      padding: 0.5rem;
  }}
  .finding-table td {{
      font-size: 0.875rem;
      border-bottom: 1px solid #e5e7eb;
      padding: 0.5rem;
      vertical-align: top;
  }}
  .severity-critical {{ color: #7f1d1d; }}
  .severity-high {{ color: #b91c1c; }}
  .severity-medium {{ color: #b45309; }}
  .severity-low {{ color: #15803d; }}
  .status-confirmed {{ color: #b91c1c; }}
  .status-unconfirmed {{ color: #b45309; }}
  .status-flaky {{ color: #ca8a04; }}
  .root-cause {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.5rem;
      padding: 1rem;
      margin-top: 1rem;
  }}
  .root-cause h3 {{ margin-top: 0; color: #1e293b; }}
  .root-cause p {{ margin: 0.5rem 0; color: #334155; }}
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
  {security_html}
  {root_cause_html}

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
    newly_failing = [c for c in comparisons if c.get("classification") == "newly failing"]
    newly_fixed = [c for c in comparisons if c.get("classification") == "newly fixed"]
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


def _build_security_html(findings: list[dict[str, Any]]) -> str:
    """Build security findings section of the HTML report.

    Confirmed findings are listed first (by severity), then unconfirmed
    candidates separately. Evidence is redacted (no raw credentials).
    """
    if not findings:
        return ""

    confirmed = [f for f in findings if f.get("status") == "confirmed"]
    unconfirmed = [f for f in findings if f.get("status") in ("unconfirmed", "flaky")]

    if not confirmed and not unconfirmed:
        return ""

    html = "<h2>Security Findings</h2>"

    if confirmed:
        # Group by severity
        sev_order = ["critical", "high", "medium", "low"]
        for sev in sev_order:
            sev_findings = [f for f in confirmed if f.get("severity", "").lower() == sev]
            if not sev_findings:
                continue
            html += f"<h3>Confirmed — {sev.capitalize()} ({len(sev_findings)})</h3>"
            html += '<table class="finding-table"><thead><tr>'
            html += "<th>Category</th><th>Endpoint</th><th>Method</th><th>Status</th>"
            html += "<th>Evidence</th><th>Reproduction</th></tr></thead><tbody>"
            for f in sev_findings:
                evidence = _short_evidence(f.get("evidence", ""))
                html += (
                    f"<tr><td>{f.get('category', '')}</td>"
                    f"<td><span class='mono'>{f.get('method', '')} "
                    f"{f.get('endpoint', '')}</span></td>"
                    f"<td class='severity-{sev}'>{sev}</td>"
                    f"<td class='status-confirmed'>Confirmed</td>"
                    f"<td>{evidence}</td>"
                    f"<td>{_short_text(f.get('reproduction_steps', ''))}</td></tr>"
                )
            html += "</tbody></table>"

    if unconfirmed:
        html += "<h3>Unconfirmed Candidates</h3>"
        html += '<table class="finding-table"><thead><tr>'
        html += "<th>Category</th><th>Endpoint</th><th>Method</th><th>Status</th>"
        html += "<th>Evidence</th></tr></thead><tbody>"
        for f in unconfirmed:
            evidence = _short_evidence(f.get("evidence", ""))
            status_class = "status-flaky" if f.get("status") == "flaky" else "status-unconfirmed"
            sev_val = f.get("severity", "medium").lower()
            html += (
                f"<tr><td>{f.get('category', '')}</td>"
                f"<td><span class='mono'>{f.get('method', '')} "
                f"{f.get('endpoint', '')}</span></td>"
                f"<td class='severity-{sev_val}'>{f.get('severity', '')}</td>"
                f"<td class='{status_class}'>{f.get('status', '')}</td>"
                f"<td>{evidence}</td></tr>"
            )
        html += "</tbody></table>"
        html += (
            "<p><em>Unconfirmed candidates did not reproduce on every replay "
            "and are not treated as confirmed findings.</em></p>"
        )

    return html


def _short_evidence(evidence: str) -> str:
    """Truncate evidence for display (already redacted)."""
    if not evidence:
        return "—"
    return evidence[:200] + ("…" if len(evidence) > 200 else "")


def _short_text(text: str) -> str:
    """Truncate reproduction steps for display."""
    if not text:
        return "—"
    return text[:150] + ("…" if len(text) > 150 else "")


def _build_root_cause_html(root_causes: dict[str, str]) -> str:
    """Build root cause section of the HTML report.

    All root cause text is html-escaped before storage (in root_cause.py),
    so it is safe to render directly. Failures here never break the report.
    """
    if not root_causes:
        return ""

    html = "<h2>Root Cause Analysis</h2>"
    html += '<div class="root-cause">'

    for key, cause in root_causes.items():
        label = key.replace("_", " ").title()
        html += f"<h3>{label}</h3>"
        html += f"<p>{cause}</p>"

    html += "</div>"
    return html

