import asyncio
import re
from datetime import datetime
from urllib.parse import quote, unquote

import feedparser
import httpx
from requests import RequestException
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException

from tube.schemas import TranscriptLine

from .exceptions import ChannelNotFoundError, YoutubeUnavailableError
from .schemas import ChannelFeed, FeedVideo


class YoutubeClient:
    """Reads channel feeds and video captions, without an account or key."""

    _feed_url = "https://www.youtube.com/feeds/videos.xml"
    _languages = ("pl", "en")
    _channel_link = re.compile(
        r"(?:(?:https?://)?(?:www\.|m\.)?youtube\.com/)?"
        r"(?P<path>@[^/?#\s]+|(?:c|user)/[^/?#\s]+|(?:channel/)?(?P<id>UC[\w-]{22}))"
        r"(?:[/?#]\S*)?"
    )
    # in the EU YouTube asks about cookies instead of showing the page; yt-dlp sends the same
    _consent_cookie = "SOCS=CAI"
    _canonical_link = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"')
    _icon_link = re.compile(r'<meta property="og:image" content="(https://yt3\.googleusercontent\.com/[^"]+)"')
    # the page gives 900 pixels; a list shows it at a line's height, so 88 is enough also on sharp screens
    _icon_size = re.compile(r"=s\d+(?=-|$)")

    def __init__(self, http_client: httpx.AsyncClient, transcript_api: YouTubeTranscriptApi) -> None:
        """Create the client.

        :param http_client: client for the feeds.
        :param transcript_api: client for the captions.
        """
        self._http_client = http_client
        self._transcript_api = transcript_api

    async def find_channel_id(self, channel_link: str) -> str:
        """Find the ID behind a channel's link.

        :param channel_link: link to the channel or any of its tabs, its @name, or its ID.
        :returns: YouTube channel ID.
        :raises ChannelNotFoundError: when it is not a link to a channel, or there is no such channel.
        :raises YoutubeUnavailableError: when YouTube cannot be asked.
        """
        match = self._channel_link.fullmatch(channel_link.strip())
        if match is None:
            raise ChannelNotFoundError(channel_link)
        if match["id"]:
            return match["id"]
        # only the path comes from the user, so nothing but YouTube can be requested;
        # browsers copy names such as @zawód already encoded, hence unquote first
        page = await self._fetch_page(quote(unquote(match["path"]), safe="@/"), channel_link)
        canonical_link = self._canonical_link.search(page)
        if canonical_link is None:
            # the cookie question after all, or an "are you a robot" page
            raise YoutubeUnavailableError(f"page of {channel_link}: no channel ID in it")
        return canonical_link[1]

    async def fetch_icon_url(self, channel_id: str) -> str:
        """Find the address of a channel's picture.

        :param channel_id: YouTube channel ID.
        :returns: address of the picture, 88 pixels wide.
        :raises ChannelNotFoundError: when there is no such channel.
        :raises YoutubeUnavailableError: when YouTube cannot be asked or its page has no picture.
        """
        page = await self._fetch_page(f"channel/{quote(channel_id)}", channel_id)
        icon_link = self._icon_link.search(page)
        if icon_link is None:
            raise YoutubeUnavailableError(f"page of {channel_id}: no picture in it")
        return self._icon_size.sub("=s88", icon_link[1], count=1)

    async def _fetch_page(self, path: str, channel: str) -> str:
        try:
            response = await self._http_client.get(
                f"https://www.youtube.com/{path}", headers={"Cookie": self._consent_cookie}, follow_redirects=True
            )
            if response.status_code == httpx.codes.NOT_FOUND:
                raise ChannelNotFoundError(channel)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise YoutubeUnavailableError(f"page of {channel}: {error!r}") from error
        return response.text

    async def fetch_feed(self, channel_id: str) -> ChannelFeed:
        """Fetch a channel's newest videos.

        :param channel_id: YouTube channel ID.
        :returns: the channel and its videos, without Shorts.
        :raises ChannelNotFoundError: when YouTube has no feed for this ID.
        :raises YoutubeUnavailableError: when the feed cannot be downloaded.
        """
        try:
            response = await self._http_client.get(self._feed_url, params={"channel_id": channel_id})
            if response.status_code == httpx.codes.NOT_FOUND:
                raise ChannelNotFoundError(channel_id)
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
