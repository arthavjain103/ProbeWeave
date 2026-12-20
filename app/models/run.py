"""Run model (a test execution)."""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK, UpdatedAt


class Run(Base):
    """A single test run against a project."""

    __tablename__ = "runs"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="running")
    # summary counters
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # timing stats
    avg_response_time_ms: Mapped[float | None] = mapped_column(nullable=True)
    max_response_time_ms: Mapped[float | None] = mapped_column(nullable=True)
    p95_response_time_ms: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    project: Mapped["Project"] = relationship(back_populates="runs")
    results: Mapped[list["RunResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
