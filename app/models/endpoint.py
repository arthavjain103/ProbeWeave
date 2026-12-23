"""Endpoint model (parsed from an OpenAPI spec)."""

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK, UpdatedAt


class Endpoint(Base):
    """A single API endpoint parsed from an OpenAPI spec."""

    __tablename__ = "endpoints"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    spec_id: Mapped[int] = mapped_column(ForeignKey("api_specs.id"), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    # parameters: list of {name, location, required, schema, ...}
    parameters: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    # request_body_schema: JSON schema for the request body
    request_body_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # response_schemas: dict of {status_code: schema}
    response_schemas: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # expected_status_codes: list of expected status codes
    expected_status_codes: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    # security: OpenAPI security requirements for this operation
    # (e.g. [{"BearerAuth": []}]); None means no requirement declared.
    security: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    project: Mapped["Project"] = relationship(back_populates="endpoints")
    spec: Mapped["ApiSpec"] = relationship(back_populates="endpoints")
    test_cases: Mapped[list["TestCase"]] = relationship(
        back_populates="endpoint", cascade="all, delete-orphan"
    )
