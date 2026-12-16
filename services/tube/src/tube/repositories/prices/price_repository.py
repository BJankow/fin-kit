from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tube.db.models import CompanyProfileRow, ExtractionRow, MentionRow, PriceRow, VideoRow
from tube.enums import ProfileStatus

from .schemas import DailyPrice, PriceSpan


class PriceRepository:
    """Stores the daily closing prices of the listings that confirmed a company."""

    def __init__(self, async_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        """Create the repository.

        :param async_sessionmaker: opens a session for each call.
        """
        self._async_sessionmaker = async_sessionmaker

    async def save(self, symbol: str, daily_prices: list[DailyPrice], source: str) -> None:
        """Store a listing's prices, replacing those of the same days.

        :param symbol: ticker the stock data uses.
        :param daily_prices: one per trading day.
        :param source: where they came from, such as yahoo_finance.
        """
        if not daily_prices:
            return
        fetched_at = datetime.now(UTC)
        rows = [
            {"symbol": symbol, **daily_price.model_dump(), "source": source, "fetched_at": fetched_at}
            for daily_price in daily_prices
        ]
        statement = insert(PriceRow).values(rows)
        async with self._async_sessionmaker.begin() as session:
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[PriceRow.symbol, PriceRow.day],
                    set_={
                        "close": statement.excluded.close,
                        "adjusted_close": statement.excluded.adjusted_close,
                        "source": statement.excluded.source,
                        "fetched_at": statement.excluded.fetched_at,
                    },
                )
            )

    async def list_closes(self, symbols: list[str], since: date) -> dict[str, list[DailyPrice]]:
        """List listings' daily prices from a day on.

        :param symbols: tickers the stock data uses.
        :param since: the first day.
        :returns: prices by ticker, the oldest day first; tickers with none are missing.
        """
        async with self._async_sessionmaker() as session:
            price_rows = await session.scalars(
                select(PriceRow)
                .where(PriceRow.symbol.in_(symbols), PriceRow.day >= since)
                .order_by(PriceRow.symbol, PriceRow.day)
            )
            closes: dict[str, list[DailyPrice]] = {}
            for price_row in price_rows:
                closes.setdefault(price_row.symbol, []).append(
                    DailyPrice.model_validate(price_row, from_attributes=True)
                )
            return closes

    async def list_spans(self) -> list[PriceSpan]:
        """List every confirmed listing a current result mentions, with the days of its prices stored.

        :returns: the listings, by ticker.
        """
        async with self._async_sessionmaker() as session:
            mentioned = await session.execute(
                select(CompanyProfileRow.symbol, func.min(VideoRow.published_at))
                .join(MentionRow, MentionRow.company_key == CompanyProfileRow.company_key)
                .join(ExtractionRow, ExtractionRow.id == MentionRow.extraction_id)
                .join(VideoRow, VideoRow.id == ExtractionRow.video_id)
                .where(
                    ExtractionRow.is_current,
                    CompanyProfileRow.status == ProfileStatus.FOUND,
                    CompanyProfileRow.symbol.is_not(None),
                )
                .group_by(CompanyProfileRow.symbol)
                .order_by(CompanyProfileRow.symbol)
            )
            stored = await session.execute(
                select(PriceRow.symbol, func.min(PriceRow.day), func.max(PriceRow.day)).group_by(PriceRow.symbol)
            )
            days = {symbol: (first_day, last_day) for symbol, first_day, last_day in stored}
            return [
                PriceSpan(
                    symbol=symbol,
                    first_mentioned_at=first_mentioned_at,
                    first_day=days.get(symbol, (None, None))[0],
                    last_day=days.get(symbol, (None, None))[1],
                )
                for symbol, first_mentioned_at in mentioned
                if symbol
            ]
