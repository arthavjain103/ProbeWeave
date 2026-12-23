"""Fix suggestions table and finding suggestion columns

Revision ID: 0006_fix_suggestions
Revises: 0005_llm
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0006_fix_suggestions"
down_revision = "0005_llm"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suggestions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("finding_id", sa.Integer(), nullable=True),
        sa.Column("suggestion_type", sa.String(length=50), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("fix_diff", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="proposed"),
        sa.Column("patch_path", sa.String(length=500), nullable=True),
        sa.Column("code_context_hash", sa.String(length=128), nullable=True),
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
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ),
    )
    op.add_column(
        "findings",
        sa.Column("suggestion_status", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("patch_path", sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("findings", "patch_path")
    op.drop_column("findings", "suggestion_status")
    op.drop_table("suggestions")
