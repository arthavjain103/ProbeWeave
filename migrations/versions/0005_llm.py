"""LLM: add root_cause columns to run_results and findings

Revision ID: 0005_llm
Revises: 0004_security
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005_llm"
down_revision = "0004_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "run_results",
        sa.Column("root_cause", sa.Text(), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("root_cause", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("run_results", "root_cause")
    op.drop_column("findings", "root_cause")
