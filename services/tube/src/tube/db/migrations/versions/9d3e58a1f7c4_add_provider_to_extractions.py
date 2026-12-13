"""add provider to extractions

Revision ID: 9d3e58a1f7c4
Revises: b41f7d20c5aa
Create Date: 2026-12-13 05:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9d3e58a1f7c4"
down_revision: str | Sequence[str] | None = "b41f7d20c5aa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # the default only fills existing rows: until now Claude was the only provider
    op.add_column(
        "extractions",
        sa.Column(
            "provider",
            sa.String(),
            server_default="claude",
            nullable=False,
            comment="Who ran the model: claude, openai, ...",
        ),
    )
    op.alter_column("extractions", "provider", server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("extractions", "provider")
