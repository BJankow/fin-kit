from datetime import UTC, datetime

from pydantic import JsonValue
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tube.db.models import LookupRow
from tube.enums import LookupSource

from .schemas import Lookup


class LookupRepository:
    """Keeps public services' answers to the company check's questions."""

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def find(self, lookup_source: LookupSource, query: str, fetched_after: datetime) -> Lookup | None:
        """Find the answer to a question, if it is recent enough.

        :param lookup_source: who was asked.
        :param query: what was asked.
        :param fetched_after: an answer fetched before it is too old.
        :returns: the answer; None when there is none, or it is too old.
        """
        async with self._async_sessionmaker() as session:
            lookup_row = await session.scalar(
                select(LookupRow).where(
                    LookupRow.source == lookup_source,
                    LookupRow.query == query,
                    LookupRow.fetched_at > fetched_after,
                )
            )
            return None if lookup_row is None else Lookup(answer=lookup_row.answer, fetched_at=lookup_row.fetched_at)

    async def save(self, lookup_source: LookupSource, query: str, answer: JsonValue) -> None:
        """Keep an answer, replacing the one before.

        :param lookup_source: who was asked.
        :param query: what was asked.
        :param answer: what it answered.
        """
        values = {"answer": answer, "fetched_at": datetime.now(UTC)}
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                insert(LookupRow)
                .values(source=lookup_source, query=query, **values)
                .on_conflict_do_update(index_elements=[LookupRow.source, LookupRow.query], set_=values)
            )
