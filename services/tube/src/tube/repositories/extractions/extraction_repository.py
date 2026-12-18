from datetime import datetime

from sqlalchemy import ColumnElement, and_, distinct, func, or_, select, true, update
from sqlalchemy.dialects.postgresql import aggregate_order_by, array_agg, distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from tube.db.models import CompanyProfileRow, CreatorRow, ExtractionRow, MentionRow, VideoRow
from tube.enums import ExtractionStatus, ProfileStatus, Stance
from tube.repositories.company_profiles import CompanyProfileRecord
from tube.schemas import Insight

from .schemas import (
    CompanyRecord,
    ExtractionRecord,
    MentionRecord,
    OpinionRecord,
    Producer,
    ReaderActivity,
    Reading,
    StanceCount,
    UnconfirmedCompany,
)

_later_row = aliased(ExtractionRow)


class ExtractionRepository:
    """Stores what the LLM read from videos. Rows are added, never changed, except for is_current."""

    # what a Reading is made of, under its field names
    _reading_columns = (
        ExtractionRow.video_id,
        VideoRow.title,
        ExtractionRow.status,
        ExtractionRow.created_at.label("read_at"),
        ExtractionRow.duration_ms,
        ExtractionRow.error,
        # by any reader: the video counts as read, whoever read it
        select(func.min(_later_row.created_at))
        .where(
            _later_row.video_id == ExtractionRow.video_id,
            _later_row.created_at > ExtractionRow.created_at,
            _later_row.status == ExtractionStatus.DONE,
        )
        .scalar_subquery()
        .label("read_again_at"),
    )

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def list_reader_activity(self, since: datetime) -> list[ReaderActivity]:
        """List every reader that ever processed a video, with what it did lately.

        :param since: counts and lists what was processed and failed from this moment.
        :returns: the readers, the most recently active first.
        """
        done = ExtractionRow.status == ExtractionStatus.DONE
        failed = ExtractionRow.status == ExtractionStatus.FAILED
        recent = ExtractionRow.created_at >= since
        last_at = func.max(ExtractionRow.created_at)
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    ExtractionRow.provider,
                    ExtractionRow.model_requested,
                    func.count().filter(done, recent),
                    func.count().filter(failed, recent),
                    func.max(ExtractionRow.created_at).filter(done),
                    func.max(ExtractionRow.created_at).filter(failed),
                    array_agg(aggregate_order_by(ExtractionRow.error, ExtractionRow.created_at.desc())).filter(failed)[
                        1
                    ],
                )
                .group_by(ExtractionRow.provider, ExtractionRow.model_requested)
                .order_by(last_at.desc())
            )
            readings = await self._list_readings(session, since)
            return [
                ReaderActivity(
                    provider=provider,
                    model=model,
                    processed=processed,
                    failed=failed_count,
                    last_processed_at=last_processed_at,
                    last_failed_at=last_failed_at,
                    last_error=last_error,
                    readings=readings.get((provider, model), []),
                )
                for provider, model, processed, failed_count, last_processed_at, last_failed_at, last_error in rows
            ]

    async def list_job_readings(self, job_ids: list[str]) -> dict[str, list[Reading]]:
        """List what each of these Windmill runs read or failed to.

        :param job_ids: the runs.
        :returns: each run's readings in the order it saved them, by run; a run that saved none is left out.
        """
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(ExtractionRow.job_id, *self._reading_columns)
                .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
                .where(ExtractionRow.job_id.in_(job_ids))
                .order_by(ExtractionRow.created_at)
            )
            readings: dict[str, list[Reading]] = {}
            for row in rows:
                readings.setdefault(row.job_id, []).append(Reading.model_validate(row._mapping))
            return readings

    @classmethod
    async def _list_readings(cls, session: AsyncSession, since: datetime) -> dict[tuple[str, str], list[Reading]]:
        rows = await session.execute(
            select(ExtractionRow.provider, ExtractionRow.model_requested, *cls._reading_columns)
            .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
            .where(ExtractionRow.created_at >= since)
            .order_by(ExtractionRow.created_at.desc())
        )
        readings: dict[tuple[str, str], list[Reading]] = {}
        for row in rows:
            readings.setdefault((row.provider, row.model_requested), []).append(Reading.model_validate(row._mapping))
        return readings

    async def save_done(
        self,
        video_id: str,
        producer: Producer,
        model_returned: str,
        insight: Insight,
        quotes_total: int,
        rejected_quotes: list[str],
        duration_ms: int | None = None,
        job_id: str | None = None,
    ) -> None:
        """Store a result and make it the video's current one.

        :param video_id: YouTube video ID.
        :param producer: version that made the result.
        :param model_returned: model name the provider reported.
        :param insight: the result, with checked quotes.
        :param quotes_total: quotes the LLM gave.
        :param rejected_quotes: those of them not found in the transcript.
        :param duration_ms: how long the model took; None when unknown.
        :param job_id: the Windmill run that read it; None when unknown.
        """
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                update(ExtractionRow)
                .where(ExtractionRow.video_id == video_id, ExtractionRow.is_current)
                .values(is_current=False)
            )
            extraction_row = ExtractionRow(
                video_id=video_id,
                status=ExtractionStatus.DONE,
                is_current=True,
                model_returned=model_returned,
                result=insight.model_dump(mode="json"),
                error=None,
                quotes_total=quotes_total,
                rejected_quotes=rejected_quotes,
                duration_ms=duration_ms,
                job_id=job_id,
                **producer.model_dump(),
            )
            session.add(extraction_row)
            await session.flush()
            session.add_all(
                MentionRow(
                    extraction_id=extraction_row.id,
                    company_key=company.key,
                    **company.model_dump(
                        include={
                            "name",
                            "ticker",
                            "stance",
                            "conviction",
                            "action",
                            "holding_period",
                            "owns_it",
                            "paid_by_company",
                            "summary",
                        }
                    ),
                )
                for company in insight.companies
            )

    async def save_failed(self, video_id: str, producer: Producer, error: str, job_id: str | None = None) -> None:
        """Store a failed reading. The video's current result stays.

        :param video_id: YouTube video ID.
        :param producer: version that failed.
        :param error: what went wrong.
        :param job_id: the Windmill run that tried; None when unknown.
        """
        async with self._async_sessionmaker.begin() as session:
            session.add(
                ExtractionRow(
                    video_id=video_id,
                    status=ExtractionStatus.FAILED,
                    is_current=False,
                    model_returned=None,
                    result=None,
                    error=error,
                    quotes_total=0,
                    rejected_quotes=[],
                    job_id=job_id,
                    **producer.model_dump(),
                )
            )

    async def find_shown(self, video_ids: list[str]) -> dict[str, ExtractionRecord]:
        """Find what to show for each video: its current result, or else its last failure.

        :param video_ids: YouTube video IDs.
        :returns: extractions by video ID; videos never read are missing.
        """
        async with self._async_sessionmaker() as session:
            rows = await session.scalars(
                select(ExtractionRow)
                .ext(distinct_on(ExtractionRow.video_id))
                .where(ExtractionRow.video_id.in_(video_ids))
                .order_by(ExtractionRow.video_id, ExtractionRow.is_current.desc(), ExtractionRow.id.desc())
            )
            return {row.video_id: self._to_record(row) for row in rows}

    async def list_mentions(self, company_key: str) -> list[MentionRecord]:
        """List what current results say about a company, under any key a confirmed listing gathers.

        :param company_key: confirmed ticker, or a key as readers wrote it: their ticker, or lower-case name.
        :returns: mentions, newest video first.
        """
        keys_of_listing = select(CompanyProfileRow.company_key).where(
            CompanyProfileRow.symbol == company_key, CompanyProfileRow.status == ProfileStatus.FOUND
        )
        # its own name, so the subquery above does not correlate with it
        listing_row = aliased(CompanyProfileRow)
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(VideoRow, CreatorRow.name, ExtractionRow.result, MentionRow.company_key, listing_row)
                .join(ExtractionRow, ExtractionRow.video_id == VideoRow.id)
                .join(MentionRow, MentionRow.extraction_id == ExtractionRow.id)
                .join(CreatorRow, CreatorRow.id == VideoRow.creator_id)
                .outerjoin(listing_row, self._confirms(listing_row))
                .where(
                    ExtractionRow.is_current,
                    or_(MentionRow.company_key == company_key, MentionRow.company_key.in_(keys_of_listing)),
                )
                .order_by(VideoRow.published_at.desc())
            )
            return [
                MentionRecord(
                    video_id=video_row.id,
                    video_title=video_row.title,
                    creator_name=creator_name,
                    published_at=video_row.published_at,
                    company=next(
                        company for company in Insight.model_validate(result).companies if company.key == mention_key
                    ),
                    listing=(
                        CompanyProfileRecord.model_validate(company_profile_row, from_attributes=True)
                        if company_profile_row
                        else None
                    ),
                )
                for video_row, creator_name, result, mention_key, company_profile_row in rows
            ]

    async def list_opinions(self, published_after: datetime | None = None) -> dict[str, list[OpinionRecord]]:
        """List each video's view of every company a stock listing confirmed.

        :param published_after: only videos published after it; None takes them all.
        :returns: views by the listing's ticker, the strongest first, then the newest.
        """
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    CompanyProfileRow.symbol,
                    MentionRow.company_key,
                    MentionRow.stance,
                    MentionRow.conviction,
                    # not the whole row: its transcript is the bulk of it
                    VideoRow.id,
                    VideoRow.title,
                    VideoRow.published_at,
                    CreatorRow.name,
                    ExtractionRow.result,
                )
                .join(ExtractionRow, ExtractionRow.id == MentionRow.extraction_id)
                .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
                .join(CreatorRow, CreatorRow.id == VideoRow.creator_id)
                .join(CompanyProfileRow, self._confirms(CompanyProfileRow))
                .where(ExtractionRow.is_current, self._published_after(published_after))
            )
            opinions: dict[str, list[OpinionRecord]] = {}
            for symbol, mention_key, stance, conviction, video_id, title, published_at, creator_name, result in rows:
                if symbol is None:  # a found profile always has one; the column allows none for not_found
                    continue
                # quotes stay in the result only; the mention row keeps no time
                company = next(
                    company for company in Insight.model_validate(result).companies if company.key == mention_key
                )
                opinions.setdefault(symbol, []).append(
                    OpinionRecord(
                        stance=stance,
                        conviction=conviction,
                        holding_period=company.holding_period,
                        paid_by_company=company.paid_by_company,
                        risks=company.risks,
                        video_id=video_id,
                        video_title=title,
                        creator_name=creator_name,
                        published_at=published_at,
                        timestamp_s=min(quote.timestamp_s for quote in company.quotes),
                    )
                )
        for symbol_opinions in opinions.values():
            symbol_opinions.sort(key=lambda opinion: (opinion.conviction.rank, opinion.published_at), reverse=True)
        return opinions

    async def list_companies(self, published_after: datetime | None = None) -> list[CompanyRecord]:
        """List every company that current results mention and a stock listing confirmed.

        Mentions whose keys one listing confirmed count as one company, under the listing's ticker.

        :param published_after: counts only videos published after it; None counts them all.
        :returns: companies, the most mentioned first, then the most recently mentioned.
        """
        newest_first = VideoRow.published_at.desc()
        videos = func.count(distinct(VideoRow.id))
        last_mentioned_at = func.max(VideoRow.published_at)
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    CompanyProfileRow.symbol,
                    # the newest spelling: captions misspell names, and later readings may correct them
                    array_agg(aggregate_order_by(MentionRow.name, newest_first))[1],
                    array_agg(aggregate_order_by(MentionRow.ticker, newest_first))[1],
                    array_agg(aggregate_order_by(MentionRow.summary, newest_first))[1],
                    videos,
                    func.count(distinct(VideoRow.creator_id)),
                    last_mentioned_at,
                    # both ordered by mention, so the n-th stance and the n-th channel belong together
                    array_agg(aggregate_order_by(MentionRow.stance, MentionRow.id)),
                    array_agg(aggregate_order_by(VideoRow.creator_id, MentionRow.id)),
                )
                .join(ExtractionRow, ExtractionRow.id == MentionRow.extraction_id)
                .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
                .join(CompanyProfileRow, self._confirms(CompanyProfileRow))
                .where(ExtractionRow.is_current, self._published_after(published_after))
                .group_by(CompanyProfileRow.symbol)
                .order_by(videos.desc(), last_mentioned_at.desc())
            )
            return [
                CompanyRecord(
                    key=key,
                    name=name,
                    ticker=ticker,
                    summary=summary,
                    videos=video_count,
                    creators=creator_count,
                    last_mentioned_at=last_at,
                    stances=self._count_stances(stances, creator_ids),
                    opinions=[],
                    profile=None,
                )
                for key, name, ticker, summary, video_count, creator_count, last_at, stances, creator_ids in rows
            ]

    async def list_unconfirmed(self, published_after: datetime | None = None) -> list[UnconfirmedCompany]:
        """List companies that current results mention but no stock listing confirmed, or none checked yet.

        :param published_after: counts only videos published after it; None counts them all.
        :returns: the companies, the most mentioned first.
        """
        newest_first = VideoRow.published_at.desc()
        videos = func.count(distinct(VideoRow.id))
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    MentionRow.company_key,
                    array_agg(aggregate_order_by(MentionRow.name, newest_first))[1],
                    array_agg(aggregate_order_by(MentionRow.ticker, newest_first))[1],
                    videos,
                    CompanyProfileRow.status,
                    CompanyProfileRow.fetched_at,
                )
                .join(ExtractionRow, ExtractionRow.id == MentionRow.extraction_id)
                .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
                .outerjoin(CompanyProfileRow, CompanyProfileRow.company_key == MentionRow.company_key)
                .where(
                    ExtractionRow.is_current,
                    self._published_after(published_after),
                    or_(CompanyProfileRow.company_key.is_(None), CompanyProfileRow.status != ProfileStatus.FOUND),
                )
                .group_by(MentionRow.company_key, CompanyProfileRow.status, CompanyProfileRow.fetched_at)
                .order_by(videos.desc(), MentionRow.company_key)
            )
            return [
                UnconfirmedCompany(
                    key=key,
                    name=name,
                    ticker=ticker,
                    videos=video_count,
                    status=None if status is None else ProfileStatus(status),
                    checked_at=checked_at,
                )
                for key, name, ticker, video_count, status, checked_at in rows
            ]

    @staticmethod
    def _confirms(company_profile_row: type[CompanyProfileRow]) -> ColumnElement[bool]:
        return and_(
            company_profile_row.company_key == MentionRow.company_key,
            company_profile_row.status == ProfileStatus.FOUND,
        )

    @staticmethod
    def _published_after(published_after: datetime | None) -> ColumnElement[bool]:
        return true() if published_after is None else VideoRow.published_at > published_after

    @staticmethod
    def _count_stances(stances: list[str], creator_ids: list[str]) -> dict[Stance, StanceCount]:
        creators_by_stance: dict[Stance, list[str]] = {}
        for stance, creator_id in zip(stances, creator_ids, strict=True):
            creators_by_stance.setdefault(Stance(stance), []).append(creator_id)
        return {
            stance: StanceCount(videos=len(creators), creators=len(set(creators)))
            for stance, creators in creators_by_stance.items()
        }

    @staticmethod
    def _to_record(extraction_row: ExtractionRow) -> ExtractionRecord:
        return ExtractionRecord(
            id=extraction_row.id,
            video_id=extraction_row.video_id,
            created_at=extraction_row.created_at,
            status=ExtractionStatus(extraction_row.status),
            producer=Producer.model_validate(extraction_row, from_attributes=True),
            model_returned=extraction_row.model_returned,
            insight=None if extraction_row.result is None else Insight.model_validate(extraction_row.result),
            error=extraction_row.error,
            quotes_total=extraction_row.quotes_total,
            rejected_quotes=extraction_row.rejected_quotes,
        )
