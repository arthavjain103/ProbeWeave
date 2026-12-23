"""Run result model (result of a single test case in a run)."""

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK


class RunResult(Base):
    """The result of executing one test case in one run."""

    __tablename__ = "run_results"

    id: Mapped[IntPK]
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), nullable=False)
    test_case_id: Mapped[int] = mapped_column(ForeignKey("test_cases.id"), nullable=False)
    # category copied from test case for convenience
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    # regression classification: still passing, still failing, newly failing,
    # newly fixed, new, removed, flaky
    classification: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # pass/fail
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # expected vs actual
    expected_status: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expected_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    actual_body: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # timing and error
    response_time_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_details: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # LLM-generated root cause explanation (html-escaped)
    root_cause: Mapped[str | None] = mapped_column(String(4000), nullable=True)
    created_at: Mapped[CreatedAt]

    run: Mapped["Run"] = relationship(back_populates="results")
    test_case: Mapped["TestCase"] = relationship(back_populates="results")
