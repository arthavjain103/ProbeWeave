"""Fix suggestion generation via LLM gateway.

Generates plain-English explanation and unified diff fix for confirmed
security findings. Always behind the llm_enabled flag. Takes redacted
evidence only — never raw credentials or tokens. LLM never decides
finding confirmation or severity.

# SECURITY-REVIEW: handles LLM calls and redacted evidence/code context.
"""

import html
import logging
from typing import Any

from app.core.config import get_settings
from app.core.llm_gateway import LLMGateway, redact_text

logger = logging.getLogger("api_sentinel.fix_suggestion")

FIX_SUGGESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "explanation": {"type": "string"},
        "fix_diff": {"type": "string"},
    },
    "required": ["explanation", "fix_diff"],
}


def _build_fix_suggestion_prompt(
    category: str,
    severity: str,
    endpoint: str,
    method: str,
    evidence: str,
    reproduction_steps: str,
    code_context: str,
) -> str:
    """Build the fix suggestion prompt. Evidence and code context are
    redacted data only — never raw credentials or tokens."""
    return (
        f"You are a senior application security engineer. Analyze the "
        f"following API security finding and provide:\n"
        f"1. A plain-English explanation of the root cause\n"
        f"2. A unified diff code fix\n\n"
        f"Category: {category}\n"
        f"Severity: {severity}\n"
        f"Endpoint: {method} {endpoint}\n"
        f"Evidence (redacted): {evidence}\n"
        f"Reproduction steps: {reproduction_steps}\n"
        f"Code context (redacted): {code_context}\n\n"
        f"CRITICAL RULES:\n"
        f"- You are NOT to confirm or deny this finding — it has already "
        f"been confirmed by replay verification.\n"
        f"- You are NOT to assign or change severity.\n"
        f"- Respond with JSON only.\n"
        f"Fields: explanation (string, required), fix_diff (string, "
        f"required - a valid unified diff)."
    )


class FixSuggestionService:
    """Generates fix suggestions for confirmed security findings."""

    def __init__(self, gateway: LLMGateway):
        self.gateway = gateway

    async def generate_suggestion(
        self,
        finding_id: int,
        category: str,
        severity: str,
        endpoint: str,
        method: str,
        evidence: str,
        reproduction_steps: str,
        code_context: str,
    ) -> dict[str, Any] | None:
        """Generate a fix suggestion for a confirmed finding.

        Returns a dict with keys:
            suggestion_type: str
            explanation: str
            fix_diff: str

        Returns None if LLM is disabled or generation fails.
        """
        settings = get_settings()
        if not settings.llm_enabled:
            return None

        try:
            result = await self.gateway.complete(
                system_prompt=(
                    "You are a senior application security engineer. "
                    "Respond with JSON only. You do not confirm findings "
                    "or assign severity — those are determined by replay "
                    "verification, not by you."
                ),
                user_prompt=_build_fix_suggestion_prompt(
                    category,
                    severity,
                    endpoint,
                    method,
                    redact_text(evidence),
                    redact_text(reproduction_steps),
                    redact_text(code_context),
                ),
                schema=FIX_SUGGESTION_SCHEMA,
                timeout=float(settings.llm_timeout),
                max_retries=settings.llm_max_retries,
            )
            parsed = result.get("parsed")
            if parsed and isinstance(parsed, dict):
                explanation = parsed.get("explanation", "")
                fix_diff = parsed.get("fix_diff", "")
                if explanation and fix_diff:
                    # Redact any credentials that might have leaked into
                    # the LLM output
                    explanation = redact_text(explanation)
                    fix_diff = redact_text(fix_diff)
                    # HTML-escape for safe storage
                    explanation = html.escape(explanation)
                    return {
                        "suggestion_type": "fix",
                        "explanation": explanation,
                        "fix_diff": fix_diff,
                    }
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "Fix suggestion generation failed for finding %s: %s",
                finding_id,
                exc,
            )
        return None
