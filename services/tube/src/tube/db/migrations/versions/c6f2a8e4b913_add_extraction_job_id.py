"""add extraction job id

Revision ID: c6f2a8e4b913
Revises: b5e7c3d1f046
Create Date: 2026-12-17 07:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c6f2a8e4b913"
down_revision: str | Sequence[str] | None = "b5e7c3d1f046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "extractions",
        sa.Column(
            "job_id",
            sa.String(),
            nullable=True,
            comment="Windmill run that saved the reading; null when unknown, as before it was recorded",
        ),
    )
    op.create_index("ix_extractions_job_id", "extractions", ["job_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_extractions_job_id", table_name="extractions")
    op.drop_column("extractions", "job_id")
