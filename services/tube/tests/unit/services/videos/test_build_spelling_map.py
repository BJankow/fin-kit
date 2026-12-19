from collections.abc import Callable
from datetime import UTC, datetime

from tube.enums import ProfileStatus
from tube.repositories.company_profiles import CompanyProfileRecord
from tube.schemas import Company, CompanyDraft, InsightDraft, TranscriptLine
from tube.services.extractions import InsightChecker
from tube.services.videos import build_spelling_map

from ...conftest import real_quote


def _listing(name: str) -> CompanyProfileRecord:
    return CompanyProfileRecord(
        status=ProfileStatus.FOUND,
        symbol="X.WA",
        name=name,
        exchange="Warsaw",
        sector=None,
        industry=None,
        description=None,
        currency=None,
        market_cap=None,
        beta=None,
        trailing_pe=None,
        source="yahoo_finance",
        company_key="X",
        fetched_at=datetime(2026, 12, 15, tzinfo=UTC),
    )


def _company(build_company_draft: Callable[..., CompanyDraft], insight_draft: InsightDraft, name: str) -> Company:
    draft = insight_draft.model_copy(update={"companies": [build_company_draft(name, "X", [real_quote])]})
    return InsightChecker().check(draft, [TranscriptLine(start_s=10, text=real_quote)]).insight.companies[0]


def test_a_misspelling_maps_to_the_listings_short_name(
    build_company_draft: Callable[..., CompanyDraft], insight_draft: InsightDraft
) -> None:
    company = _company(build_company_draft, insight_draft, "Synectic S.A.")
    spelling_map = build_spelling_map({company.key: _listing("Synektik Spólka Akcyjna")}, [company])
    assert spelling_map["Synectic S.A."] == "Synektik"
    assert spelling_map["Synectic"] == "Synektik"


def test_an_abbreviation_or_a_part_of_the_name_is_not_a_misspelling(
    build_company_draft: Callable[..., CompanyDraft], insight_draft: InsightDraft
) -> None:
    abbreviation = _company(build_company_draft, insight_draft, "PZU")
    part = _company(build_company_draft, insight_draft, "Asbis")
    assert build_spelling_map({abbreviation.key: _listing("Powszechny Zaklad Ubezpieczen SA")}, [abbreviation]) == {}
    assert build_spelling_map({part.key: _listing("ASBISc Enterprises Plc")}, [part]) == {}
