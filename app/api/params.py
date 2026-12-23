"""Shared pagination and sorting helpers for list endpoints.

Pagination is opt-in per request: when ``limit`` is omitted, endpoints
return the full (filtered/sorted) list, preserving Phase 1-5 behavior.
When supplied, results are sliced and ``X-Total-Count`` is set.
"""

from typing import Any

from fastapi import HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


class PaginationParams:
    """Reusable limit/offset query params (validated by FastAPI)."""

    def __init__(
        self,
        limit: int | None = Query(default=None, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> None:
        self.limit = limit
        self.offset = offset


async def count_total(session: AsyncSession, stmt: Any) -> int:
    """Count rows for a select statement (ignoring limit/offset)."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    result = await session.execute(count_stmt)
    return int(result.scalar_one())


def apply_pagination(stmt: Any, pagination: PaginationParams) -> Any:
    """Apply limit/offset only when a limit was supplied."""
    if pagination.limit is None:
        return stmt
    return stmt.limit(pagination.limit).offset(pagination.offset)


def set_total_count(response: Response, total: int) -> None:
    response.headers["X-Total-Count"] = str(total)


def validate_sort(sort: str | None, allowed: set[str], default: str) -> str:
    """Validate a sort field against an allowlist; 422 on unknown fields."""
    value = (sort or default).strip()
    if value not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid sort field '{value}'. Allowed: {', '.join(sorted(allowed))}",
        )
    return value
