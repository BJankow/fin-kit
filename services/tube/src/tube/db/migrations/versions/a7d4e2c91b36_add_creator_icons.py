"""add creator icons

Revision ID: a7d4e2c91b36
Revises: f3a91c7d2e58
Create Date: 2026-12-16 03:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d4e2c91b36"
down_revision: str | Sequence[str] | None = "f3a91c7d2e58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "creators",
        sa.Column(
            "icon_url", sa.String(), nullable=True, comment="The channel's picture on YouTube; null until fetched"
        ),
    )
    op.add_column(
        "creators",
        sa.Column(
            "icon_checked_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When icon_url was last looked up; it changes when the channel changes it",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("creators", "icon_checked_at")
    op.drop_column("creators", "icon_url")
