from fastapi import APIRouter

from tube.repositories.extractions import MentionRecord
from tube.services.videos import VideoService


def build_router(video_service: VideoService) -> APIRouter:
    """Build the routes about the companies the Signals tab lists.

    :param video_service: answers what was said about them.
    :returns: the router.
    """
    router = APIRouter(prefix="/signals", tags=["signals"])

    @router.get("/{symbol}/mentions")
    async def list_mentions(symbol: str) -> list[MentionRecord]:
        """List everything said about a company, under every spelling its listing confirmed.

        \f
        :param symbol: the ticker of the listing that confirmed it, such as SNT.WA.
        :returns: mentions, newest first; empty when there are none.
        """
        return await video_service.list_mentions(symbol)

    return router
