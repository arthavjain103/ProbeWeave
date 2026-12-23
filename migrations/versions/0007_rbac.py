"""RBAC test plans table and endpoint security requirements

Revision ID: 0007_rbac
Revises: 0006_fix_suggestions
Create Date: 2026-12-23
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0007_rbac"
down_revision = "0006_fix_suggestions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rbac_test_plans",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("spec_id", sa.Integer(), nullable=True),
        sa.Column("role_description", sa.Text(), nullable=False),
        sa.Column("matrix", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="proposed"),
        sa.Column("llm_model", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ),
        sa.ForeignKeyConstraint(["spec_id"], ["api_specs.id"], ),
    )
    op.add_column(
        "endpoints",
        sa.Column("security", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("endpoints", "security")
    op.drop_table("rbac_test_plans")
