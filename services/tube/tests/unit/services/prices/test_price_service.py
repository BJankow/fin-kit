import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import cast

from tube.repositories.prices import DailyPrice, PriceRepository, PriceSpan
from tube.services.prices import PriceService, PriceToFetch

today = datetime.now(UTC).date()
mentioned_at = datetime(2026, 11, 2, 18, tzinfo=UTC)


class FakePriceRepository:
    def __init__(self, price_spans: list[PriceSpan]) -> None:
        self.price_spans = price_spans
        self.saved: dict[str, list[DailyPrice]] = {}

    async def list_spans(self) -> list[PriceSpan]:
        return self.price_spans

    async def save(self, symbol: str, daily_prices: list[DailyPrice], source: str) -> None:
        self.saved[symbol] = daily_prices


def _list_waiting(first_day: date | None, last_day: date | None) -> list[PriceToFetch]:
    price_span = PriceSpan(symbol="SNT.WA", first_mentioned_at=mentioned_at, first_day=first_day, last_day=last_day)
    price_service = PriceService(cast(PriceRepository, FakePriceRepository([price_span])))
    return asyncio.run(price_service.list_waiting())


def test_a_listing_with_no_prices_is_fetched_from_a_week_before_its_first_mention() -> None:
    assert _list_waiting(None, None) == [PriceToFetch(symbol="SNT.WA", since=date(2026, 10, 26))]


def test_a_mention_older_than_the_prices_stored_fetches_from_before_it_again() -> None:
    assert _list_waiting(date(2026, 11, 20), today) == [PriceToFetch(symbol="SNT.WA", since=date(2026, 10, 26))]


def test_stored_prices_are_continued_from_their_newest_day_which_may_have_been_fetched_before_its_close() -> None:
    last_day = today - timedelta(days=3)
    assert _list_waiting(date(2026, 10, 27), last_day) == [PriceToFetch(symbol="SNT.WA", since=last_day)]


def test_a_listing_up_to_date_is_not_listed() -> None:
    assert _list_waiting(date(2026, 10, 27), today) == []
