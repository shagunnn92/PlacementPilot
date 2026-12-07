"""Persist match outcomes and evidence details for each analysis."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_persist_analysis_reports"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Temporary defaults allow existing rows to survive this additive migration.
    op.add_column("job_analyses", sa.Column("score", sa.Integer(), server_default="0", nullable=False))
    op.add_column("job_analyses", sa.Column("supported_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("job_analyses", sa.Column("total_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("requirements", sa.Column("status", sa.String(length=32), server_default="no_evidence", nullable=False))
    op.add_column("requirements", sa.Column("quote", sa.Text(), nullable=True))
    op.add_column("requirements", sa.Column("source_filename", sa.String(length=255), nullable=True))
    op.add_column("requirements", sa.Column("similarity", sa.Float(), nullable=True))
    op.alter_column("job_analyses", "score", server_default=None)
    op.alter_column("job_analyses", "supported_count", server_default=None)
    op.alter_column("job_analyses", "total_count", server_default=None)
    op.alter_column("requirements", "status", server_default=None)


def downgrade() -> None:
    op.drop_column("requirements", "similarity")
    op.drop_column("requirements", "source_filename")
    op.drop_column("requirements", "quote")
    op.drop_column("requirements", "status")
    op.drop_column("job_analyses", "total_count")
    op.drop_column("job_analyses", "supported_count")
    op.drop_column("job_analyses", "score")
