"""RBAC test plan model (Phase 7).

An LLM-proposed role-permission matrix for a project/spec, reviewed
and approved by a QA engineer before execution. The LLM never confirms
vulnerabilities — it only proposes expected permissions; deterministic
checks + replay verification produce findings.

Matrix JSON shape:
    {
      "roles": ["admin", "manager", "user"],
      "entries": [
        {"method": "DELETE", "path": "/users/{id}",
         "expected_by_role": {"admin": "allow", "manager": "deny", "user": "deny"},
         "rationale": "..."}
      ]
    }
Expected values: allow | deny | own_only | unknown.

# SECURITY-REVIEW: stores QA-supplied role descriptions; never store
credentials in matrix/role_description fields.
"""

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK, UpdatedAt


class RbacTestPlan(Base):
    """A proposed/approved RBAC test plan for a project."""

    __tablename__ = "rbac_test_plans"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    # Spec version the matrix was proposed against (None = latest at proposal time).
    spec_id: Mapped[int | None] = mapped_column(ForeignKey("api_specs.id"), nullable=True)
    # Natural-language role/permission description supplied by QA.
    role_description: Mapped[str] = mapped_column(Text, nullable=False)
    # Proposed role-permission matrix (see module docstring for shape).
    matrix: Mapped[dict] = mapped_column(Text, nullable=False)
    # proposed | approved | rejected | executed
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="proposed")
    # LLM model that proposed the matrix (traceability; may be empty).
    llm_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    project: Mapped["Project"] = relationship(back_populates="rbac_plans")
