from tube.enums import Action, Answer, Conviction, HoldingPeriod, Stance
from tube.schemas import Company, Quote


def _build_company(name: str, conviction: Conviction, quote_count: int) -> Company:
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
        stance=Stance.NEUTRAL,
    )


def test_strong_words_come_first_then_more_quotes() -> None:
    companies = [
        _build_company("passing, many quotes", Conviction.PASSING, 5),
        _build_company("moderate, one quote", Conviction.MODERATE, 1),
        _build_company("strong, one quote", Conviction.STRONG, 1),
        _build_company("moderate, three quotes", Conviction.MODERATE, 3),
        _build_company("unclear", Conviction.UNCLEAR, 1),
    ]

    ordered = sorted(companies, key=lambda company: company.prominence, reverse=True)

    assert [company.name for company in ordered] == [
        "strong, one quote",
        "moderate, three quotes",
        "moderate, one quote",
        "unclear",
        "passing, many quotes",
    ]
