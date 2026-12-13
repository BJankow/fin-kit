from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tube.db.models import CreatorRow

from .schemas import CreatorRecord


class CreatorRepository:
    """Stores which YouTube channels are followed."""

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def list_followed(self) -> list[CreatorRecord]:
        """List the followed channels.

        :returns: the channels by name.
        """
        async with self._async_sessionmaker() as session:
            creator_rows = await session.scalars(
                select(CreatorRow).where(CreatorRow.is_followed).order_by(CreatorRow.name)
            )
            return [CreatorRecord.model_validate(creator_row, from_attributes=True) for creator_row in creator_rows]

    async def follow(self, creator_record: CreatorRecord) -> None:
        """Store a channel as followed, also one that was removed before.

        :param creator_record: the channel.
        """
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                insert(CreatorRow)
                .values(**creator_record.model_dump(), is_followed=True)
                .on_conflict_do_update(
                    index_elements=[CreatorRow.id], set_={"name": creator_record.name, "is_followed": True}
                )
            )

    async def unfollow(self, creator_id: str) -> bool:
        """Stop following a channel. Its videos and results stay.

        :param creator_id: YouTube channel ID.
        :returns: whether it was followed.
        """
        async with self._async_sessionmaker.begin() as session:
            unfollowed = await session.scalars(
                update(CreatorRow)
                .where(CreatorRow.id == creator_id, CreatorRow.is_followed)
                .values(is_followed=False)
                .returning(CreatorRow.id)
            )
            return unfollowed.first() is not None
