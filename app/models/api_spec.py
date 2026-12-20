"""API spec model (raw uploaded OpenAPI document)."""

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK


class ApiSpec(Base):
    """An uploaded OpenAPI spec belonging to a project."""

    __tablename__ = "api_specs"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Version number (1 for first upload, increments on each new version)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Parent spec version this was diffed against (None for first version)
    parent_spec_id: Mapped[int | None] = mapped_column(ForeignKey("api_specs.id"), nullable=True)
    created_at: Mapped[CreatedAt]

    project: Mapped["Project"] = relationship(back_populates="specs")
    endpoints: Mapped[list["Endpoint"]] = relationship(
        back_populates="spec", cascade="all, delete-orphan"
    )
