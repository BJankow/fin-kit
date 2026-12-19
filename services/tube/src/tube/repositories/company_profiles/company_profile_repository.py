from datetime import UTC, datetime

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by, array_agg, distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from tube.db.models import CompanyProfileRow, ExtractionRow, MentionRow, VideoRow
from tube.enums import ProfileStatus

from .schemas import CompanyProfile, CompanyProfileRecord, CompanyToProfile, ConfirmedSpelling


class CompanyProfileRepository:
    """Stores what stock market data says about the companies the videos mention."""

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def save(self, company_key: str, company_profile: CompanyProfile) -> None:
        """Store a company's profile, replacing the one before.

        :param company_key: key of the company in mentions.
        :param company_profile: what the stock data says.
        """
        values = {**company_profile.model_dump(), "fetched_at": datetime.now(UTC)}
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                insert(CompanyProfileRow)
                .values(company_key=company_key, **values)
                .on_conflict_do_update(index_elements=[CompanyProfileRow.company_key], set_=values)
            )

    async def find_by_symbols(self, symbols: list[str]) -> dict[str, CompanyProfileRecord]:
        """Find the newest confirmed profile of each listing.

        :param symbols: tickers the stock data uses.
        :returns: profiles by ticker; tickers with none are missing.
        """
        async with self._async_sessionmaker() as session:
            company_profile_rows = await session.scalars(
                select(CompanyProfileRow)
                .ext(distinct_on(CompanyProfileRow.symbol))
                .where(CompanyProfileRow.symbol.in_(symbols), CompanyProfileRow.status == ProfileStatus.FOUND)
                .order_by(CompanyProfileRow.symbol, CompanyProfileRow.fetched_at.desc())
            )
            return {
                row.symbol: CompanyProfileRecord.model_validate(row, from_attributes=True)
                for row in company_profile_rows
                if row.symbol
            }

    async def find_by_keys(self, company_keys: list[str]) -> dict[str, CompanyProfileRecord]:
        """Find the confirmed profile of each company key.

        :param company_keys: keys of companies in mentions.
        :returns: profiles by key; keys with none confirmed are missing.
        """
        async with self._async_sessionmaker() as session:
            company_profile_rows = await session.scalars(
                select(CompanyProfileRow).where(
                    CompanyProfileRow.company_key.in_(company_keys), CompanyProfileRow.status == ProfileStatus.FOUND
                )
            )
            return {
                row.company_key: CompanyProfileRecord.model_validate(row, from_attributes=True)
                for row in company_profile_rows
            }

    async def list_confirmed(self) -> list[ConfirmedSpelling]:
        """List every spelling a stock listing confirmed.

        :returns: the spellings with their listing's ticker, by spelling.
        """
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(CompanyProfileRow.company_key, CompanyProfileRow.symbol)
                .where(CompanyProfileRow.status == ProfileStatus.FOUND)
                .order_by(CompanyProfileRow.company_key)
            )
            return [ConfirmedSpelling(key=company_key, symbol=symbol) for company_key, symbol in rows if symbol]

    async def list_waiting(
        self, found_before: datetime, not_found_before: datetime, limit: int
    ) -> list[CompanyToProfile]:
        """List companies that current results mention, with no profile or an old one.

        :param found_before: a profile of a listing found, fetched before it, is old.
        :param not_found_before: a "no listing found", fetched before it, is old.
        :param limit: how many at most.
        :returns: the companies, the most mentioned first, each with the listing confirmed before, if any.
        """
        newest_first = VideoRow.published_at.desc()
        # its own name, so the fresh-profile check below still correlates with the mention, not with this
        confirmed = aliased(CompanyProfileRow)
        has_fresh_profile = exists().where(
            CompanyProfileRow.company_key == MentionRow.company_key,
            or_(
                and_(CompanyProfileRow.status == ProfileStatus.FOUND, CompanyProfileRow.fetched_at >= found_before),
                and_(
                    CompanyProfileRow.status == ProfileStatus.NOT_FOUND,
                    CompanyProfileRow.fetched_at >= not_found_before,
                ),
            ),
        )
        async with self._async_sessionmaker() as session:
            rows = await session.execute(
                select(
                    MentionRow.company_key,
                    array_agg(aggregate_order_by(MentionRow.name, newest_first))[1],
                    array_agg(aggregate_order_by(MentionRow.ticker, newest_first))[1],
                    array_agg(aggregate_order_by(MentionRow.summary, newest_first))[1],
                    confirmed.symbol,
                )
                .join(ExtractionRow, ExtractionRow.id == MentionRow.extraction_id)
                .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
                # one profile per company at most: the key is the profile's primary key
                .outerjoin(
                    confirmed,
                    and_(confirmed.company_key == MentionRow.company_key, confirmed.status == ProfileStatus.FOUND),
                )
                .where(ExtractionRow.is_current, ~has_fresh_profile)
                .group_by(MentionRow.company_key, confirmed.symbol)
                .order_by(func.count().desc(), MentionRow.company_key)
                .limit(limit)
            )
            return [
                CompanyToProfile(key=key, name=name, ticker=ticker, summary=summary, symbol=symbol)
                for key, name, ticker, summary, symbol in rows
            ]
