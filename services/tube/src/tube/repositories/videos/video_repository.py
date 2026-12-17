from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, Row, Select, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tube.db.models import CreatorRow, ExtractionRow, VideoRow
from tube.enums import ExtractionStatus
from tube.schemas import TranscriptLine

from .schemas import NewVideo, UnprocessedVideo, VideoRecord


class VideoRepository:
    """Stores videos and transcripts."""

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def add_new(self, creator_id: str, creator_name: str, new_videos: list[NewVideo]) -> int:
        """Store those of a channel's videos that are not stored yet, and its current name.

        :param creator_id: YouTube channel ID; the channel must be stored.
        :param creator_name: current name of the channel.
        :param new_videos: videos from the feed.
        :returns: how many videos were new.
        """
        async with self._async_sessionmaker.begin() as session:
            await session.execute(update(CreatorRow).where(CreatorRow.id == creator_id).values(name=creator_name))
            if not new_videos:
                return 0
            added = await session.scalars(
                insert(VideoRow)
                .values([{"creator_id": creator_id, **new_video.model_dump()} for new_video in new_videos])
                .on_conflict_do_nothing()
                .returning(VideoRow.id)
            )
            return len(added.all())

    async def list_stored_ids(self, video_ids: list[str]) -> set[str]:
        """Say which of some videos are stored.

        :param video_ids: YouTube video IDs.
        :returns: those stored.
        """
        async with self._async_sessionmaker() as session:
            return set(await session.scalars(select(VideoRow.id).where(VideoRow.id.in_(video_ids))))

    async def list_without_transcript(self, found_within: timedelta) -> list[VideoRecord]:
        """List videos of followed channels whose captions are still missing, newest first.

        :param found_within: leaves out videos found longer ago, which will probably never have captions.
        :returns: the videos.
        """
        return await self._list(
            self._select()
            .where(
                CreatorRow.is_followed,
                VideoRow.transcript.is_(None),
                VideoRow.found_at > datetime.now(UTC) - found_within,
            )
            .order_by(VideoRow.published_at.desc())
        )

    async def save_transcript(self, video_id: str, transcript: list[TranscriptLine]) -> None:
        """Store a video's captions.

        :param video_id: YouTube video ID.
        :param transcript: caption lines in order.
        """
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                update(VideoRow)
                .where(VideoRow.id == video_id)
                .values(transcript=[line.model_dump() for line in transcript])
            )

    async def list_never_read(
        self, fingerprint: str, max_failures: int, published_after: datetime | None = None
    ) -> list[VideoRecord]:
        """List videos of followed channels that have a transcript the LLM has not read yet, newest first.

        :param fingerprint: version whose failures count; a new version gets new attempts.
        :param max_failures: leaves out videos that failed this many times.
        :param published_after: leaves out videos published before; None keeps every one.
        :returns: the videos.
        """
        of_video = select(func.count()).where(ExtractionRow.video_id == VideoRow.id)
        done = of_video.where(ExtractionRow.status == ExtractionStatus.DONE)
        failures = of_video.where(
            ExtractionRow.status == ExtractionStatus.FAILED, ExtractionRow.fingerprint == fingerprint
        )
        statement = (
            self._select()
            .where(
                CreatorRow.is_followed,
                VideoRow.transcript.is_not(None),
                done.scalar_subquery() == 0,
                failures.scalar_subquery() < max_failures,
            )
            .order_by(VideoRow.published_at.desc())
        )
        if published_after is not None:
            statement = statement.where(VideoRow.published_at >= published_after)
        return await self._list(statement)

    async def list_outdated(self, form_tag: str, fingerprint: str, max_failures: int) -> list[VideoRecord]:
        """List videos of followed channels whose current result was made with another form, newest first.

        :param form_tag: the form's version, which ends the fingerprint of every result made with it.
        :param fingerprint: version whose failures count; a new version gets new attempts.
        :param max_failures: leaves out videos that failed this many times.
        :returns: the videos, with their transcripts.
        """
        failures = select(func.count()).where(
            ExtractionRow.video_id == VideoRow.id,
            ExtractionRow.status == ExtractionStatus.FAILED,
            ExtractionRow.fingerprint == fingerprint,
        )
        statement = (
            self._select()
            .where(
                CreatorRow.is_followed,
                VideoRow.transcript.is_not(None),
                self._has_outdated_result(form_tag),
                failures.scalar_subquery() < max_failures,
            )
            .order_by(VideoRow.published_at.desc())
        )
        return await self._list(statement)

    async def count_outdated(self, form_tag: str, max_failures: int) -> int:
        """Count videos of followed channels whose current result was made with another form.

        :param form_tag: the form's version, which ends the fingerprint of every result made with it.
        :param max_failures: leaves out videos that failed this many times with one version of this form.
        :returns: how many.
        """
        # any reader of this form: the count has no reader to ask for
        given_up = exists(
            select(ExtractionRow.fingerprint)
            .where(
                ExtractionRow.video_id == VideoRow.id,
                ExtractionRow.status == ExtractionStatus.FAILED,
                ExtractionRow.fingerprint.endswith(f" {form_tag}"),
            )
            .group_by(ExtractionRow.fingerprint)
            .having(func.count() >= max_failures)
        )
        async with self._async_sessionmaker() as session:
            return (
                await session.scalar(
                    select(func.count())
                    .select_from(VideoRow)
                    .join(CreatorRow, CreatorRow.id == VideoRow.creator_id)
                    .where(
                        CreatorRow.is_followed,
                        VideoRow.transcript.is_not(None),
                        self._has_outdated_result(form_tag),
                        ~given_up,
                    )
                )
                or 0
            )

    @staticmethod
    def _has_outdated_result(form_tag: str) -> ColumnElement[bool]:
        return exists().where(
            ExtractionRow.video_id == VideoRow.id,
            ExtractionRow.is_current,
            ExtractionRow.status == ExtractionStatus.DONE,
            ~ExtractionRow.fingerprint.endswith(f" {form_tag}"),
        )

    async def list_unprocessed(self, max_failures: int) -> list[UnprocessedVideo]:
        """List videos of followed channels that have a transcript the LLM has not read yet, without it.

        :param max_failures: leaves out videos that failed this many times with one version.
        :returns: the videos, newest first.
        """
        done = exists().where(ExtractionRow.video_id == VideoRow.id, ExtractionRow.status == ExtractionStatus.DONE)
        # any version: the count has no reader to ask for, and a given-up video waits for no one
        given_up = exists(
            select(ExtractionRow.fingerprint)
            .where(ExtractionRow.video_id == VideoRow.id, ExtractionRow.status == ExtractionStatus.FAILED)
            .group_by(ExtractionRow.fingerprint)
            .having(func.count() >= max_failures)
        )
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                # the columns, not the row: a transcript is long and the queue needs none
                select(VideoRow.id, VideoRow.title, VideoRow.creator_id, CreatorRow.name, VideoRow.published_at)
                .join(CreatorRow, CreatorRow.id == VideoRow.creator_id)
                .where(CreatorRow.is_followed, VideoRow.transcript.is_not(None), ~done, ~given_up)
                .order_by(VideoRow.published_at.desc())
            )
            return [
                UnprocessedVideo(
                    id=video_id,
                    title=title,
                    creator_id=creator_id,
                    creator_name=creator_name,
                    published_at=published_at,
                )
                for video_id, title, creator_id, creator_name, published_at in rows
            ]

    async def list_recent(self, limit: int, creator_id: str | None = None) -> list[VideoRecord]:
        """List the newest videos.

        :param limit: how many at most.
        :param creator_id: YouTube channel ID to list only its videos; None lists every channel's.
        :returns: the videos, newest first.
        """
        statement = self._select().order_by(VideoRow.published_at.desc()).limit(limit)
        if creator_id is not None:
            statement = statement.where(VideoRow.creator_id == creator_id)
        return await self._list(statement)

    async def find(self, video_id: str) -> VideoRecord | None:
        """Find one video.

        :param video_id: YouTube video ID.
        :returns: the video, or None when it is not stored.
        """
        videos = await self._list(self._select().where(VideoRow.id == video_id))
        return videos[0] if videos else None

    async def is_followed(self, video_id: str) -> bool:
        """Say whether a video's channel is followed now.

        :param video_id: YouTube video ID.
        :returns: False also when the video is not stored.
        """
        async with self._async_sessionmaker() as session:
            is_followed = await session.scalar(
                select(CreatorRow.is_followed)
                .join(VideoRow, VideoRow.creator_id == CreatorRow.id)
                .where(VideoRow.id == video_id)
            )
            return bool(is_followed)

    @staticmethod
    def _select() -> Select[VideoRow, str]:
        return select(VideoRow, CreatorRow.name).join(CreatorRow, CreatorRow.id == VideoRow.creator_id)

    async def _list(self, statement: Select[VideoRow, str]) -> list[VideoRecord]:
        async with self._async_sessionmaker() as session:
            return [self._to_record(row) for row in await session.execute(statement)]

    @staticmethod
    def _to_record(row: Row[VideoRow, str]) -> VideoRecord:
        video_row, creator_name = row
        return VideoRecord(
            id=video_row.id,
            title=video_row.title,
            creator_id=video_row.creator_id,
            creator_name=creator_name,
            published_at=video_row.published_at,
            transcript=None
            if video_row.transcript is None
            else [TranscriptLine.model_validate(line) for line in video_row.transcript],
        )
