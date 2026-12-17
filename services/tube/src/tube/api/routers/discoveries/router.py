from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query

from tube.clients.youtube import YoutubeUnavailableError
from tube.services.channels import (
    ChannelNotFollowedError,
    DiscoveryPreview,
    DiscoveryProgress,
    DiscoveryReport,
    DiscoveryRunningError,
    VideoDiscoverer,
)

from .exceptions import ChannelNotFollowedHttp, DiscoveryRunningHttp, YoutubeUnavailableHttp
from .schemas import DiscoverySpan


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

    @router.get("/current")
    async def get_current() -> DiscoveryProgress | None:
        """Say how far the discovery running now got, the hourly one included; null when none runs.

        \f
        :returns: the progress.
        """
        return video_discoverer.progress

    @router.get("/preview")
    async def preview_span(discovery_span: Annotated[DiscoverySpan, Query()]) -> DiscoveryPreview:
        """Say about how many videos a date span holds, saving nothing. Takes a few seconds a channel.

        \f
        :param discovery_span: the channel, or every followed one, and the days.
        :returns: about how many videos, and how many of them Tube already has.
        """
        try:
            return await video_discoverer.preview_span(
                discovery_span.channel_id, discovery_span.published_from, discovery_span.published_to
            )
        except ChannelNotFollowedError as error:
            raise ChannelNotFollowedHttp from error
        except YoutubeUnavailableError as error:
            raise YoutubeUnavailableHttp from error

    @router.post("/span")
    async def discover_span(
        discovery_span: DiscoverySpan,
        x_tube_action: Annotated[
            Literal["discover"],
            Header(description="Must be sent. A page from another site cannot, so it cannot set off discoveries."),
        ],
    ) -> DiscoveryReport:
        """Discover the videos of a date span and download captions. Answers when done: minutes a channel for a month.

        The videos are on hold for processing unless they are from the last week.

        \f
        :param discovery_span: the channel, or every followed one, and the days.
        :param x_tube_action: proof that the request does not come from another site.
        :returns: what the discovery did.
        """
        try:
            return await video_discoverer.discover_span(
                discovery_span.channel_id, discovery_span.published_from, discovery_span.published_to
            )
        except ChannelNotFollowedError as error:
            raise ChannelNotFollowedHttp from error
        except DiscoveryRunningError as error:
            raise DiscoveryRunningHttp from error
        except YoutubeUnavailableError as error:
            raise YoutubeUnavailableHttp from error

    return router
