"""Add version tracking to api_specs

Add version and parent_spec_id columns to api_specs for spec versioning
and change detection.

Revision ID: 0002_spec_versions
Revises: 0001_initial
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0002_spec_versions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "api_specs",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "api_specs",
        sa.Column(
            "parent_spec_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_api_specs_parent_spec_id",
        "api_specs",
        "api_specs",
        ["parent_spec_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_api_specs_parent_spec_id", "api_specs", type_="foreignkey"
    )
    op.drop_column("api_specs", "parent_spec_id")
    op.drop_column("api_specs", "version")
