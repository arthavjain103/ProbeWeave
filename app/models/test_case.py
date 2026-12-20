"""Test case model (generated from an endpoint)."""

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK, UpdatedAt


class TestCase(Base):
    """A generated test case for an endpoint."""

    __tablename__ = "test_cases"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    endpoint_id: Mapped[int] = mapped_column(ForeignKey("endpoints.id"), nullable=False)
    # category: positive | negative | response_check | boundary (Phase 2)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    # request_data: the request to send (method, path, params, body)
    request_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    # expected_status: expected HTTP status code
    expected_status: Mapped[int] = mapped_column(Integer, nullable=False)
    # expected_schema: expected response JSON schema
    expected_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # reusable: True if this test case can be reused across spec versions
    reusable: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    project: Mapped["Project"] = relationship(back_populates="test_cases")
    endpoint: Mapped["Endpoint"] = relationship(back_populates="test_cases")
    results: Mapped[list["RunResult"]] = relationship(
        back_populates="test_case", cascade="all, delete-orphan"
    )
