from tube.clients.youtube import YoutubeClient
from tube.repositories.creators import CreatorRecord, CreatorRepository, CreatorSummary

from .exceptions import ChannelNotFollowedError


class ChannelService:
    """Keeps the list of followed channels."""

    def __init__(self, youtube_client: YoutubeClient, creator_repository: CreatorRepository) -> None:
        """Create the service.

        :param youtube_client: finds a channel by its link.
        :param creator_repository: holds the list.
        """
        self._youtube_client = youtube_client
        self._creator_repository = creator_repository

    async def list_followed(self) -> list[CreatorRecord]:
        """List the followed channels.

        :returns: the channels by name.
        """
        return await self._creator_repository.list_followed()

    async def list_summaries(self) -> list[CreatorSummary]:
        """List the channels worth browsing, with numbers about their videos.

        :returns: the followed channels first, then the removed ones that left videos.
        """
        return await self._creator_repository.list_summaries()

    async def follow(self, channel_link: str) -> CreatorRecord:
        """Follow a channel.

        .. note:: Its newest videos get their captions at the next discovery, and Windmill's reader processes them after.

        :param channel_link: link to the channel, its @name or its ID.
        :returns: the channel.
        :raises ChannelNotFoundError: when there is no such channel.
        :raises YoutubeUnavailableError: when YouTube cannot be asked.
        """
        channel_id = await self._youtube_client.find_channel_id(channel_link)
        channel_feed = await self._youtube_client.fetch_feed(channel_id)
        creator_record = CreatorRecord(id=channel_id, name=channel_feed.name)
        await self._creator_repository.follow(creator_record)
        return creator_record

    async def unfollow(self, channel_id: str) -> None:
        """Stop following a channel. Its videos and results stay.

        :param channel_id: YouTube channel ID.
        :raises ChannelNotFollowedError: when it is not followed.
        """
        if not await self._creator_repository.unfollow(channel_id):
            raise ChannelNotFollowedError(channel_id)
