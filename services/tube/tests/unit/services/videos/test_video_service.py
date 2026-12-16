import asyncio
from datetime import UTC, datetime
from typing import cast

import pytest

from tube.enums import Answer, CompanyOrder, Conviction, HoldingPeriod, ProfileStatus, Stance
from tube.repositories.company_profiles import CompanyProfileRecord, CompanyProfileRepository
from tube.repositories.extractions import (
    CompanyRecord,
    ExtractionRepository,
    OpinionRecord,
    StanceCount,
    UnconfirmedCompany,
)
from tube.repositories.videos import VideoRepository
from tube.services.extractions import ExtractionService
from tube.services.videos import VideoService


def _build_company(symbol: str, videos: int, bullish: int, bearish: int, day: int) -> CompanyRecord:
    stances = {
        Stance.BULLISH: StanceCount(videos=bullish, creators=1),
        Stance.BEARISH: StanceCount(videos=bearish, creators=1),
    }
    return CompanyRecord(
        key=symbol,
        name=f"as said: {symbol}",
        ticker=None,
        summary="",
        videos=videos,
        creators=1,
        last_mentioned_at=datetime(2026, 12, day, tzinfo=UTC),
        stances={stance: count for stance, count in stances.items() if count.videos},
        opinions=[],
        profile=None,
    )


def _build_profile(symbol: str, name: str) -> CompanyProfileRecord:
    return CompanyProfileRecord(
        status=ProfileStatus.FOUND,
        symbol=symbol,
        name=name,
        exchange="WSE",
        sector=None,
        industry=None,
        description=None,
        currency=None,
        market_cap=None,
        beta=None,
        trailing_pe=None,
        source="yahoo_finance",
        company_key=symbol,
        fetched_at=datetime(2026, 12, 15, tzinfo=UTC),
    )


_opinion = OpinionRecord(
    stance=Stance.BULLISH,
    conviction=Conviction.STRONG,
    holding_period=HoldingPeriod.LONG,
    paid_by_company=Answer.NO,
    risks=[],
    video_id="video1",
    video_title="Title",
    creator_name="Creator",
    published_at=datetime(2026, 12, 1, tzinfo=UTC),
    timestamp_s=125,
)


class FakeExtractionRepository:
    async def list_companies(self, published_after: datetime | None = None) -> list[CompanyRecord]:
        return [
            _build_company("PRA.WA", videos=5, bullish=5, bearish=0, day=1),
            _build_company("DIS.WA", videos=8, bullish=5, bearish=3, day=3),
            _build_company("ACP.WA", videos=1, bullish=1, bearish=0, day=2),
        ]

    async def list_opinions(self, published_after: datetime | None = None) -> dict[str, list[OpinionRecord]]:
        return {"PRA.WA": [_opinion]}

    async def list_unconfirmed(self, published_after: datetime | None = None) -> list[UnconfirmedCompany]:
        return [UnconfirmedCompany(key="x", name="X", ticker=None, videos=1, status=None, checked_at=None)]


class FakeCompanyProfileRepository:
    async def find_by_symbols(self, symbols: list[str]) -> dict[str, CompanyProfileRecord]:
        names = {"PRA.WA": "Praised S.A.", "DIS.WA": "Disputed S.A.", "ACP.WA": "asseco Poland S.A."}
        return {symbol: _build_profile(symbol, names[symbol]) for symbol in symbols}


def _build_video_service() -> VideoService:
    return VideoService(
        cast(VideoRepository, None),
        cast(ExtractionRepository, FakeExtractionRepository()),
        cast(CompanyProfileRepository, FakeCompanyProfileRepository()),
        cast(ExtractionService, None),
    )


@pytest.mark.parametrize(
    ("company_order", "symbols"),
    [
        (CompanyOrder.VIDEOS, ["DIS.WA", "PRA.WA", "ACP.WA"]),
        (CompanyOrder.BALANCE, ["PRA.WA", "DIS.WA", "ACP.WA"]),
        (CompanyOrder.LATEST, ["DIS.WA", "ACP.WA", "PRA.WA"]),
        (CompanyOrder.NAME, ["ACP.WA", "DIS.WA", "PRA.WA"]),
    ],
)
def test_companies_are_sorted_as_asked(company_order: CompanyOrder, symbols: list[str]) -> None:
    company_list = asyncio.run(_build_video_service().list_companies(company_order=company_order))
    assert [company_record.key for company_record in company_list.companies] == symbols


def test_a_company_shows_its_listings_name_and_ticker() -> None:
    company_list = asyncio.run(_build_video_service().list_companies())
    assert {company.shown_name for company in company_list.companies} >= {"Praised S.A.", "asseco Poland S.A."}
    assert {company.shown_ticker for company in company_list.companies} == {"PRA.WA", "DIS.WA", "ACP.WA"}
    assert [company.name for company in company_list.unconfirmed] == ["X"]


def test_every_word_must_be_in_the_name_or_ticker() -> None:
    video_service = _build_video_service()
    assert [company.key for company in asyncio.run(video_service.list_companies(find="poland ACP")).companies] == [
        "ACP.WA"
    ]
    assert asyncio.run(video_service.list_companies(find="praised asseco")).companies == []


def test_each_company_gets_its_own_opinions() -> None:
    company_list = asyncio.run(_build_video_service().list_companies())
    assert {company.key: company.opinions for company in company_list.companies} == {
        "PRA.WA": [_opinion],
        "DIS.WA": [],
        "ACP.WA": [],
    }
