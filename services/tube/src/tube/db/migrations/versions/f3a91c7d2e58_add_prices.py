"""add prices

Revision ID: f3a91c7d2e58
Revises: c5e2a9d4b710
Create Date: 2026-12-16 02:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3a91c7d2e58"
down_revision: str | Sequence[str] | None = "c5e2a9d4b710"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "prices",
        sa.Column("symbol", sa.String(), nullable=False, comment="Ticker the stock data uses, such as SNT.WA"),
        sa.Column("day", sa.Date(), nullable=False, comment="Trading day, in the exchange's own time zone"),
        sa.Column("close", sa.Float(), nullable=False, comment="Closing price as traded, in the listing's currency"),
        sa.Column(
            "adjusted_close",
            sa.Float(),
            nullable=False,
            comment="Closing price adjusted for splits and dividends paid up to fetched_at, for measuring returns",
        ),
        sa.Column("source", sa.String(), nullable=False, comment="Where the data came from, such as yahoo_finance"),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("symbol", "day"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("prices")
