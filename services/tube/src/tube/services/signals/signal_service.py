from collections import Counter
from datetime import timedelta
from statistics import mean

from tube.enums import Answer, CompanyOrder, HoldingPeriod, Period, RiskFlag, Signal, Stance
from tube.repositories.extractions import CompanyRecord, OpinionRecord
from tube.repositories.prices import DailyPrice, PriceRepository
from tube.services.videos import VideoService

from .schemas import CompanySignal

# a move smaller than this is daily noise for most shares, not a change since the call
_MOVE = 0.05
# beta: how much it swings against the market; 1.5 swings half again as much
_BIG_SWINGS = 1.5
# the close before a video is its price at the call: a week back reaches one over weekends and holidays
_LEAD = timedelta(days=7)
_STANCE_SCORE = {Stance.BULLISH: 1, Stance.BEARISH: -1}
_SIGNAL_ORDER = [Signal.CHEAPER_THAN_PRAISED, Signal.OPINION_TURNING, Signal.RAN_UP_SINCE_PRAISED]


class SignalService:
    """Sets what the videos say about each company against its price, so what stands out shows first."""

    def __init__(self, video_service: VideoService, price_repository: PriceRepository) -> None:
        """Create the service.

        :param video_service: gives the confirmed companies and their opinions.
        :param price_repository: gives their daily prices.
        """
        self._video_service = video_service
        self._price_repository = price_repository

    async def list_company_signals(self, period: Period = Period.QUARTER) -> list[CompanySignal]:
        """List every confirmed company with an opinion in the period, set against its price.

        :param period: counts only videos published within it.
        :returns: the companies, those with a signal first (cheaper than praised, the biggest drop first; then opinion turning;
            then ran up), then the rest by best opinion.
        """
        company_records = (await self._video_service.list_companies(period, CompanyOrder.BALANCE)).companies
        opinion_days = [opinion.published_at.date() for record in company_records for opinion in record.opinions]
        if not opinion_days:
            return []
        closes = await self._price_repository.list_closes(
            [company_record.key for company_record in company_records], min(opinion_days) - _LEAD
        )
        company_signals = [
            self._to_company_signal(company_record, closes.get(company_record.key, []))
            for company_record in company_records
        ]
        return sorted(company_signals, key=_order)

    def _to_company_signal(self, company_record: CompanyRecord, prices: list[DailyPrice]) -> CompanySignal:
        call_prices = {
            opinion.video_id: price
            for opinion in company_record.opinions
            if (price := _close_on(prices, opinion)) is not None
        }
        bullish_calls = [
            call_prices[opinion.video_id].adjusted_close
            for opinion in company_record.opinions
            if opinion.stance == Stance.BULLISH and opinion.video_id in call_prices
        ]
        praised_price = mean(bullish_calls) if bullish_calls else None
        change = prices[-1].adjusted_close / praised_price - 1 if prices and praised_price else None
        newest_score, older_score = _scores(company_record.opinions)
        return CompanySignal(
            company=company_record,
            prices=prices,
            call_prices=call_prices,
            # on the day of the close used, so a video from a weekend still marks the line
            marks={
                call_prices[opinion.video_id].day: opinion.stance
                for opinion in reversed(company_record.opinions)
                if opinion.video_id in call_prices
            },
            praised_price=praised_price,
            newest_score=newest_score,
            older_score=older_score,
            change_since_praised=change,
            signals=_signals(company_record, change, newest_score, older_score),
            horizon=_horizon(company_record.opinions),
            flags=_flags(company_record),
        )


def _close_on(prices: list[DailyPrice], opinion: OpinionRecord) -> DailyPrice | None:
    before = [price for price in prices if price.day <= opinion.published_at.date()]
    return before[-1] if before else None


def _scores(opinions: list[OpinionRecord]) -> tuple[int | None, float | None]:
    newest_first = sorted(opinions, key=lambda opinion: opinion.published_at, reverse=True)
    if not newest_first:
        return None, None
    newest, *older = (_STANCE_SCORE.get(opinion.stance, 0) for opinion in newest_first)
    return newest, mean(older) if older else None


def _signals(
    company_record: CompanyRecord, change: float | None, newest_score: int | None, older_score: float | None
) -> list[Signal]:
    signals = []
    if company_record.balance > 0 and change is not None and change <= -_MOVE:
        signals.append(Signal.CHEAPER_THAN_PRAISED)
    # half a step: one neutral after bullish ones turns, one bearish among many bullish ones too
    if newest_score is not None and older_score is not None and newest_score <= older_score - 0.5:
        signals.append(Signal.OPINION_TURNING)
    if company_record.balance > 0 and change is not None and change >= _MOVE:
        signals.append(Signal.RAN_UP_SINCE_PRAISED)
    return signals


def _horizon(opinions: list[OpinionRecord]) -> HoldingPeriod | None:
    said = Counter(
        opinion.holding_period
        for opinion in opinions
        if opinion.stance in _STANCE_SCORE and opinion.holding_period != HoldingPeriod.NOT_STATED
    )
    return said.most_common(1)[0][0] if said else None


def _flags(company_record: CompanyRecord) -> list[RiskFlag]:
    flags = []
    if company_record.creators == 1:
        flags.append(RiskFlag.ONE_VOICE)
    if any(opinion.paid_by_company == Answer.YES for opinion in company_record.opinions):
        flags.append(RiskFlag.PAYS_CREATOR)
    profile = company_record.profile
    if profile and profile.beta is not None and profile.beta > _BIG_SWINGS:
        flags.append(RiskFlag.BIG_SWINGS)
    return flags


def _order(company_signal: CompanySignal) -> tuple[int, float, int]:
    first_signal = min((_SIGNAL_ORDER.index(signal) for signal in company_signal.signals), default=len(_SIGNAL_ORDER))
    change = company_signal.change_since_praised
    # within cheaper than praised, the biggest drop first; elsewhere by best opinion
    by_change = change if change is not None and first_signal == 0 else 0.0
    return first_signal, by_change, -company_signal.company.balance
