from datetime import UTC, datetime, timedelta

from pydantic import JsonValue

from tube.enums import LookupSource
from tube.repositories.lookups import Lookup, LookupRepository

# as long as a company profile: names, other names and listings change about as slowly
_LOOKUP_LIFETIME = timedelta(days=30)


class LookupService:
    """Keeps public services' answers to the company check's questions for a month, so they are asked once."""

    def __init__(self, lookup_repository: LookupRepository) -> None:
        """Create the service.

        :param lookup_repository: holds the answers.
        """
        self._lookup_repository = lookup_repository

    async def find(self, lookup_source: LookupSource, query: str) -> Lookup | None:
        """Find the answer to a question, if it is less than a month old.

        :param lookup_source: who was asked.
        :param query: what was asked.
        :returns: the answer; None when the service has to be asked.
        """
        return await self._lookup_repository.find(lookup_source, query, datetime.now(UTC) - _LOOKUP_LIFETIME)

    async def save(self, lookup_source: LookupSource, query: str, answer: JsonValue) -> None:
        """Keep an answer, replacing the one before.

        :param lookup_source: who was asked.
        :param query: what was asked.
        :param answer: what it answered.
        """
        await self._lookup_repository.save(lookup_source, query, answer)
