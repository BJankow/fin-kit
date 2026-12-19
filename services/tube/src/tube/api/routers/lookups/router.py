from fastapi import APIRouter, Query, status

from tube.enums import LookupSource
from tube.repositories.lookups import Lookup
from tube.services.lookups import LookupService

from .exceptions import LookupNotKeptHttp
from .schemas import LookupAnswer


def build_router(lookup_service: LookupService) -> APIRouter:
    """Build the routes that keep public services' answers for the company check.

    :param lookup_service: keeps the answers.
    :returns: the router.
    """
    router = APIRouter(prefix="/lookups", tags=["lookups"])

    @router.get("/{lookup_source}")
    async def find_lookup(
        lookup_source: LookupSource, query: str = Query(..., description="What was asked, such as a company's name.")
    ) -> Lookup:
        """Give the kept answer to a question, if it is less than a month old.

        \f
        :param lookup_source: who was asked.
        :param query: what was asked.
        :returns: the answer.
        """
        lookup = await lookup_service.find(lookup_source, query)
        if lookup is None:
            raise LookupNotKeptHttp
        return lookup

    @router.put("/{lookup_source}", status_code=status.HTTP_204_NO_CONTENT)
    async def save_lookup(
        lookup_source: LookupSource,
        lookup_answer: LookupAnswer,
        query: str = Query(..., description="What was asked, such as a company's name."),
    ) -> None:
        """Keep a public service's answer to a question, replacing the one before.

        \f
        :param lookup_source: who was asked.
        :param lookup_answer: what it answered.
        :param query: what was asked.
        """
        await lookup_service.save(lookup_source, query, lookup_answer.answer)

    return router
