import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast

from pydantic import JsonValue

from tube.enums import LookupSource
from tube.repositories.lookups import Lookup, LookupRepository
from tube.services.lookups import LookupService


class FakeLookupRepository:
    def __init__(self) -> None:
        self.fetched_after: datetime | None = None
        self.saved: dict[tuple[LookupSource, str], JsonValue] = {}

    async def find(self, lookup_source: LookupSource, query: str, fetched_after: datetime) -> Lookup | None:
        self.fetched_after = fetched_after
        return None

    async def save(self, lookup_source: LookupSource, query: str, answer: JsonValue) -> None:
        self.saved[(lookup_source, query)] = answer


def test_an_answer_is_kept_for_a_month() -> None:
    fake_lookup_repository = FakeLookupRepository()
    lookup_service = LookupService(cast(LookupRepository, fake_lookup_repository))
    assert asyncio.run(lookup_service.find(LookupSource.WIKIDATA_LISTINGS, "pzu")) is None
    assert fake_lookup_repository.fetched_after is not None
    age = datetime.now(UTC) - fake_lookup_repository.fetched_after
    assert timedelta(days=30) <= age < timedelta(days=30, minutes=1)
    asyncio.run(lookup_service.save(LookupSource.WIKIDATA_LISTINGS, "pzu", {"Q1": ["PZU.WA"]}))
    assert fake_lookup_repository.saved == {(LookupSource.WIKIDATA_LISTINGS, "pzu"): {"Q1": ["PZU.WA"]}}
