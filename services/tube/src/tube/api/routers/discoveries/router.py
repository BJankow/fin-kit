from typing import Annotated, Literal

from fastapi import APIRouter, Header

from tube.services.channels import DiscoveryReport, DiscoveryRunningError, VideoDiscoverer

from .exceptions import DiscoveryRunningHttp


def build_router(video_discoverer: VideoDiscoverer) -> APIRouter:
    """Build the route that discovers new videos of the followed channels.

    :param video_discoverer: runs the discovery.
    :returns: the router.
    """
    router = APIRouter(prefix="/discoveries", tags=["discoveries"])

    @router.post("")
    async def discover_videos(
        x_tube_action: Annotated[
            Literal["discover"],
            Header(description="Must be sent. A page from another site cannot, so it cannot set off discoveries."),
        ],
    ) -> DiscoveryReport:
        """Discover each followed channel's new videos once and download their captions. Answers when done, which can take long.

        \f
        :param x_tube_action: proof that the request does not come from another site.
        :returns: what the discovery did.
        """
        try:
            return await video_discoverer.discover_once()
        except DiscoveryRunningError as error:
            raise DiscoveryRunningHttp from error

    return router
