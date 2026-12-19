from datetime import UTC, datetime
from typing import cast

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import JsonValue

from tube.api.routers import lookups
from tube.enums import LookupSource
from tube.repositories.lookups import Lookup
from tube.services.lookups import LookupService


class FakeLookupService:
    def __init__(self) -> None:
        self.kept: dict[tuple[LookupSource, str], JsonValue] = {}

    async def find(self, lookup_source: LookupSource, query: str) -> Lookup | None:
        if (lookup_source, query) not in self.kept:
            return None
        return Lookup(answer=self.kept[(lookup_source, query)], fetched_at=datetime(2026, 12, 19, tzinfo=UTC))

    async def save(self, lookup_source: LookupSource, query: str, answer: JsonValue) -> None:
        self.kept[(lookup_source, query)] = answer


def test_an_answer_is_kept_and_given_back_by_source_and_question() -> None:
    app = FastAPI()
    app.include_router(lookups.build_router(cast(LookupService, FakeLookupService())), prefix="/api")
    client = TestClient(app)
    question = {"query": "vanguard lifestrategy 60/40"}
    assert client.get("/api/lookups/yahoo_search", params=question).status_code == 404
    response = client.put("/api/lookups/yahoo_search", params=question, json={"answer": [{"symbol": "VNGA60.MI"}]})
    assert response.status_code == 204
    assert client.get("/api/lookups/yahoo_search", params=question).json()["answer"] == [{"symbol": "VNGA60.MI"}]
    assert client.get("/api/lookups/openfigi_search", params=question).status_code == 404
    assert client.get("/api/lookups/google", params=question).status_code == 422
