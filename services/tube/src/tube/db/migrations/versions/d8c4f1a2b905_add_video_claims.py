"""add video claims

Revision ID: d8c4f1a2b905
Revises: a7d4e2c91b36
Create Date: 2026-12-17 05:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d8c4f1a2b905"
down_revision: str | Sequence[str] | None = "a7d4e2c91b36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "videos",
        sa.Column(
            "claimed_by",
            sa.String(),
            nullable=True,
            comment="Windmill job processing the video now; null when none",
        ),
    )
    op.add_column(
        "videos",
        sa.Column(
            "claimed_until",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the claim lapses, so a crashed job frees its video",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("videos", "claimed_until")
    op.drop_column("videos", "claimed_by")
