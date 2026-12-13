from fastapi import APIRouter

from tube.repositories.extractions import MentionRecord
from tube.services.videos import VideoService


def build_router(video_service: VideoService) -> APIRouter:
    """Build the routes about companies.

    :param video_service: answers them.
    :returns: the router.
    """
    router = APIRouter(prefix="/companies", tags=["companies"])

    @router.get("/{company_key}/mentions")
    async def list_mentions(company_key: str) -> list[MentionRecord]:
        """List everything said about a company.

        \f
        :param company_key: ticker, such as SNT.WA, or the name when it has none.
        :returns: mentions, newest first; empty when there are none.
        """
        return await video_service.list_mentions(company_key)

    return router
