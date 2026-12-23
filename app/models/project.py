"""Project model."""

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK, UpdatedAt


class Project(Base):
    """A project groups specs, endpoints, test cases and runs."""

    __tablename__ = "projects"

    id: Mapped[IntPK]
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    # Must be True before security checks may run against this project.
    authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    owner: Mapped["User | None"] = relationship(back_populates="projects")
    specs: Mapped[list["ApiSpec"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    endpoints: Mapped[list["Endpoint"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    test_cases: Mapped[list["TestCase"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    runs: Mapped[list["Run"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    identities: Mapped[list["TestIdentity"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    suggestions: Mapped[list["Suggestion"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    rbac_plans: Mapped[list["RbacTestPlan"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
