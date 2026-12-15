from tube.enums import Action, Answer, Conviction, HoldingPeriod, Stance
from tube.schemas import Company, Quote


def _build_company(name: str, conviction: Conviction, quote_count: int, stance: Stance = Stance.BULLISH) -> Company:
    return Company(
        name=name,
        ticker=None,
        quotes=[Quote(text=f"quote {number}", timestamp_s=number) for number in range(quote_count)],
        key_points=[],
        risks=[],
        owns_it=Answer.UNCLEAR,
        paid_by_company=Answer.UNCLEAR,
        action=Action.NONE,
        holding_period=HoldingPeriod.NOT_STATED,
        summary="",
        conviction=conviction,
        stance=stance,
    )


def _order(companies: list[Company]) -> list[str]:
    return [company.name for company in sorted(companies, key=lambda company: company.prominence, reverse=True)]


def test_strong_words_come_first_then_more_quotes() -> None:
    companies = [
        _build_company("passing, many quotes", Conviction.PASSING, 5),
        _build_company("moderate, one quote", Conviction.MODERATE, 1),
        _build_company("strong, one quote", Conviction.STRONG, 1),
        _build_company("moderate, three quotes", Conviction.MODERATE, 3),
        _build_company("unclear", Conviction.UNCLEAR, 1),
    ]

    assert _order(companies) == [
        "strong, one quote",
        "moderate, three quotes",
        "moderate, one quote",
        "unclear",
        "passing, many quotes",
    ]


def test_an_opinion_comes_before_no_opinion_however_strongly_worded() -> None:
    companies = [
        _build_company("neutral, strong", Conviction.STRONG, 3, Stance.NEUTRAL),
        _build_company("unclear stance", Conviction.STRONG, 3, Stance.UNCLEAR),
        _build_company("bearish, passing", Conviction.PASSING, 1, Stance.BEARISH),
        _build_company("bullish, strong", Conviction.STRONG, 1, Stance.BULLISH),
    ]

    assert _order(companies)[:2] == ["bullish, strong", "bearish, passing"]
