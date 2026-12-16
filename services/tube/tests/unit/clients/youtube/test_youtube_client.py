import asyncio
from collections.abc import Awaitable, Callable

import httpx
import pytest
from youtube_transcript_api import YouTubeTranscriptApi

from tube.clients.youtube import ChannelFeed, ChannelNotFoundError, YoutubeClient, YoutubeUnavailableError

feed = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
 <title>Zawód Inwestor</title>
 <entry><yt:videoId>long1</yt:videoId><title>Zakupy &amp; wyniki</title>
  <link rel="alternate" href="https://www.youtube.com/watch?v=long1"/><published>2026-11-28T10:00:00+00:00</published></entry>
 <entry><yt:videoId>short1</yt:videoId><title>Short</title>
  <link rel="alternate" href="https://www.youtube.com/shorts/short1"/><published>2026-11-24T10:00:00+00:00</published></entry>
</feed>"""


channel_id = "UCG4T6bLDq2TdAdRAp2GDOCw"
channel_page = f'<link rel="canonical" href="https://www.youtube.com/channel/{channel_id}">'


def ask[T](respond: Callable[[httpx.Request], httpx.Response], question: Callable[[YoutubeClient], Awaitable[T]]) -> T:
    async def run() -> T:
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http_client:
            return await question(YoutubeClient(http_client, YouTubeTranscriptApi()))

    return asyncio.run(run())


def fetch_icon_url(response: httpx.Response) -> str:
    return ask(lambda _: response, lambda youtube_client: youtube_client.fetch_icon_url(channel_id))


def test_icon_is_read_from_the_channel_page_at_a_small_size() -> None:
    icon = "https://yt3.googleusercontent.com/abc-_DEF=s900-c-k-c0x00ffffff-no-rj"
    page = f'<meta property="og:image" content="{icon}">'
    assert fetch_icon_url(httpx.Response(200, text=page)) == icon.replace("=s900-", "=s88-")


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(404), ChannelNotFoundError),
        (
            httpx.Response(200, text='<meta property="og:image" content="https://example.com/x.png">'),
            YoutubeUnavailableError,
        ),
    ],
)
def test_icon_missing(response: httpx.Response, error: type[Exception]) -> None:
    with pytest.raises(error):
        fetch_icon_url(response)


def fetch_feed(response: httpx.Response) -> ChannelFeed:
    return ask(lambda _: response, lambda youtube_client: youtube_client.fetch_feed("UC1"))


def test_feed_without_shorts() -> None:
    channel_feed = fetch_feed(httpx.Response(200, content=feed.encode()))
    assert channel_feed.name == "Zawód Inwestor"
    assert [(video.id, video.title) for video in channel_feed.videos] == [("long1", "Zakupy & wyniki")]


def test_feed_not_available() -> None:
    with pytest.raises(YoutubeUnavailableError):
        fetch_feed(httpx.Response(500))


def test_feed_of_unknown_channel() -> None:
    with pytest.raises(ChannelNotFoundError):
        fetch_feed(httpx.Response(404))


@pytest.mark.parametrize(
    ("channel_link", "requested"),
    [
        ("https://www.youtube.com/@zawodinwestor", "/@zawodinwestor"),
        (" youtube.com/@zawodinwestor/videos?view=0 ", "/@zawodinwestor"),
        ("https://m.youtube.com/c/Name#about", "/c/Name"),
        ("@zawodinwestor", "/@zawodinwestor"),
        ("https://www.youtube.com/@zaw%C3%B3d", "/@zaw%C3%B3d"),
        ("@zawód", "/@zaw%C3%B3d"),
    ],
)
def test_channel_id_is_read_from_its_page(channel_link: str, requested: str) -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=channel_page)

    assert ask(respond, lambda youtube_client: youtube_client.find_channel_id(channel_link)) == channel_id
    assert (requests[0].url.host, requests[0].url.raw_path.decode()) == ("www.youtube.com", requested)


def fail(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"nothing should be requested, got {request.url}")


@pytest.mark.parametrize("channel_link", [channel_id, f"https://www.youtube.com/channel/{channel_id}/videos"])
def test_channel_id_in_the_link_is_enough(channel_link: str) -> None:
    assert ask(fail, lambda youtube_client: youtube_client.find_channel_id(channel_link)) == channel_id


@pytest.mark.parametrize(
    "channel_link",
    [
        "",
        "zawodinwestor",
        "https://www.youtube.com/watch?v=ionoJZjHQLI",
        "https://example.com/@zawodinwestor",
        "https://youtube.com.example.com/@zawodinwestor",
        "http://localhost:8091/@zawodinwestor",
    ],
)
def test_not_a_channel_link(channel_link: str) -> None:
    with pytest.raises(ChannelNotFoundError):
        ask(fail, lambda youtube_client: youtube_client.find_channel_id(channel_link))


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(404), ChannelNotFoundError),
        (httpx.Response(429), YoutubeUnavailableError),
        (httpx.Response(200, text="Before you continue to YouTube"), YoutubeUnavailableError),
    ],
)
def test_channel_page_without_an_id(response: httpx.Response, error: type[Exception]) -> None:
    with pytest.raises(error):
        ask(lambda _: response, lambda youtube_client: youtube_client.find_channel_id("@name"))
