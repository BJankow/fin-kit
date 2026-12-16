import asyncio
from datetime import UTC, date, datetime
from typing import cast

from tube.enums import Answer, CompanyOrder, Conviction, HoldingPeriod, Period, RiskFlag, Signal, Stance
from tube.repositories.extractions import CompanyRecord, OpinionRecord, StanceCount
from tube.repositories.prices import DailyPrice, PriceRepository
from tube.services.signals import CompanySignal, SignalService
from tube.services.videos import CompanyList, VideoService

# trading days: the 5th and 6th are a weekend
trading_days = [date(2026, 12, day) for day in (1, 2, 3, 4, 7, 8)]


def _opinion(video_id: str, day: int, stance: Stance, paid: Answer = Answer.NO) -> OpinionRecord:
    return OpinionRecord(
        stance=stance,
        conviction=Conviction.MODERATE,
        holding_period=HoldingPeriod.LONG,
        paid_by_company=paid,
        risks=[],
        video_id=video_id,
        video_title=video_id,
        creator_name="Creator",
        published_at=datetime(2026, 12, day, 18, tzinfo=UTC),
        timestamp_s=0,
    )


def _company(symbol: str, opinions: list[OpinionRecord]) -> CompanyRecord:
    stances = {}
    for stance in Stance:
        videos = sum(opinion.stance == stance for opinion in opinions)
        if videos:
            stances[stance] = StanceCount(videos=videos, creators=1)
    return CompanyRecord(
        key=symbol,
        name=symbol,
        ticker=symbol,
        summary="",
        videos=len(opinions),
        creators=1,
        last_mentioned_at=max(opinion.published_at for opinion in opinions),
        stances=stances,
        opinions=opinions,
        profile=None,
    )


class FakeVideoService:
    def __init__(self, company_records: list[CompanyRecord]) -> None:
        self.company_records = company_records

    async def list_companies(self, period: Period, company_order: CompanyOrder) -> CompanyList:
        return CompanyList(companies=self.company_records, unconfirmed=[])


class FakePriceRepository:
    def __init__(self, closes: dict[str, list[float]]) -> None:
        self.closes = {
            symbol: [
                DailyPrice(day=day, close=close, adjusted_close=close)
                for day, close in zip(trading_days, values, strict=False)
            ]
            for symbol, values in closes.items()
        }

    async def list_closes(self, symbols: list[str], since: date) -> dict[str, list[DailyPrice]]:
        return {symbol: self.closes[symbol] for symbol in symbols if symbol in self.closes}


def _list_company_signals(company_records: list[CompanyRecord], closes: dict[str, list[float]]) -> list[CompanySignal]:
    signal_service = SignalService(
        cast(VideoService, FakeVideoService(company_records)), cast(PriceRepository, FakePriceRepository(closes))
    )
    return asyncio.run(signal_service.list_company_signals())


def test_a_price_below_the_bullish_calls_is_cheaper_than_praised_with_a_weekend_call_at_fridays_close() -> None:
    praised = _company("DOWN", [_opinion("a", 1, Stance.BULLISH), _opinion("b", 5, Stance.BULLISH)])
    (company_signal,) = _list_company_signals([praised], {"DOWN": [100, 100, 100, 100, 90, 90]})
    assert company_signal.call_prices["b"].day == date(2026, 12, 4)
    assert round(company_signal.change_since_praised or 0, 3) == -0.1
    assert company_signal.signals == [Signal.CHEAPER_THAN_PRAISED]
    assert company_signal.marks == {date(2026, 12, 1): Stance.BULLISH, date(2026, 12, 4): Stance.BULLISH}


def test_a_newest_video_less_bullish_turns_the_opinion_and_a_rise_ran_up() -> None:
    opinions = [_opinion("a", 1, Stance.BULLISH), _opinion("b", 2, Stance.BULLISH), _opinion("c", 7, Stance.NEUTRAL)]
    (company_signal,) = _list_company_signals([_company("UP", opinions)], {"UP": [100, 100, 100, 110, 110, 110]})
    assert company_signal.signals == [Signal.OPINION_TURNING, Signal.RAN_UP_SINCE_PRAISED]
    assert (company_signal.praised_price, company_signal.newest_score, company_signal.older_score) == (100, 0, 1)


def test_signals_come_first_the_biggest_drop_first_and_flags_say_one_voice_and_payment() -> None:
    quiet = _company("QUIET", [_opinion("q", 1, Stance.BULLISH)])
    small_drop = _company("SMALL", [_opinion("s", 1, Stance.BULLISH)])
    big_drop = _company("BIG", [_opinion("g", 1, Stance.BULLISH, paid=Answer.YES)])
    company_signals = _list_company_signals(
        [quiet, small_drop, big_drop], {"QUIET": [100, 101], "SMALL": [100, 94], "BIG": [100, 70]}
    )
    assert [company_signal.company.key for company_signal in company_signals] == ["BIG", "SMALL", "QUIET"]
    assert company_signals[0].flags == [RiskFlag.ONE_VOICE, RiskFlag.PAYS_CREATOR]
    assert company_signals[0].horizon == HoldingPeriod.LONG


def test_no_price_yet_gives_no_change_and_no_signal() -> None:
    (company_signal,) = _list_company_signals([_company("NEW", [_opinion("n", 1, Stance.BULLISH)])], {})
    assert (company_signal.change_since_praised, company_signal.signals, company_signal.latest_price) == (
        None,
        [],
        None,
    )
