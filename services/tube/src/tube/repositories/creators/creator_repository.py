from datetime import datetime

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
        # one current result per video, so this counts videos
        processed = func.count(ExtractionRow.video_id)
        first_published_at = func.min(VideoRow.published_at)
        last_published_at = func.max(VideoRow.published_at)
        watch_score = ExtractionRow.result["watch_score"].astext.cast(Integer)
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    CreatorRow.id,
                    CreatorRow.name,
                    CreatorRow.icon_url,
                    CreatorRow.is_followed,
                    videos,
                    processed,
                    first_published_at,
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
                    icon_url=icon_url,
                    is_followed=is_followed,
                    videos=video_count,
                    processed=processed_count,
                    first_published_at=first_at,
                    last_published_at=last_at,
                    average_watch_score=None if average is None else float(average),
                )
                for creator_id, name, icon_url, is_followed, video_count, processed_count, first_at, last_at, average in rows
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

    async def list_icons_due(self, checked_before: datetime) -> list[str]:
        """List the followed channels whose picture was not looked up since a moment.

        :param checked_before: the moment.
        :returns: their YouTube channel IDs.
        """
        async with self._async_sessionmaker() as session:
            creator_ids = await session.scalars(
                select(CreatorRow.id).where(
                    CreatorRow.is_followed,
                    or_(CreatorRow.icon_checked_at.is_(None), CreatorRow.icon_checked_at < checked_before),
                )
            )
            return list(creator_ids)

    async def save_icon(self, creator_id: str, icon_url: str) -> None:
        """Store a channel's picture as looked up now.

        :param creator_id: YouTube channel ID.
        :param icon_url: address of the picture.
        """
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                update(CreatorRow)
                .where(CreatorRow.id == creator_id)
                .values(icon_url=icon_url, icon_checked_at=func.now())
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
