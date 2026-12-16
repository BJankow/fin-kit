import asyncio
import html
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, unquote

import feedparser
import httpx
from requests import RequestException
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException
from yt_dlp import YoutubeDL
from yt_dlp.utils import YoutubeDLError

from tube.schemas import TranscriptLine

from .exceptions import ChannelNotFoundError, YoutubeUnavailableError
from .schemas import ChannelFeed, FeedVideo, ListedVideo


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
    _date_published = re.compile(r'<meta itemprop="datePublished" content="([^"]+)"')
    _video_title = re.compile(r'<meta name="title" content="([^"]*)"')

    def __init__(
        self, http_client: httpx.AsyncClient, transcript_api: YouTubeTranscriptApi, youtube_dl: YoutubeDL
    ) -> None:
        """Create the client.

        :param http_client: client for the feeds and pages.
        :param transcript_api: client for the captions.
        :param youtube_dl: lists a channel's videos beyond the feed's 15; built with `YOUTUBE_DL_OPTIONS`.
        """
        self._http_client = http_client
        self._transcript_api = transcript_api
        self._youtube_dl = youtube_dl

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

    async def list_videos(self, channel_id: str, back_to: datetime) -> list[ListedVideo]:
        """List a channel's videos from the newest back to a moment, Shorts and live streams left out.

        :param channel_id: YouTube channel ID.
        :param back_to: stops at the first video that seems older; dates are approximate, so ask with a margin.
        :returns: the videos, newest first, with approximate dates.
        :raises YoutubeUnavailableError: when YouTube cannot be asked.
        """
        url = f"https://www.youtube.com/channel/{channel_id}/videos"
        try:
            # yt-dlp has no async API, and reads the tab page by page as the loop asks for more
            return await asyncio.to_thread(self._take_until, url, back_to)
        except YoutubeDLError as error:
            raise YoutubeUnavailableError(f"videos of {channel_id}: {error}") from error

    def _take_until(self, url: str, back_to: datetime) -> list[ListedVideo]:
        listed_videos = []
        entries: Iterator[dict[str, Any]] = self._youtube_dl.extract_info(url, download=False, process=False)["entries"]
        for entry in entries:
            if not entry.get("timestamp"):
                # a premiere or a live stream not yet aired: no date to place it by
                continue
            approximate_published_at = datetime.fromtimestamp(entry["timestamp"], UTC)
            if approximate_published_at < back_to:
                break
            listed_videos.append(ListedVideo(id=entry["id"], approximate_published_at=approximate_published_at))
        return listed_videos

    async def fetch_video(self, video_id: str) -> FeedVideo:
        """Read a video's exact date and original title from its page.

        :param video_id: YouTube video ID.
        :returns: the video.
        :raises YoutubeUnavailableError: when YouTube cannot be asked or the page lacks them.
        """
        page = await self._fetch_page(f"watch?v={quote(video_id)}", video_id)
        date_published = self._date_published.search(page)
        video_title = self._video_title.search(page)
        if date_published is None or video_title is None:
            raise YoutubeUnavailableError(f"page of video {video_id}: no date or title in it")
        return FeedVideo(
            id=video_id,
            title=html.unescape(video_title[1]),
            published_at=datetime.fromisoformat(date_published[1]),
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
