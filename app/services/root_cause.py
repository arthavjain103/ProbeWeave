"""Root cause analysis for security findings and failed tests.

Uses an LLM to generate human-readable root cause explanations.
Always behind a flag (llm_root_cause). Takes redacted evidence only —
never raw credentials or tokens.

# SECURITY-REVIEW: handles LLM calls and redacted evidence.
"""

import html
import logging

from app.core.config import get_settings
from app.core.llm_gateway import LLMGateway

logger = logging.getLogger("api_sentinel.root_cause")

ROOT_CAUSE_SCHEMA = {
    "type": "object",
    "properties": {
        "root_cause": {"type": "string"},
        "likely_cause": {"type": "string"},
        "remediation": {"type": "string"},
    },
    "required": ["root_cause"],
}


def _build_root_cause_prompt(
    category: str,
    severity: str,
    endpoint: str,
    method: str,
    evidence: str,
    reproduction_steps: str,
) -> str:
    """Build the root cause prompt. Evidence is redacted data only."""
    return (
        f"You are a security analyst. Analyze the following API security finding "
        f"and provide a root cause explanation.\n\n"
        f"Category: {category}\n"
        f"Severity: {severity}\n"
        f"Endpoint: {method} {endpoint}\n"
        f"Evidence (redacted): {evidence}\n"
        f"Reproduction steps: {reproduction_steps}\n\n"
        f"Respond with JSON only. Fields: root_cause (string, required), "
        f"likely_cause (string, optional), remediation (string, optional)."
    )


def _build_test_root_cause_prompt(
    description: str,
    category: str,
    expected_status: int,
    actual_status: int | None,
    error_details: str | None,
) -> str:
    """Build the root cause prompt for a failed test."""
    return (
        f"You are a QA analyst. Analyze the following failed API test and "
        f"provide a root cause explanation.\n\n"
        f"Test: {description}\n"
        f"Category: {category}\n"
        f"Expected status: {expected_status}\n"
        f"Actual status: {actual_status}\n"
        f"Error details: {error_details}\n\n"
        f"Respond with JSON only. Fields: root_cause (string, required), "
        f"likely_cause (string, optional), remediation (string, optional)."
    )


async def generate_root_cause_for_finding(
    gateway: LLMGateway,
    category: str,
    severity: str,
    endpoint: str,
    method: str,
    evidence: str,
    reproduction_steps: str,
) -> str | None:
    """Generate root cause for a security finding. Returns None on failure."""
    settings = get_settings()
    if not settings.llm_root_cause:
        return None

    try:
        result = await gateway.complete(
            system_prompt="You are a security analyst. Respond with JSON only.",
            user_prompt=_build_root_cause_prompt(
                category, severity, endpoint, method, evidence, reproduction_steps
            ),
            schema=ROOT_CAUSE_SCHEMA,
            timeout=float(settings.llm_timeout),
            max_retries=settings.llm_max_retries,
        )
        parsed = result.get("parsed")
        if parsed and isinstance(parsed, dict):
            root_cause = parsed.get("root_cause", "")
            if root_cause:
                return html.escape(str(root_cause))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Root cause generation failed for finding: %s", exc)
    return None


async def generate_root_cause_for_test(
    gateway: LLMGateway,
    description: str,
    category: str,
    expected_status: int,
    actual_status: int | None,
    error_details: str | None,
) -> str | None:
    """Generate root cause for a failed test. Returns None on failure."""
    settings = get_settings()
    if not settings.llm_root_cause:
        return None

    try:
        result = await gateway.complete(
            system_prompt="You are a QA analyst. Respond with JSON only.",
            user_prompt=_build_test_root_cause_prompt(
                description, category, expected_status, actual_status, error_details or ""
            ),
            schema=ROOT_CAUSE_SCHEMA,
            timeout=float(settings.llm_timeout),
            max_retries=settings.llm_max_retries,
        )
        parsed = result.get("parsed")
        if parsed and isinstance(parsed, dict):
            root_cause = parsed.get("root_cause", "")
            if root_cause:
                return html.escape(str(root_cause))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Root cause generation failed for test: %s", exc)
    return None
