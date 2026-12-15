"""add company profiles

Revision ID: c5e2a9d4b710
Revises: 9d3e58a1f7c4
Create Date: 2026-12-15 05:50:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e2a9d4b710"
down_revision: str | Sequence[str] | None = "9d3e58a1f7c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "company_profiles",
        sa.Column("company_key", sa.String(), nullable=False, comment="Key of the company in mentions"),
        sa.Column("status", sa.String(), nullable=False, comment="found, or not_found when no listing matched"),
        sa.Column("symbol", sa.String(), nullable=True, comment="Ticker the stock data uses, such as SNT.WA"),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("exchange", sa.String(), nullable=True),
        sa.Column("sector", sa.String(), nullable=True),
        sa.Column("industry", sa.String(), nullable=True),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("currency", sa.String(), nullable=True),
        sa.Column("market_cap", sa.BigInteger(), nullable=True),
        sa.Column("beta", sa.Float(), nullable=True),
        sa.Column("trailing_pe", sa.Float(), nullable=True),
        sa.Column("source", sa.String(), nullable=False, comment="Where the data came from, such as yahoo_finance"),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("company_key"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("company_profiles")
