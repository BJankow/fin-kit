import asyncio

import httpx
import pytest
from youtube_transcript_api import YouTubeTranscriptApi

from tube.clients.youtube import ChannelFeed, YoutubeClient, YoutubeUnavailableError

feed = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
 <title>Zawód Inwestor</title>
 <entry><yt:videoId>long1</yt:videoId><title>Zakupy &amp; wyniki</title>
  <link rel="alternate" href="https://www.youtube.com/watch?v=long1"/><published>2026-11-28T10:00:00+00:00</published></entry>
 <entry><yt:videoId>short1</yt:videoId><title>Short</title>
  <link rel="alternate" href="https://www.youtube.com/shorts/short1"/><published>2026-11-24T10:00:00+00:00</published></entry>
</feed>"""


def fetch_feed(response: httpx.Response) -> ChannelFeed:
    async def run() -> ChannelFeed:
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as http_client:
            return await YoutubeClient(http_client, YouTubeTranscriptApi()).fetch_feed("UC1")

    return asyncio.run(run())


def test_feed_without_shorts() -> None:
    channel_feed = fetch_feed(httpx.Response(200, content=feed.encode()))
    assert channel_feed.name == "Zawód Inwestor"
    assert [(video.id, video.title) for video in channel_feed.videos] == [("long1", "Zakupy & wyniki")]


def test_feed_not_available() -> None:
    with pytest.raises(YoutubeUnavailableError):
        fetch_feed(httpx.Response(404))
