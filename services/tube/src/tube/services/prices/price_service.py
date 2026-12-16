from datetime import UTC, datetime, timedelta

from tube.repositories.prices import DailyPrice, PriceRepository

from .schemas import PriceToFetch

# the close before a video is its price at the mention: a week back reaches one over weekends and holidays
_LEAD = timedelta(days=7)


class PriceService:
    """Keeps the daily prices of the listings that confirmed a company, from before its first mention on."""

    def __init__(self, price_repository: PriceRepository) -> None:
        """Create the service.

        :param price_repository: holds the prices.
        """
        self._price_repository = price_repository

    async def list_waiting(self) -> list[PriceToFetch]:
        """List listings with days missing, and the first day to fetch for each.

        :returns: listings with no prices, or with fewer than a mention now needs, from a week before their first
            mention; listings already stored, from their newest day on, which may have been fetched before its close.
        """
        today = datetime.now(UTC).date()
        prices_to_fetch = []
        for price_span in await self._price_repository.list_spans():
            first_mentioned_on = price_span.first_mentioned_at.date()
            # compared with the mention day itself, not a week before: that day may have no trading at all
            if price_span.first_day is None or price_span.last_day is None or price_span.first_day > first_mentioned_on:
                since = first_mentioned_on - _LEAD
            elif price_span.last_day < today:
                since = price_span.last_day
            else:
                continue
            prices_to_fetch.append(PriceToFetch(symbol=price_span.symbol, since=since))
        return prices_to_fetch

    async def save(self, symbol: str, daily_prices: list[DailyPrice], source: str) -> None:
        """Store a listing's prices, replacing those of the same days.

        :param symbol: ticker the stock data uses.
        :param daily_prices: one per trading day.
        :param source: where they came from, such as yahoo_finance.
        """
        await self._price_repository.save(symbol, daily_prices, source)
