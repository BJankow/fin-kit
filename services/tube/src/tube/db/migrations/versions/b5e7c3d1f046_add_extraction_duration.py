"""add extraction duration

Revision ID: b5e7c3d1f046
Revises: d8c4f1a2b905
Create Date: 2026-12-17 06:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b5e7c3d1f046"
down_revision: str | Sequence[str] | None = "d8c4f1a2b905"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "extractions",
        sa.Column(
            "duration_ms",
            sa.Integer(),
            nullable=True,
            comment="How long the model took to read the video; null when unknown, as before it was recorded",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("extractions", "duration_ms")
