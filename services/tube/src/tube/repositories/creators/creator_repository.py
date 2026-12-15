from sqlalchemy import Integer, and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tube.db.models import CreatorRow, ExtractionRow, VideoRow

from .schemas import CreatorRecord, CreatorSummary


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

    async def list_summaries(self) -> list[CreatorSummary]:
        """List the followed channels and the removed ones that left videos, with numbers about them.

        :returns: the followed channels first, then by their newest video.
        """
        videos = func.count(VideoRow.id)
        last_published_at = func.max(VideoRow.published_at)
        watch_score = ExtractionRow.result["watch_score"].astext.cast(Integer)
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    CreatorRow.id,
                    CreatorRow.name,
                    CreatorRow.is_followed,
                    videos,
                    last_published_at,
                    func.avg(watch_score),
                )
                .outerjoin(VideoRow, VideoRow.creator_id == CreatorRow.id)
                .outerjoin(ExtractionRow, and_(ExtractionRow.video_id == VideoRow.id, ExtractionRow.is_current))
                .group_by(CreatorRow.id)
                .having(or_(CreatorRow.is_followed, videos > 0))
                .order_by(CreatorRow.is_followed.desc(), last_published_at.desc().nulls_last(), CreatorRow.name)
            )
            return [
                CreatorSummary(
                    id=creator_id,
                    name=name,
                    is_followed=is_followed,
                    videos=video_count,
                    last_published_at=last_at,
                    average_watch_score=None if average is None else float(average),
                )
                for creator_id, name, is_followed, video_count, last_at, average in rows
            ]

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
