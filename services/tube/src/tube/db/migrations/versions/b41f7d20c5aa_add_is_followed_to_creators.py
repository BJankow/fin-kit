"""add is_followed to creators

Revision ID: b41f7d20c5aa
Revises: e7b0312c9e86
Create Date: 2026-12-13 05:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b41f7d20c5aa"
down_revision: str | Sequence[str] | None = "e7b0312c9e86"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # the default only fills existing rows: until now every stored channel was a followed one
    op.add_column(
        "creators",
        sa.Column(
            "is_followed",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
            comment="False once removed; its videos and results stay",
        ),
    )
    op.alter_column("creators", "is_followed", server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("creators", "is_followed")
