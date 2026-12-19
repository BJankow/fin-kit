"""key mentions by spelling

Revision ID: ffc720fe983b
Revises: c6f2a8e4b913
Create Date: 2026-12-19 05:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ffc720fe983b"
down_revision: str | Sequence[str] | None = "c6f2a8e4b913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TICKER_COMMENT = "Ticker, or lower-case name when there is none"
_SPELLING_COMMENT = "Lower-case name; spellings of one company join through the listing that confirms each"


def upgrade() -> None:
    """Upgrade schema."""
    connection = op.get_bind()
    mentions = connection.execute(sa.text("SELECT id, company_key, name, ticker FROM mentions")).all()
    listings = dict(connection.execute(sa.text("SELECT company_key, symbol FROM company_profiles")).all())
    spellings_by_key: dict[str, set[str]] = {}
    keys_by_spelling: dict[str, set[str]] = {}
    for _, company_key, name, _ in mentions:
        spellings_by_key.setdefault(company_key, set()).add(name.casefold())
        keys_by_spelling.setdefault(name.casefold(), set()).add(company_key)
    # casefold in Python, as the app keys new mentions: Postgres' lower() leaves some letters alone
    _rekey(connection, [(mention_id, name.casefold()) for mention_id, _, name, _ in mentions])
    # a spelling keeps the listing found for its old key only when that key held no other spelling (PKO held PKO BP
    # and Pekao) and every old key it was under agrees; any other is checked again on its own
    inherited: dict[str, str] = {}
    for spelling, company_keys in keys_by_spelling.items():
        checked_keys = [company_key for company_key in company_keys if company_key in listings]
        held_one_spelling = all(len(spellings_by_key[company_key]) == 1 for company_key in company_keys)
        if checked_keys and held_one_spelling and len({listings[company_key] for company_key in checked_keys}) == 1:
            inherited[spelling] = checked_keys[0]
    dropped = [{"company_key": company_key} for company_key in listings if company_key not in inherited.values()]
    if dropped:
        connection.execute(sa.text("DELETE FROM company_profiles WHERE company_key = :company_key"), dropped)
    for spelling, company_key in inherited.items():
        if spelling != company_key:
            connection.execute(
                sa.text("UPDATE company_profiles SET company_key = :spelling WHERE company_key = :company_key"),
                {"spelling": spelling, "company_key": company_key},
            )
    op.alter_column(
        "mentions",
        "company_key",
        existing_type=sa.String(),
        existing_nullable=False,
        comment=_SPELLING_COMMENT,
        existing_comment=_TICKER_COMMENT,
    )


def downgrade() -> None:
    """Downgrade schema."""
    connection = op.get_bind()
    mentions = connection.execute(sa.text("SELECT id, company_key, name, ticker FROM mentions")).all()
    _rekey(
        connection,
        [(mention_id, ticker.upper() if ticker else name.casefold()) for mention_id, _, name, ticker in mentions],
    )
    # listings found per spelling cannot tell which ticker key they belong to: those keys are checked again
    _drop_unused_profiles(connection)
    op.alter_column(
        "mentions",
        "company_key",
        existing_type=sa.String(),
        existing_nullable=False,
        comment=_TICKER_COMMENT,
        existing_comment=_SPELLING_COMMENT,
    )


def _rekey(connection: sa.Connection, keys: list[tuple[int, str]]) -> None:
    if keys:
        connection.execute(
            sa.text("UPDATE mentions SET company_key = :company_key WHERE id = :id"),
            [{"id": mention_id, "company_key": company_key} for mention_id, company_key in keys],
        )


def _drop_unused_profiles(connection: sa.Connection) -> None:
    connection.execute(
        sa.text("DELETE FROM company_profiles WHERE company_key NOT IN (SELECT DISTINCT company_key FROM mentions)")
    )
