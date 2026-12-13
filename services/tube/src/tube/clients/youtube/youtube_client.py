import asyncio
from datetime import datetime

import feedparser
import httpx
from requests import RequestException
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException

from tube.schemas import TranscriptLine

from .exceptions import YoutubeUnavailableError
from .schemas import ChannelFeed, FeedVideo


class YoutubeClient:
    """Reads channel feeds and video captions, without an account or key."""

    _feed_url = "https://www.youtube.com/feeds/videos.xml"
    _languages = ("pl", "en")

    def __init__(self, http_client: httpx.AsyncClient, transcript_api: YouTubeTranscriptApi) -> None:
        """Create the client.

        :param http_client: client for the feeds.
        :param transcript_api: client for the captions.
        """
        self._http_client = http_client
        self._transcript_api = transcript_api

    async def fetch_feed(self, channel_id: str) -> ChannelFeed:
        """Fetch a channel's newest videos.

        :param channel_id: YouTube channel ID.
        :returns: the channel and its videos, without Shorts.
        :raises YoutubeUnavailableError: when the feed cannot be downloaded.
        """
        try:
            response = await self._http_client.get(self._feed_url, params={"channel_id": channel_id})
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise YoutubeUnavailableError(f"feed of {channel_id}: {error!r}") from error
        feed = feedparser.parse(response.content)
        return ChannelFeed(
            channel_id=channel_id,
            name=feed.feed.title,
            videos=[
                FeedVideo(
                    id=entry.yt_videoid,
                    title=entry.title,
                    published_at=datetime.fromisoformat(entry.published),
                )
                for entry in feed.entries
                if "/shorts/" not in entry.link
            ],
        )

    async def fetch_transcript(self, video_id: str) -> list[TranscriptLine]:
        """Fetch a video's captions, written by hand or automatic.

        :param video_id: YouTube video ID.
        :returns: caption lines in order.
        :raises YoutubeUnavailableError: when there are no captions yet or YouTube refuses.
        """
        try:
            # the library has no async API
            transcript = await asyncio.to_thread(self._transcript_api.fetch, video_id, languages=self._languages)
        except (YouTubeTranscriptApiException, RequestException) as error:
            # its messages are a page long; the type says what happened
            raise YoutubeUnavailableError(f"captions of {video_id}: {type(error).__name__}") from error
        return [TranscriptLine(start_s=line.start, text=line.text) for line in transcript]
