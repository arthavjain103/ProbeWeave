"""Test identity model.

A named test identity (e.g. "user_a", "user_b", "admin") with an auth
header or bearer token. The credential is encrypted at rest and never
returned in API responses or included in reports.

# SECURITY-REVIEW: handles credentials (encrypted at rest).
"""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IntPK


class TestIdentity(Base):
    """A named test identity used by security checks."""

    __tablename__ = "test_identities"

    id: Mapped[IntPK]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # bearer | api_key_header | api_key_query
    auth_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # Encrypted credential value (Fernet). Never logged or returned.
    credential_encrypted: Mapped[str] = mapped_column(String(1000), nullable=False)
    created_at: Mapped[CreatedAt]

    project: Mapped["Project"] = relationship(back_populates="identities")
