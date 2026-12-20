"""Add classification to run_results

Add a classification column to run_results for regression comparison
(still passing, still failing, newly failing, newly fixed, new, removed, flaky).

Revision ID: 0003_run_result_classification
Revises: 0002_spec_versions
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0003_run_result_classification"
down_revision = "0002_spec_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "run_results",
        sa.Column("classification", sa.String(length=50), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("run_results", "classification")
