from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tube.db.models import CreatorRow, ExtractionRow, MentionRow, VideoRow
from tube.enums import ExtractionStatus
from tube.schemas import Insight

from .schemas import ExtractionRecord, MentionRecord, Producer


class ExtractionRepository:
    """Stores what the LLM read from videos. Rows are added, never changed, except for is_current."""

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def save_done(
        self,
        video_id: str,
        producer: Producer,
        model_returned: str,
        insight: Insight,
        quotes_total: int,
        rejected_quotes: list[str],
    ) -> None:
        """Store a result and make it the video's current one.

        :param video_id: YouTube video ID.
        :param producer: version that made the result.
        :param model_returned: model name the provider reported.
        :param insight: the result, with checked quotes.
        :param quotes_total: quotes the LLM gave.
        :param rejected_quotes: those of them not found in the transcript.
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

    async def save_failed(self, video_id: str, producer: Producer, error: str) -> None:
        """Store a failed reading. The video's current result stays.

        :param video_id: YouTube video ID.
        :param producer: version that failed.
        :param error: what went wrong.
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
        """List what current results say about a company.

        :param company_key: ticker, or lower-case name when there is none.
        :returns: mentions, newest video first.
        """
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(VideoRow, CreatorRow.name, ExtractionRow.result)
                .join(ExtractionRow, ExtractionRow.video_id == VideoRow.id)
                .join(MentionRow, MentionRow.extraction_id == ExtractionRow.id)
                .join(CreatorRow, CreatorRow.id == VideoRow.creator_id)
                .where(ExtractionRow.is_current, MentionRow.company_key == company_key)
                .order_by(VideoRow.published_at.desc())
            )
            return [
                MentionRecord(
                    video_id=video_row.id,
                    video_title=video_row.title,
                    creator_name=creator_name,
                    published_at=video_row.published_at,
                    company=next(
                        company for company in Insight.model_validate(result).companies if company.key == company_key
                    ),
                )
                for video_row, creator_name, result in rows
            ]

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
