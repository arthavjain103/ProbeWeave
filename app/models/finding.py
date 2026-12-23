"""Finding model.

A security finding produced by a security check. Each check first
produces a "candidate"; replay verification promotes it to "confirmed"
only if it reproduces on every replay. Recurring findings across runs
update the same row (by fingerprint) instead of duplicating.

Evidence and reproduction steps must not contain raw credentials or
tokens — they are redacted before storage.

# SECURITY-REVIEW: handles findings that may contain redacted evidence.
"""

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK, UpdatedAt


class Finding(Base):
    """A security finding for a project."""

    __tablename__ = "findings"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id"), nullable=True)
    # OWASP API Security Top 10 category name.
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    # low | medium | high | critical
    severity: Mapped[str] = mapped_column(String(50), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(500), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    # Redacted request + response evidence (no raw credentials/tokens).
    evidence: Mapped[dict | None] = mapped_column(Text, nullable=True)
    reproduction_steps: Mapped[str | None] = mapped_column(Text, nullable=True)
    # candidate | confirmed | unconfirmed | flaky
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="candidate")
    # Dedup fingerprint: category:endpoint:method hash.
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    # LLM-generated root cause explanation (html-escaped)
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Fix suggestion status linked to this finding.
    suggestion_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Path to exported .patch file.
    patch_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    project: Mapped["Project"] = relationship(back_populates="findings")
    suggestions: Mapped[list["Suggestion"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
