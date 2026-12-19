"""add lookups

Revision ID: b095a23d24ca
Revises: ffc720fe983b
Create Date: 2026-12-19 06:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b095a23d24ca"
down_revision: str | Sequence[str] | None = "ffc720fe983b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "lookups",
        sa.Column("source", sa.String(), nullable=False, comment="Who was asked, such as wikidata_listings"),
        sa.Column("query", sa.String(), nullable=False, comment="What was asked, such as a company's name"),
        sa.Column(
            "answer",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="What it answered, as the asker reads it",
        ),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("source", "query"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("lookups")
