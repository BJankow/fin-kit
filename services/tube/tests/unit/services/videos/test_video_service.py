import asyncio
from datetime import UTC, datetime
from typing import cast

import pytest

from tube.enums import CompanyOrder, Stance
from tube.repositories.extractions import CompanyRecord, ExtractionRepository, StanceCount
from tube.repositories.videos import VideoRepository
from tube.services.extractions import ExtractionService
from tube.services.videos import VideoService


def _build_company(name: str, videos: int, bullish: int, bearish: int, day: int) -> CompanyRecord:
    stances = {
        Stance.BULLISH: StanceCount(videos=bullish, creators=1),
        Stance.BEARISH: StanceCount(videos=bearish, creators=1),
    }
    return CompanyRecord(
        key=name.upper(),
        name=name,
        ticker=f"{name[:3].upper()}.WA",
        summary="",
        videos=videos,
        creators=1,
        last_mentioned_at=datetime(2026, 12, day, tzinfo=UTC),
        stances={stance: count for stance, count in stances.items() if count.videos},
    )


class FakeExtractionRepository:
    async def list_companies(self, published_after: datetime | None = None) -> list[CompanyRecord]:
        return [
            _build_company("Praised", videos=5, bullish=5, bearish=0, day=1),
            _build_company("Disputed", videos=8, bullish=5, bearish=3, day=3),
            _build_company("asseco", videos=1, bullish=1, bearish=0, day=2),
        ]


def _build_video_service() -> VideoService:
    return VideoService(
        cast(VideoRepository, None),
        cast(ExtractionRepository, FakeExtractionRepository()),
        cast(ExtractionService, None),
    )


@pytest.mark.parametrize(
    ("company_order", "names"),
    [
        (CompanyOrder.VIDEOS, ["Disputed", "Praised", "asseco"]),
        (CompanyOrder.BALANCE, ["Praised", "Disputed", "asseco"]),
        (CompanyOrder.LATEST, ["Disputed", "asseco", "Praised"]),
        (CompanyOrder.NAME, ["asseco", "Disputed", "Praised"]),
    ],
)
def test_companies_are_sorted_as_asked(company_order: CompanyOrder, names: list[str]) -> None:
    company_records = asyncio.run(_build_video_service().list_companies(company_order=company_order))
    assert [company_record.name for company_record in company_records] == names


def test_every_word_must_be_in_the_name_or_ticker() -> None:
    video_service = _build_video_service()
    assert [company.name for company in asyncio.run(video_service.list_companies(find="PRA wa"))] == ["Praised"]
    assert asyncio.run(video_service.list_companies(find="praised asseco")) == []
