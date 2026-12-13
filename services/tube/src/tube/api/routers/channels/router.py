from typing import Annotated, Literal

from fastapi import APIRouter, Header, status

from tube.clients.youtube import ChannelNotFoundError, YoutubeUnavailableError
from tube.repositories.creators import CreatorRecord
from tube.services.channels import ChannelNotFollowedError, ChannelService

from .exceptions import ChannelNotFollowedHttp, ChannelNotFoundHttp, YoutubeUnavailableHttp
from .schemas.input import FollowChannel


def build_router(channel_service: ChannelService) -> APIRouter:
    """Build the routes about followed channels.

    :param channel_service: answers them.
    :returns: the router.
    """
    router = APIRouter(prefix="/channels", tags=["channels"])

    @router.get("")
    async def list_channels() -> list[CreatorRecord]:
        """List the followed channels.

        \f
        :returns: the channels by name.
        """
        return await channel_service.list_followed()

    @router.post("", status_code=status.HTTP_201_CREATED)
    async def follow_channel(
        follow_channel: FollowChannel,
        x_tube_action: Annotated[
            Literal["follow"],
            Header(description="Must be sent. A page from another site cannot, so it cannot spend your credit."),
        ],
    ) -> CreatorRecord:
        """Follow a channel. Its newest videos, up to 15, are read soon after, which costs money.

        \f
        :param follow_channel: the channel.
        :param x_tube_action: proof that the request does not come from another site.
        :returns: the channel.
        """
        try:
            return await channel_service.follow(follow_channel.link)
        except ChannelNotFoundError as error:
            raise ChannelNotFoundHttp from error
        except YoutubeUnavailableError as error:
            raise YoutubeUnavailableHttp from error

    # no header needed: browsers never let another site send DELETE without asking this one first
    @router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def unfollow_channel(channel_id: str) -> None:
        """Stop following a channel. Its videos and results stay.

        \f
        :param channel_id: YouTube channel ID.
        """
        try:
            await channel_service.unfollow(channel_id)
        except ChannelNotFollowedError as error:
            raise ChannelNotFollowedHttp from error

    return router
